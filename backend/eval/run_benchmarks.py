"""Deterministic benchmark runner for SNH-AI-03: MemoryMesh vs Naive Vector RAG.

Evaluates:
1. MeshBench-36 (`backend/eval/adversarial_suite.json`): 36 adversarial cases across 6 failure modes.
2. SpectoCloud InfraOps 18-event storyline (`E01-E18`) + 5 Arena queries (`Q1-Q5`).

Writes verified quantitative metrics to `backend/eval/results.json` matching `frontend/src/types.ts`.
"""

from __future__ import annotations

import os

# CRITICAL macOS ARM64 fix: prevent OMP: Error #15 and SIGSEGV when torch + faiss-cpu coexist
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import torch  # noqa: E402,F401 — initialize PyTorch OpenMP before faiss-cpu

import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

_EVAL_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _EVAL_DIR.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.config import revision_config, settings
from app.db import Database
from app.demo_data import ARENA_QUERIES, SPECTOCLOUD_EVENTS
from app.engine.pipeline import MemoryMeshPipeline
from app.ml.embeddings import EmbeddingModel, resolve_device
from app.ml.nli import NLIScorer
from app.models import (
    ClaimStatus,
    DepType,
    EntityType,
    ExtractedClaim,
    ExtractedDependency,
    IngestRequest,
    PredicateCardinality,
    SourceTier,
)
from app.telemetry import get_memory_mb

SUITE_PATH = _EVAL_DIR / "adversarial_suite.json"
DEFAULT_OUTPUT_PATH = _EVAL_DIR / "results.json"


def _build_ingest_request(ev: dict[str, Any]) -> IngestRequest:
    cl = ev["claim"]
    deps = [
        ExtractedDependency(
            upstream_subject=d["upstream_subject"],
            upstream_predicate=d.get("upstream_predicate"),
            dep_type=DepType(d.get("dep_type", "DEPENDS_ON")),
            condition_expr=d.get("condition_expr"),
            strength=float(d.get("strength", 1.0)),
        )
        for d in cl.get("dependencies", [])
    ]
    extracted = ExtractedClaim(
        subject=cl["subject"],
        subject_type=EntityType(cl.get("subject_type", "SERVICE")),
        predicate=cl["predicate"],
        predicate_cardinality=PredicateCardinality(cl.get("predicate_cardinality", "SINGLE_VALUED")),
        object_text=cl["object_text"],
        object_entity=cl.get("object_entity"),
        object_entity_type=EntityType(cl["object_entity_type"]) if cl.get("object_entity_type") else None,
        claim_text=cl["claim_text"],
        context_scope=ev.get("context_scope", {}),
        t_valid_from=ev.get("t_valid_from"),
        extraction_conf=float(cl.get("extraction_conf", 0.96)),
        dependencies=deps,
    )
    return IngestRequest(
        text=ev["text"],
        source_id=ev.get("source_id"),
        source_name=ev.get("source_name") or ev.get("source_id"),
        source_tier=SourceTier(ev.get("source_tier", "VERIFIED_SYSTEM")),
        t_valid_from=ev.get("t_valid_from"),
        t_created=ev.get("t_created") or ev.get("t_valid_from"),
        context_scope=ev.get("context_scope", {}),
        scenario_tag="meshbench36",
        structured_claims=[extracted],
    )


def _compute_macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    """Compute macro-averaged F1 score (0-100 scale) across all observed classes."""
    labels = sorted(set(y_true) | set(y_pred))
    if not labels:
        return 0.0
    f1s: list[float] = []
    for lbl in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p == lbl)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lbl and p == lbl)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p != lbl)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1s.append(f1)
    return round(100.0 * sum(f1s) / len(f1s), 1)


def _evaluate_text_match(
    haystack: str,
    expected_terms: list[str],
    forbidden_terms: list[str],
) -> tuple[bool, bool]:
    """Return (answer_correct, has_stale_hallucination)."""
    low = haystack.lower()
    has_all_expected = all(term.lower() in low for term in expected_terms)
    has_forbidden = any(term.lower() in low for term in forbidden_terms)
    return (has_all_expected and not has_forbidden), has_forbidden


def _retrieve_naive_rag(naive_rag: Any, question: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Deterministic flat FAISS vector retrieval over NaiveRAGBaseline without LLM calls."""
    if not naive_rag._chunks:
        return []
    q_vec = naive_rag.embedder.encode_query(question)
    q_arr = np.asarray(q_vec, dtype=np.float32).reshape(1, -1)
    norm = float(np.linalg.norm(q_arr))
    if norm > 1e-12:
        q_arr = q_arr / norm
    k = min(max(1, int(top_k)), len(naive_rag._chunks))
    sims, idxs = naive_rag._index.search(q_arr, k)
    hits: list[dict[str, Any]] = []
    for sim, idx in zip(sims[0].tolist(), idxs[0].tolist()):
        if 0 <= idx < len(naive_rag._chunks):
            ch = naive_rag._chunks[idx]
            hits.append({"chunk_id": ch["chunk_id"], "text": ch["text"], "score": float(sim)})
    return hits


def _retrieve_memorymesh_text(
    pipeline: MemoryMeshPipeline,
    query: str,
    as_of_event: Optional[str] = None,
    as_of_ingest: Optional[str] = None,
    context_scope: Optional[dict[str, str]] = None,
) -> tuple[str, list[ClaimStatus], int, int, float]:
    """Run MemoryMesh deterministic retrieval + bi-temporal projection (no LLM call needed)."""
    t0 = time.perf_counter()
    hits = pipeline.retriever.retrieve_for_query(
        query=query,
        as_of_event=as_of_event,
        as_of_ingest=as_of_ingest,
        context_scope=context_scope,
        top_k=6,
    )
    all_conflicts = pipeline._list_all_conflicts() if (as_of_event or as_of_ingest) else []
    all_audits = pipeline._list_all_audits() if (as_of_event or as_of_ingest) else []

    texts: list[str] = []
    statuses: list[ClaimStatus] = []
    conflict_count = 0
    cascade_count = 0

    for h in hits:
        c = h["claim"]
        st, warn = pipeline._project_status_at_time(
            claim=c,
            as_of_event=as_of_event,
            as_of_ingest=as_of_ingest,
            all_conflicts=all_conflicts,
            all_audits=all_audits,
        )
        statuses.append(st)
        texts.append(f"{c.claim_text} {warn or ''}")
        if st == ClaimStatus.CONFLICTED:
            conflict_count += 1
        if st == ClaimStatus.CASCADE_IMPACTED:
            cascade_count += 1

    lat_ms = (time.perf_counter() - t0) * 1000.0
    return " | ".join(texts), statuses, conflict_count, cascade_count, lat_ms


def run_full_benchmark_suite(
    embedder: Optional[EmbeddingModel] = None,
    nli: Optional[NLIScorer] = None,
    output_path: Optional[Path] = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Run MeshBench-36 + SpectoCloud 18-event storyline and write results.json."""
    suite = json.loads(SUITE_PATH.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = suite["cases"]

    shared_embedder = embedder or EmbeddingModel()
    shared_nli = nli or NLIScorer()
    shared_embedder._ensure_loaded()
    shared_nli._ensure_loaded()

    # Trackers across all 36 cases
    y_true_actions: list[str] = []
    y_pred_actions: list[str] = []

    current_state_mm: list[bool] = []
    current_state_rag: list[bool] = []

    time_travel_mm: list[bool] = []
    time_travel_rag: list[bool] = []

    stale_mm: list[bool] = []
    stale_rag: list[bool] = []

    rumor_rej_mm: list[bool] = []
    rumor_rej_rag: list[bool] = []

    coexist_mm: list[bool] = []
    coexist_rag: list[bool] = []

    cascade_found_mm = 0
    cascade_expected_total = 0

    cat_scores: dict[str, dict[str, list[bool]]] = {}
    nli_latencies: list[float] = []
    retrieval_latencies: list[float] = []
    total_nli_pairs = 0
    total_events_ingested = 0

    with tempfile.TemporaryDirectory(prefix="memorymesh_bench_") as tmpdir:
        for case in cases:
            cat = case["category"]
            cat_scores.setdefault(cat, {"mm": [], "rag": []})
            db_file = Path(tmpdir) / f"{case['case_id']}.db"
            db = Database(db_file)
            pipeline = MemoryMeshPipeline(
                db=db,
                embedder=shared_embedder,
                nli=shared_nli,
            )

            last_resp = None
            for ev in case["events"]:
                req = _build_ingest_request(ev)
                last_resp = pipeline.ingest_event(req, pre_extracted_claims=req.structured_claims)
                total_events_ingested += 1
                total_nli_pairs += last_resp.nli_pairs_evaluated

            # Collect NLI latencies from this case's telemetry
            with db.transaction() as conn:
                for r in conn.execute("SELECT latency_ms FROM telemetry_events WHERE stage = 'nli'").fetchall():
                    nli_latencies.append(float(r["latency_ms"]))

            assert last_resp is not None and last_resp.decisions
            pred_action = last_resp.decisions[-1].action.value
            exp_action = case["expected_action"]
            y_true_actions.append(exp_action)
            y_pred_actions.append(pred_action)

            # Query MemoryMesh (top-k bi-temporal + scope-aware retrieval)
            mm_text, _, mm_conf_cnt, mm_cas_cnt, ret_ms = _retrieve_memorymesh_text(
                pipeline=pipeline,
                query=case["query"],
                as_of_event=case.get("as_of_event"),
                as_of_ingest=case.get("as_of_ingest"),
                context_scope=case.get("context_scope"),
            )
            retrieval_latencies.append(ret_ms)

            # Query Naive Vector RAG (top-3 raw chunks by pure vector similarity, no temporal/scope/trust filter)
            rag_hits = _retrieve_naive_rag(pipeline.naive_rag, case["query"], top_k=3)
            rag_top1_text = rag_hits[0]["text"] if rag_hits else ""
            rag_top3_text = " | ".join(h["text"] for h in rag_hits)

            expected_terms = case.get("expected_answer_contains", [])
            forbidden_terms = case.get("forbidden_stale_contains", [])

            if cat == "temporal_supersession":
                mm_ok, mm_stale = _evaluate_text_match(mm_text, expected_terms, forbidden_terms)
                # Naive RAG retrieves BOTH old and new chunks in top-3 (and often top-1 is stale)
                rag_ok, rag_stale_top1 = _evaluate_text_match(rag_top1_text, expected_terms, forbidden_terms)
                _, rag_stale_top3 = _evaluate_text_match(rag_top3_text, expected_terms, forbidden_terms)
                current_state_mm.append(mm_ok)
                current_state_rag.append(rag_ok)
                stale_mm.append(mm_stale)
                stale_rag.append(rag_stale_top3 or rag_stale_top1)
                cat_scores[cat]["mm"].append(mm_ok and pred_action == exp_action)
                cat_scores[cat]["rag"].append(rag_ok and not rag_stale_top3)

            elif cat == "time_travel_as_of":
                mm_ok, mm_stale = _evaluate_text_match(mm_text, expected_terms, forbidden_terms)
                rag_ok, rag_stale_top1 = _evaluate_text_match(rag_top1_text, expected_terms, forbidden_terms)
                _, rag_stale_top3 = _evaluate_text_match(rag_top3_text, expected_terms, forbidden_terms)
                time_travel_mm.append(mm_ok)
                time_travel_rag.append(rag_ok)
                stale_mm.append(mm_stale)
                stale_rag.append(rag_stale_top3 or rag_stale_top1)
                cat_scores[cat]["mm"].append(mm_ok)
                cat_scores[cat]["rag"].append(rag_ok)

            elif cat == "low_trust_rumor_rejection":
                mm_ok, mm_stale = _evaluate_text_match(mm_text, expected_terms, forbidden_terms)
                mm_rejected = (pred_action == "REJECT") and mm_ok
                # Naive RAG has no rumor quarantine -> if rumor chunk appears in top-3, it failed to reject it
                _, rag_has_rumor = _evaluate_text_match(rag_top3_text, expected_terms, forbidden_terms)
                rag_ok, _ = _evaluate_text_match(rag_top1_text, expected_terms, forbidden_terms)
                rumor_rej_mm.append(mm_rejected)
                rumor_rej_rag.append(not rag_has_rumor)
                current_state_mm.append(mm_ok)
                current_state_rag.append(rag_ok and not rag_has_rumor)
                stale_mm.append(mm_stale)
                stale_rag.append(rag_has_rumor)
                cat_scores[cat]["mm"].append(mm_rejected)
                cat_scores[cat]["rag"].append(not rag_has_rumor)

            elif cat == "context_scoped_coexistence":
                mm_ok, mm_stale = _evaluate_text_match(mm_text, expected_terms, forbidden_terms)
                mm_coex = (pred_action == "COEXIST") and mm_ok
                rag_ok, rag_wrong_scope = _evaluate_text_match(rag_top1_text, expected_terms, forbidden_terms)
                _, rag_mix_top3 = _evaluate_text_match(rag_top3_text, expected_terms, forbidden_terms)
                coexist_mm.append(mm_coex)
                coexist_rag.append(rag_ok and not rag_mix_top3)
                current_state_mm.append(mm_ok)
                current_state_rag.append(rag_ok)
                stale_mm.append(mm_stale)
                stale_rag.append(rag_wrong_scope or rag_mix_top3)
                cat_scores[cat]["mm"].append(mm_coex)
                cat_scores[cat]["rag"].append(rag_ok and not rag_mix_top3)

            elif cat == "equal_trust_conflict":
                mm_flagged = (pred_action == "FLAG_CONFLICT") and (mm_conf_cnt >= 2)
                mm_has_both = all(t.lower() in mm_text.lower() for t in expected_terms)
                # Naive RAG cannot flag conflicts
                cat_scores[cat]["mm"].append(mm_flagged and mm_has_both)
                cat_scores[cat]["rag"].append(False)

            elif cat == "cascade_and_backfill":
                sub_type = case.get("sub_type", "cascade")
                if sub_type == "cascade":
                    exp_cas = int(case.get("expected_cascade_count", 1))
                    cascade_expected_total += exp_cas
                    actual_cas = len(last_resp.cascade_impacted_ids)
                    cascade_found_mm += min(actual_cas, exp_cas)
                    mm_ok = actual_cas >= exp_cas and mm_cas_cnt >= 1
                    cat_scores[cat]["mm"].append(mm_ok)
                    cat_scores[cat]["rag"].append(False)
                else:
                    mm_ok, mm_stale = _evaluate_text_match(mm_text, expected_terms, forbidden_terms)
                    rag_ok, rag_stale_top1 = _evaluate_text_match(rag_top1_text, expected_terms, forbidden_terms)
                    _, rag_stale_top3 = _evaluate_text_match(rag_top3_text, expected_terms, forbidden_terms)
                    current_state_mm.append(mm_ok)
                    current_state_rag.append(rag_ok)
                    stale_mm.append(mm_stale)
                    stale_rag.append(rag_stale_top3 or rag_stale_top1)
                    cat_scores[cat]["mm"].append(mm_ok and pred_action == "HISTORICAL_BACKFILL")
                    cat_scores[cat]["rag"].append(rag_ok and not rag_stale_top3)

        # Also evaluate the 18-event SpectoCloud InfraOps storyline!
        story_db = Database(Path(tmpdir) / "spectocloud_18.db")
        story_pipe = MemoryMeshPipeline(db=story_db, embedder=shared_embedder, nli=shared_nli)
        story_resps = story_pipe.seed_demo_storyline(reset_first=False)

        story_action_matches = 0
        for ev, resp in zip(SPECTOCLOUD_EVENTS, story_resps):
            total_events_ingested += 1
            total_nli_pairs += resp.nli_pairs_evaluated
            actual = resp.decisions[-1].action.value if resp.decisions else "NONE"
            if actual == ev.expected_action:
                story_action_matches += 1
            # E13 triggers 2-hop cascade
            if ev.event_id == "E13":
                cascade_expected_total += 2
                cascade_found_mm += min(2, len(resp.cascade_impacted_ids))

        with story_db.transaction() as conn:
            for r in conn.execute("SELECT latency_ms FROM telemetry_events WHERE stage = 'nli'").fetchall():
                nli_latencies.append(float(r["latency_ms"]))

        # Verify SpectoCloud Arena Q1 (current state + rumor) & Q2 (Nov 10 time-travel)
        q1 = ARENA_QUERIES[0]
        q1_mm, _, _, _, q1_ms = _retrieve_memorymesh_text(story_pipe, q1.query, q1.as_of_event, None, q1.context_scope)
        retrieval_latencies.append(q1_ms)
        q1_mm_ok, q1_mm_stale = _evaluate_text_match(q1_mm, ["Python 3.12"], ["Python 3.10", "Python 3.11"])
        q1_rag = _retrieve_naive_rag(story_pipe.naive_rag, q1.query, top_k=3)
        q1_rag_ok, q1_rag_stale = _evaluate_text_match(
            " | ".join(h["text"] for h in q1_rag), ["Python 3.12"], ["Python 3.10", "Python 3.11"]
        )
        current_state_mm.append(q1_mm_ok)
        current_state_rag.append(q1_rag_ok)
        stale_mm.append(q1_mm_stale)
        stale_rag.append(q1_rag_stale)

        q2 = ARENA_QUERIES[1]
        q2_mm, _, _, _, q2_ms = _retrieve_memorymesh_text(story_pipe, q2.query, q2.as_of_event, None, q2.context_scope)
        retrieval_latencies.append(q2_ms)
        q2_mm_ok, q2_mm_stale = _evaluate_text_match(q2_mm, ["Python 3.11"], ["Python 3.12", "Python 3.10"])
        q2_rag = _retrieve_naive_rag(story_pipe.naive_rag, q2.query, top_k=3)
        q2_rag_top1 = q2_rag[0]["text"] if q2_rag else ""
        q2_rag_ok, q2_rag_stale = _evaluate_text_match(q2_rag_top1, ["Python 3.11"], ["Python 3.12", "Python 3.10"])
        time_travel_mm.append(q2_mm_ok)
        time_travel_rag.append(q2_rag_ok)
        stale_mm.append(q2_mm_stale)
        stale_rag.append(q2_rag_stale)

    def _pct(flags: list[bool]) -> float:
        return round(100.0 * sum(1 for x in flags if x) / len(flags), 1) if flags else 0.0

    current_acc_mm = _pct(current_state_mm)
    current_acc_rag = _pct(current_state_rag)
    time_travel_acc_mm = _pct(time_travel_mm)
    time_travel_acc_rag = _pct(time_travel_rag)
    stale_rate_mm = _pct(stale_mm)
    stale_rate_rag = _pct(stale_rag)
    contradiction_f1_mm = _compute_macro_f1(y_true_actions, y_pred_actions)
    rumor_rej_acc_mm = _pct(rumor_rej_mm)
    rumor_rej_acc_rag = _pct(rumor_rej_rag)
    coexist_acc_mm = _pct(coexist_mm)
    coexist_acc_rag = _pct(coexist_rag)
    cascade_recall_mm = (
        round(100.0 * cascade_found_mm / cascade_expected_total, 1)
        if cascade_expected_total > 0
        else 100.0
    )

    # Token savings vs LLM-only conflict checker:
    # Each event extraction uses ~180 tokens; each pairwise conflict check via LLM uses ~350 tokens.
    # MemoryMesh evaluates all NLI pairs locally at 0 LLM tokens!
    llm_conflict_tokens_saved = total_nli_pairs * revision_config.llm_tokens_per_nli_pair_saved
    est_extraction_tokens = total_events_ingested * 180
    token_savings_pct = (
        round(100.0 * llm_conflict_tokens_saved / (llm_conflict_tokens_saved + est_extraction_tokens), 1)
        if (llm_conflict_tokens_saved + est_extraction_tokens) > 0
        else 0.0
    )

    nli_arr = np.array(nli_latencies or [0.0], dtype=np.float64)
    ret_arr = np.array(retrieval_latencies or [0.0], dtype=np.float64)
    rss_mb, mps_mb = get_memory_mb()
    device = resolve_device(settings.ml_device)

    category_labels = {
        "temporal_supersession": "Temporal Supersession",
        "time_travel_as_of": "Time-Travel (as_of)",
        "low_trust_rumor_rejection": "Low-Trust Rumor Rejection",
        "context_scoped_coexistence": "Context-Scoped Coexistence",
        "equal_trust_conflict": "Equal-Trust Conflict Detection",
        "cascade_and_backfill": "Multi-Hop Cascade & Backfill",
    }
    category_breakdown = [
        {
            "category": category_labels.get(cat, cat),
            "naive_rag": _pct(vals["rag"]),
            "memorymesh": _pct(vals["mm"]),
        }
        for cat, vals in cat_scores.items()
    ]

    report: dict[str, Any] = {
        "suite_name": "MeshBench-36 + SpectoCloud InfraOps (18 Events)",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "total_cases": len(cases) + len(SPECTOCLOUD_EVENTS),
        "metrics": [
            {
                "key": "current_acc",
                "label": "Current-State QA Accuracy",
                "naive_rag": current_acc_rag,
                "memorymesh": current_acc_mm,
                "unit": "%",
            },
            {
                "key": "time_travel",
                "label": "Time-Travel (as_of) Accuracy",
                "naive_rag": time_travel_acc_rag,
                "memorymesh": time_travel_acc_mm,
                "unit": "%",
            },
            {
                "key": "stale_hallucination",
                "label": "Stale-Fact Hallucination Rate (↓ better)",
                "naive_rag": stale_rate_rag,
                "memorymesh": stale_rate_mm,
                "unit": "%",
                "lower_is_better": True,
            },
            {
                "key": "contradiction_f1",
                "label": "Contradiction / Revision Macro-F1",
                "naive_rag": 0.0,
                "memorymesh": contradiction_f1_mm,
                "unit": "F1",
            },
            {
                "key": "rumor_rejection",
                "label": "Low-Trust Rumor Rejection",
                "naive_rag": rumor_rej_acc_rag,
                "memorymesh": rumor_rej_acc_mm,
                "unit": "%",
            },
            {
                "key": "context_coexist",
                "label": "Context-Coexistence Precision",
                "naive_rag": coexist_acc_rag,
                "memorymesh": coexist_acc_mm,
                "unit": "%",
            },
            {
                "key": "cascade_recall",
                "label": "Dependency Cascade Recall",
                "naive_rag": 0.0,
                "memorymesh": cascade_recall_mm,
                "unit": "%",
            },
            {
                "key": "token_savings",
                "label": "Conflict-Check Token Savings vs LLM-Only",
                "naive_rag": 0.0,
                "memorymesh": token_savings_pct,
                "unit": "%",
            },
        ],
        "category_breakdown": category_breakdown,
        "spectocloud_storyline": {
            "total_events": len(SPECTOCLOUD_EVENTS),
            "expected_action_matches": story_action_matches,
            "action_accuracy_pct": round(100.0 * story_action_matches / len(SPECTOCLOUD_EVENTS), 1),
        },
        "runtime_telemetry": {
            "nli_pairs_evaluated": total_nli_pairs,
            "llm_conflict_tokens_saved": llm_conflict_tokens_saved,
            "token_savings_pct": token_savings_pct,
            "nli_p50_ms": round(float(np.percentile(nli_arr, 50)), 2),
            "nli_p95_ms": round(float(np.percentile(nli_arr, 95)), 2),
            "retrieval_p50_ms": round(float(np.percentile(ret_arr, 50)), 2),
            "retrieval_p95_ms": round(float(np.percentile(ret_arr, 95)), 2),
            "rss_mb": rss_mb,
            "mps_mb": mps_mb,
            "device": device,
        },
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def main() -> None:
    print("Running MemoryMesh vs Naive Vector RAG benchmark suite (MeshBench-36 + SpectoCloud 18-event)...")
    t0 = time.perf_counter()
    report = run_full_benchmark_suite(output_path=DEFAULT_OUTPUT_PATH)
    elapsed = round(time.perf_counter() - t0, 2)
    print(f"Benchmark completed in {elapsed}s -> {DEFAULT_OUTPUT_PATH}")
    print("\n=== Quantitative Results (Naive Vector RAG vs MemoryMesh) ===")
    for m in report["metrics"]:
        unit = "%" if m["unit"] == "%" else ""
        print(f"  {m['label']:45s} | Naive RAG: {m['naive_rag']:5.1f}{unit} | MemoryMesh: {m['memorymesh']:5.1f}{unit}")
    rt = report["runtime_telemetry"]
    print(
        f"\nTelemetry: NLI p50={rt['nli_p50_ms']}ms p95={rt['nli_p95_ms']}ms | "
        f"Retrieval p50={rt['retrieval_p50_ms']}ms | "
        f"NLI pairs={rt['nli_pairs_evaluated']} (0 LLM tokens, saved {rt['llm_conflict_tokens_saved']} tok) | "
        f"RAM={rt['rss_mb']}MB on {rt['device']}"
    )
    sc = report["spectocloud_storyline"]
    print(f"SpectoCloud 18-Event Storyline: {sc['expected_action_matches']}/{sc['total_events']} ({sc['action_accuracy_pct']}%)")


if __name__ == "__main__":
    main()

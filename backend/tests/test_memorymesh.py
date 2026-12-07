"""Comprehensive pytest suite for SNH-AI-03: MemoryMesh."""

from __future__ import annotations

import os

# CRITICAL macOS ARM64 fix: prevent OMP: Error #15 and SIGSEGV when torch + faiss-cpu coexist
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("MEMORYMESH_SKIP_PREWARM", "1")
os.environ.setdefault("MEMORYMESH_AUTO_SEED", "0")

import torch  # noqa: E402,F401

import sys
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.db import Database
from app.demo_data import SPECTOCLOUD_EVENTS
from app.engine.pipeline import MemoryMeshPipeline
from app.main import app
from app.ml.canonicalizer import EntityCanonicalizer
from app.ml.embeddings import EmbeddingModel
from app.ml.nli import NLIScorer
from app.models import (
    ClaimStatus,
    EntityType,
    ExtractedClaim,
    IngestRequest,
    PredicateCardinality,
    RevisionAction,
    SourceTier,
)


# =============================================================================
# Shared Session Fixtures (Pre-load BGE + DeBERTa once for fast test execution)
# =============================================================================


@pytest.fixture(scope="session")
def shared_embedder() -> EmbeddingModel:
    emb = EmbeddingModel()
    emb._ensure_loaded()
    return emb


@pytest.fixture(scope="session")
def shared_nli() -> NLIScorer:
    nli = NLIScorer()
    nli._ensure_loaded()
    return nli


@pytest.fixture()
def isolated_pipeline(
    tmp_path: Path,
    shared_embedder: EmbeddingModel,
    shared_nli: NLIScorer,
) -> MemoryMeshPipeline:
    db = Database(tmp_path / "test_memorymesh.db")
    return MemoryMeshPipeline(db=db, embedder=shared_embedder, nli=shared_nli)


@pytest.fixture()
def api_client(isolated_pipeline: MemoryMeshPipeline) -> Iterator[TestClient]:
    app.state.pipeline = isolated_pipeline
    with TestClient(app) as client:
        yield client


# =============================================================================
# 1. SQLite WAL Schema & Source Beta Priors
# =============================================================================


def test_sqlite_wal_schema_and_sources(isolated_pipeline: MemoryMeshPipeline) -> None:
    db = isolated_pipeline.db
    with db.transaction() as conn:
        journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(journal).lower() == "wal"

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        expected_tables = {
            "entities",
            "entity_aliases",
            "sources",
            "claims",
            "provenance",
            "conflicts",
            "dependencies",
            "telemetry_events",
            "revision_audit",
        }
        assert expected_tables.issubset(tables)

    cicd = db.get_source("src_cicd")
    rumor = db.get_source("src_intern_slack")
    assert cicd is not None and abs(cicd.reliability - 0.95) < 1e-6
    assert rumor is not None and abs(rumor.reliability - 0.25) < 1e-6


# =============================================================================
# 2. EntityCanonicalizer (Aliases + Identifier-Mismatch Guard)
# =============================================================================


def test_entity_canonicalizer_aliases_and_id_guard(
    isolated_pipeline: MemoryMeshPipeline,
) -> None:
    canon: EntityCanonicalizer = isolated_pipeline.canonicalizer

    eid_a1, name_a1, is_new_a1 = canon.resolve_entity("server-a", EntityType.SERVER.value)
    assert is_new_a1 is True

    # Lexical / alias match should resolve to the exact same entity
    eid_a2, _, is_new_a2 = canon.resolve_entity("Server_A", EntityType.SERVER.value)
    assert eid_a2 == eid_a1
    assert is_new_a2 is False

    # Identifier-mismatch guard MUST block merging server-b into server-a
    eid_b, _, is_new_b = canon.resolve_entity("server-b", EntityType.SERVER.value)
    assert eid_b != eid_a1
    assert is_new_b is True

    # Version identifier guard: service-v1 != service-v2
    eid_v1, _, _ = canon.resolve_entity("payments-v1", EntityType.SERVICE.value)
    eid_v2, _, _ = canon.resolve_entity("payments-v2", EntityType.SERVICE.value)
    assert eid_v1 != eid_v2


# =============================================================================
# 3. Bidirectional Local DeBERTa-v3 NLI
# =============================================================================


def test_bidirectional_deberta_nli(shared_nli: NLIScorer) -> None:
    pairs = [
        ("server-a runs Python 3.10 in prod.", "server-a runs Python 3.12 in prod."),
        ("server-a runs Python 3.12 in prod.", "server-a uses Python 3.12 in prod."),
        ("server-a runs Python 3.12 in prod.", "payments-api rate limit is 500 req/s in prod."),
    ]
    scores = shared_nli.score_batch_bidirectional(pairs)
    assert len(scores) == 3

    contra_score, entail_score, neutral_score = scores
    assert contra_score.p_contra >= 0.75, f"Expected high contradiction, got {contra_score}"
    assert entail_score.p_entail >= 0.65, f"Expected high entailment, got {entail_score}"
    assert neutral_score.p_contra < 0.50, f"Expected non-contradiction for unrelated pair, got {neutral_score}"


# =============================================================================
# 4. All 8 Hansson Belief Revision Actions (R0–R8)
# =============================================================================


def test_all_8_belief_revision_actions(isolated_pipeline: MemoryMeshPipeline) -> None:
    pipe = isolated_pipeline

    # R0: ASSERT
    r_assert = pipe.ingest_event(
        IngestRequest(
            text="CI/CD [prod]: app-node runs Python 3.10.",
            source_id="src_cicd",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-11-01T09:00:00Z",
            t_created="2026-11-01T09:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="app-node",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.10",
                    claim_text="app-node runs Python 3.10 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r_assert.decisions[0].action == RevisionAction.ASSERT
    orig_claim_id = r_assert.ingested_claims[0].claim_id
    orig_conf = r_assert.ingested_claims[0].confidence

    # R1: COEXIST (disjoint scope: staging vs prod)
    r_coexist = pipe.ingest_event(
        IngestRequest(
            text="CI/CD [staging]: app-node runs Python 3.12-rc.",
            source_id="src_cicd",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-11-01T10:00:00Z",
            t_created="2026-11-01T10:00:00Z",
            context_scope={"env": "staging"},
            structured_claims=[
                ExtractedClaim(
                    subject="app-node",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.12-rc",
                    claim_text="app-node runs Python 3.12-rc in staging.",
                    context_scope={"env": "staging"},
                )
            ],
        )
    )
    assert r_coexist.decisions[0].action == RevisionAction.COEXIST

    # R2: REINFORCE (independent authoritative source corroborates Python 3.10)
    r_reinforce = pipe.ingest_event(
        IngestRequest(
            text="IaC [prod]: app-node runs Python 3.10.",
            source_id="src_iac",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-11-01T11:00:00Z",
            t_created="2026-11-01T11:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="app-node",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.10",
                    claim_text="app-node runs Python 3.10 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r_reinforce.decisions[0].action == RevisionAction.REINFORCE
    reinforced = pipe.db.get_claim(orig_claim_id)
    assert reinforced is not None and reinforced.confidence > orig_conf

    # R3: MODIFY (narrowing scope: prod -> prod + eu-west-1)
    r_modify = pipe.ingest_event(
        IngestRequest(
            text="CI/CD [prod, eu-west-1]: app-node runs Python 3.10.14 hardened.",
            source_id="src_cicd",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-11-02T09:00:00Z",
            t_created="2026-11-02T09:00:00Z",
            context_scope={"env": "prod", "region": "eu-west-1"},
            structured_claims=[
                ExtractedClaim(
                    subject="app-node",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.10.14 hardened",
                    claim_text="app-node runs Python 3.10.14 hardened in prod eu-west-1.",
                    context_scope={"env": "prod", "region": "eu-west-1"},
                )
            ],
        )
    )
    assert r_modify.decisions[0].action == RevisionAction.MODIFY

    # R6: REPLACE (newer authoritative upgrade Python 3.10 -> Python 3.12)
    r_replace = pipe.ingest_event(
        IngestRequest(
            text="CI/CD [prod]: app-node upgraded to Python 3.12.",
            source_id="src_cicd",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-11-05T09:00:00Z",
            t_created="2026-11-05T09:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="app-node",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.12",
                    claim_text="app-node runs Python 3.12 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r_replace.decisions[0].action == RevisionAction.REPLACE
    old_after = pipe.db.get_claim(orig_claim_id)
    assert old_after is not None and old_after.status == ClaimStatus.SUPERSEDED

    # R4: REJECT (low-trust rumor contradicting verified Python 3.12)
    r_reject = pipe.ingest_event(
        IngestRequest(
            text="Intern Slack Rumor [prod]: Heard app-node was rolled back to Python 3.8.",
            source_id="src_intern_slack",
            source_tier=SourceTier.UNVERIFIED_RUMOR,
            t_valid_from="2026-11-06T09:00:00Z",
            t_created="2026-11-06T09:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="app-node",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.8",
                    claim_text="app-node runs Python 3.8 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r_reject.decisions[0].action == RevisionAction.REJECT
    assert r_reject.ingested_claims[0].status == ClaimStatus.QUARANTINED

    # R5: HISTORICAL_BACKFILL (delayed audit log from Oct 20 arrived Nov 10)
    r_backfill = pipe.ingest_event(
        IngestRequest(
            text="Audit Log [prod] (Delayed): app-node ran Python 3.9 on Oct 20.",
            source_id="src_audit_log",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-10-20T09:00:00Z",
            t_created="2026-11-10T09:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="app-node",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.9",
                    claim_text="app-node runs Python 3.9 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r_backfill.decisions[0].action == RevisionAction.HISTORICAL_BACKFILL
    assert r_backfill.ingested_claims[0].status == ClaimStatus.SUPERSEDED

    # R7: FLAG_CONFLICT (two equal-trust HUMAN_EXPERT sources within 1h window)
    pipe.ingest_event(
        IngestRequest(
            text="Staff SRE A [prod]: gateway-x rate limit is 1000 req/s.",
            source_id="src_sre_a",
            source_tier=SourceTier.HUMAN_EXPERT,
            t_valid_from="2026-11-12T10:00:00Z",
            t_created="2026-11-12T10:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="gateway-x",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="1000 req/s",
                    claim_text="gateway-x rate limit is 1000 req/s in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    r_conflict = pipe.ingest_event(
        IngestRequest(
            text="Staff SRE B [prod]: gateway-x rate limit is 400 req/s.",
            source_id="src_sre_b",
            source_tier=SourceTier.HUMAN_EXPERT,
            t_valid_from="2026-11-12T10:25:00Z",
            t_created="2026-11-12T10:25:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="gateway-x",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="400 req/s",
                    claim_text="gateway-x rate limit is 400 req/s in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r_conflict.decisions[0].action == RevisionAction.FLAG_CONFLICT
    assert r_conflict.ingested_claims[0].status == ClaimStatus.CONFLICTED


# =============================================================================
# 5. SpectoCloud 18-Event Storyline: E11/E12, E13/E15 Cascade, E14 Rumor, E16 Backfill, Time-Travel
# =============================================================================


def test_spectocloud_storyline_and_time_travel(isolated_pipeline: MemoryMeshPipeline) -> None:
    pipe = isolated_pipeline
    responses = pipe.seed_demo_storyline(reset_first=False)
    assert len(responses) == len(SPECTOCLOUD_EVENTS) == 18

    by_eid = {ev.event_id: resp for ev, resp in zip(SPECTOCLOUD_EVENTS, responses)}

    # E05 & E07: Context-scoped coexistence
    assert by_eid["E05"].decisions[0].action == RevisionAction.COEXIST
    assert by_eid["E07"].decisions[0].action == RevisionAction.COEXIST

    # E09: Safe upgrade (3.10 -> 3.11) satisfies python <= 3.11 -> 0 cascades!
    assert by_eid["E09"].decisions[0].action == RevisionAction.REPLACE
    assert len(by_eid["E09"].cascade_impacted_ids) == 0

    # E11/E12: Equal-trust 20-minute conflict window -> FLAG_CONFLICT
    assert by_eid["E12"].decisions[0].action == RevisionAction.FLAG_CONFLICT

    # E13: Breaking upgrade (3.11 -> 3.12) -> 2-hop ATMS cascade (billing-worker + invoice-cron)
    assert by_eid["E13"].decisions[0].action == RevisionAction.REPLACE
    assert len(by_eid["E13"].cascade_impacted_ids) == 2

    # E14: Low-trust Intern Slack rumor -> REJECT (QUARANTINED)
    assert by_eid["E14"].decisions[0].action == RevisionAction.REJECT
    assert by_eid["E14"].ingested_claims[0].status == ClaimStatus.QUARANTINED

    # E15: Downstream SDK fix -> auto-reconciles & clears CASCADE_IMPACTED on invoice-cron
    assert by_eid["E15"].decisions[0].action == RevisionAction.REPLACE
    invoice_claims = [c for c in pipe.db.list_claims() if c.subject_name == "invoice-cron"]
    assert invoice_claims and all(c.status == ClaimStatus.ACTIVE for c in invoice_claims)

    # E16: Delayed Oct 28 audit log -> HISTORICAL_BACKFILL (current prod runtime stays Python 3.12)
    assert by_eid["E16"].decisions[0].action == RevisionAction.HISTORICAL_BACKFILL
    active_runtimes = [
        c
        for c in pipe.db.list_claims(statuses=[ClaimStatus.ACTIVE])
        if c.subject_name == "server-a" and c.predicate == "uses_runtime" and c.context_scope.get("env") == "prod"
    ]
    assert len(active_runtimes) == 1
    assert active_runtimes[0].object_text == "Python 3.12"

    # Time-Travel as_of: Nov 10 (Incident #402) -> Python 3.11
    hits_nov10 = pipe.retriever.retrieve_for_query(
        query="What Python version was server-a running during Incident 402?",
        as_of_event="2026-11-10T02:15:00Z",
        context_scope={"env": "prod"},
        top_k=5,
    )
    texts_nov10 = " ".join(h["claim"].claim_text for h in hits_nov10)
    assert "Python 3.11" in texts_nov10
    assert "Python 3.12" not in texts_nov10

    # Time-Travel as_of: Oct 29 (before Nov 1, after backfilled Oct 28) -> Python 3.9
    hits_oct29 = pipe.retriever.retrieve_for_query(
        query="What Python version was server-a running on Oct 29?",
        as_of_event="2026-10-29T00:00:00Z",
        context_scope={"env": "prod"},
        top_k=5,
    )
    texts_oct29 = " ".join(h["claim"].claim_text for h in hits_oct29)
    assert "Python 3.9" in texts_oct29


# =============================================================================
# 6. FastAPI End-to-End Route Tests (Health, Provider, Graph, SSE, Audit, Resolve, Compare, Telemetry, Benchmarks)
# =============================================================================


def test_fastapi_routes_end_to_end(api_client: TestClient) -> None:
    # 1. Health
    r = api_client.get("/api/health")
    assert r.status_code == 200
    h = r.json()
    assert h["status"] == "ok"
    assert h["llm_provider"] in ("ollama", "groq", "gemini")
    assert "available_providers" in h

    # 2. Runtime provider switching
    r_prov = api_client.post("/api/provider", json={"provider": "ollama"})
    assert r_prov.status_code == 200
    assert r_prov.json()["provider"] == "ollama"

    r_bad = api_client.post("/api/provider", json={"provider": "nonexistent"})
    assert r_bad.status_code == 400

    # 3. Demo metadata
    r_meta = api_client.get("/api/demo/metadata")
    assert r_meta.status_code == 200
    meta = r_meta.json()
    assert meta["total_events"] == 18
    assert len(meta["presets"]) == 6
    assert len(meta["arena_queries"]) == 5

    # 4. Seed via presets P1 -> P3 (creates unresolved E11/E12 conflict!)
    r_p1 = api_client.post("/api/demo/preset/P1")
    assert r_p1.status_code == 200
    assert r_p1.json()["events_ingested"] == 8

    r_p3 = api_client.post("/api/demo/preset/P3")
    assert r_p3.status_code == 200
    assert r_p3.json()["events"][-1]["action"] == "FLAG_CONFLICT"

    # 5. Graph snapshot (default + scoped)
    r_graph = api_client.get("/api/graph?scope_env=prod")
    assert r_graph.status_code == 200
    g = r_graph.json()
    assert len(g["nodes"]) > 0
    assert len(g["edges"]) > 0
    assert len(g["timeline_ticks"]) > 0
    assert "timestamp" in g["timeline_ticks"][0]
    assert g["counts"]["CONFLICTED"] >= 2

    # 6. Claim audit & HITL conflict resolution
    conflicted_edge = next(e for e in g["edges"] if e["status"] == "CONFLICTED")
    cid = conflicted_edge["claim_id"]
    r_audit = api_client.get(f"/api/claims/{cid}/audit")
    assert r_audit.status_code == 200
    aud = r_audit.json()
    assert aud["claim_id"] == cid
    assert "subjective_logic" in aud
    assert len(aud["provenance"]) >= 1
    assert len(aud["conflicts"]) >= 1

    conflict_id = aud["conflicts"][0]["conflict_id"]
    r_res = api_client.post(
        f"/api/conflicts/{conflict_id}/resolve",
        json={"resolution": "accept_b", "reason": "Verified PCI cap in test"},
    )
    assert r_res.status_code == 200
    assert r_res.json()["status"] == "resolved"
    assert r_res.json()["conflict"]["is_resolved"] is True

    # 7. Full seed + Compare Query (Arena)
    r_seed = api_client.post("/api/demo/seed", json={"reset_first": True})
    assert r_seed.status_code == 200
    assert r_seed.json()["events_ingested"] == 18

    r_cmp = api_client.post(
        "/api/query/compare",
        json={
            "query": "What Python version is server-a currently running in prod?",
            "context_scope": {"env": "prod"},
        },
    )
    assert r_cmp.status_code == 200
    cmp_data = r_cmp.json()
    assert "naive_rag" in cmp_data and "memorymesh" in cmp_data
    assert len(cmp_data["memorymesh"]["active_claims"]) >= 1
    assert cmp_data["memorymesh"]["filtered_out"]["quarantined"] >= 1

    # 8. Live SSE Ingest Stream
    r_sse = api_client.post(
        "/api/ingest/stream",
        json={
            "text": "CI/CD [prod]: search-worker runs Python 3.12.",
            "source_name": "CI/CD Deploy Hook",
            "source_tier": "VERIFIED_SYSTEM",
            "context_scope": {"env": "prod"},
        },
    )
    assert r_sse.status_code == 200
    sse_body = r_sse.text
    assert "extract_canonicalize" in sse_body
    assert "nli_scores" in sse_body
    assert "revision_decision" in sse_body
    assert "cascade_and_graph" in sse_body

    # 9. Telemetry Summary (JSON + Markdown)
    r_tel = api_client.get("/api/telemetry/summary?format=json")
    assert r_tel.status_code == 200
    tel = r_tel.json()
    assert tel["total_events"] > 0
    assert tel["nli_pairs_evaluated"] > 0
    assert tel["llm_conflict_tokens_saved"] > 0
    assert "markdown_checklist" in tel

    r_tel_md = api_client.get("/api/telemetry/summary?format=markdown")
    assert r_tel_md.status_code == 200
    assert "SpectoV" in r_tel_md.text

    # 10. Benchmarks endpoint (if results.json exists)
    results_file = _BACKEND_DIR / "eval" / "results.json"
    if results_file.exists():
        r_bench = api_client.get("/api/benchmarks")
        assert r_bench.status_code == 200
        b = r_bench.json()
        assert b["total_cases"] >= 36
        assert len(b["metrics"]) == 8

    # 11. Reset
    r_reset = api_client.post("/api/demo/reset")
    assert r_reset.status_code == 200
    assert r_reset.json()["status"] == "reset"


# =============================================================================
# 7. Audit Fix Edge Cases (Bi-Temporal Ingest, Dead Zone, Backfill, Diamond DAG, Hydration, API Hygiene)
# =============================================================================


def test_audit_fixes_edge_cases(
    tmp_path: Path,
    shared_embedder: EmbeddingModel,
    shared_nli: NLIScorer,
) -> None:
    from app.engine.cascade import evaluate_condition
    from app.models import (
        ClaimRecord,
        ConflictResolutionChoice,
        DepType,
        ProvenanceRecord,
        Stance,
    )

    # 1. Dotted version preference over leading integer in evaluate_condition
    assert evaluate_condition("python <= 3.11", "server-2 running Python 3.12") is False
    assert evaluate_condition("python <= 3.11", "server-2 running Python 3.11") is True

    db = Database(tmp_path / "edge_cases.db")
    pipe = MemoryMeshPipeline(db=db, embedder=shared_embedder, nli=shared_nli)

    # 2. Default entity_type is OTHER
    eid_other, _, _ = pipe.canonicalizer.resolve_entity("misc-resource")
    ent_other = pipe.db.get_entity(eid_other)
    assert ent_other is not None and ent_other.entity_type == "OTHER"

    # 3. Dead zone closed: contemporaneous clash with -0.25 < delta_A <= -0.20 -> FLAG_CONFLICT (not COEXIST)
    src_high = pipe.db.upsert_source("src_high_test", "High Source", SourceTier.VERIFIED_SYSTEM)
    src_mid = pipe.db.upsert_source("src_mid_test", "Mid Source", SourceTier.USER_CHAT)
    # Construct two claims with controlled confidence so delta_A falls in (-0.25, -0.20]
    c_old = ClaimRecord(
        claim_id="clm_dz_old",
        subject_id=eid_other,
        subject_name="misc-resource",
        predicate="rate_limit",
        predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
        object_text="100 req/s",
        claim_text="misc-resource rate limit is 100 req/s.",
        context_scope={"env": "prod"},
        t_valid_from="2026-11-10T10:00:00Z",
        t_created="2026-11-10T10:00:00Z",
        pos_evidence=3.6,
        neg_evidence=0.2,
        base_rate=0.5,
        belief=0.62,
        disbelief=0.03,
        uncertainty=0.35,
        confidence=0.80,
        status=ClaimStatus.ACTIVE,
    )
    pipe.db.insert_claim(c_old)
    pipe.db.insert_provenance(
        ProvenanceRecord(
            prov_id="prov_dz_old",
            claim_id=c_old.claim_id,
            source_id=src_high.source_id,
            raw_excerpt="misc-resource rate limit is 100 req/s.",
            ingested_at="2026-11-10T10:00:00Z",
            extraction_conf=0.95,
            stance=Stance.SUPPORTS,
        )
    )
    c_new = ClaimRecord(
        claim_id="clm_dz_new",
        subject_id=eid_other,
        subject_name="misc-resource",
        predicate="rate_limit",
        predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
        object_text="200 req/s",
        claim_text="misc-resource rate limit is 200 req/s.",
        context_scope={"env": "prod"},
        t_valid_from="2026-11-10T10:10:00Z",
        t_created="2026-11-10T10:10:00Z",
        pos_evidence=2.4,
        neg_evidence=1.4,
        base_rate=0.5,
        belief=0.41,
        disbelief=0.24,
        uncertainty=0.35,
        confidence=0.65,
        status=ClaimStatus.ACTIVE,
    )
    # auth_old = 0.65*0.80 + 0.35*0.95 = 0.8525; auth_new = 0.65*0.65 + 0.35*0.60 = 0.6325; delta_A = -0.22
    act_dz, _, scores_dz, _ = pipe.revision.evaluate_candidate(
        new_claim=c_new,
        old_claim=c_old,
        new_source=src_mid,
        nli_score={"p_contra": 0.92, "p_entail": 0.01, "p_neutral": 0.07},
    )
    assert -0.25 < scores_dz["delta_A"] <= -0.20
    assert act_dz == RevisionAction.FLAG_CONFLICT

    # 4. Bi-temporal t_expired = new_claim.t_created + HISTORICAL_BACKFILL predecessor closing + as_of_ingest
    pipe.reset_all(keep_telemetry=False)
    # Verify reset_data cleared custom sources
    assert pipe.db.get_source("src_high_test") is None

    r1 = pipe.ingest_event(
        IngestRequest(
            text="CI/CD: node-x runs Python 3.8.",
            source_id="src_cicd",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-10-01T00:00:00Z",
            t_created="2026-10-01T00:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="node-x",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    object_text="Python 3.8",
                    claim_text="node-x runs Python 3.8 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    c1_id = r1.ingested_claims[0].claim_id

    r2 = pipe.ingest_event(
        IngestRequest(
            text="CI/CD: node-x upgraded to Python 3.12.",
            source_id="src_cicd",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-11-01T00:00:00Z",
            t_created="2026-11-01T00:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="node-x",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    object_text="Python 3.12",
                    claim_text="node-x runs Python 3.12 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r2.decisions[0].action == RevisionAction.REPLACE
    c1_after_r2 = pipe.db.get_claim(c1_id)
    assert c1_after_r2 is not None
    # t_expired must equal new_claim.t_created (not wall-clock now)
    assert c1_after_r2.t_expired == "2026-11-01T00:00:00Z"

    # Backfill Oct 15 Python 3.10 -> must close c1's t_valid_to to Oct 15 and superseded_by = backfill_id
    r_bf = pipe.ingest_event(
        IngestRequest(
            text="Audit Log: node-x ran Python 3.10 on Oct 15.",
            source_id="src_audit_log",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-10-15T00:00:00Z",
            t_created="2026-11-05T00:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="node-x",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    object_text="Python 3.10",
                    claim_text="node-x runs Python 3.10 in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert r_bf.decisions[0].action == RevisionAction.HISTORICAL_BACKFILL
    bf_id = r_bf.ingested_claims[0].claim_id
    c1_after_bf = pipe.db.get_claim(c1_id)
    assert c1_after_bf is not None
    assert c1_after_bf.t_valid_to == "2026-10-15T00:00:00Z"
    assert c1_after_bf.superseded_by == bf_id

    # Bi-temporal SQL normalization with fractional seconds (.000Z) + as_of_ingest
    hits_before_r2_ingest = pipe.retriever.retrieve_for_query(
        query="node-x Python version",
        as_of_event="2026-10-20T00:00:00.000Z",
        as_of_ingest="2026-10-25T00:00:00.000Z",
        context_scope={"env": "prod"},
    )
    assert any("Python 3.8" in h["claim"].claim_text for h in hits_before_r2_ingest)
    assert not any("Python 3.10" in h["claim"].claim_text for h in hits_before_r2_ingest)

    # 5. Naive RAG hydration on restart
    pipe_restarted = MemoryMeshPipeline(db=db, embedder=shared_embedder, nli=shared_nli)
    assert len(pipe_restarted.naive_rag._chunks) == 3

    # 6. Diamond DAG cascade clearing + provenance deduplication
    pipe.reset_all(keep_telemetry=False)
    def _mk(cid: str, subj: str, text: str, status: ClaimStatus = ClaimStatus.ACTIVE) -> ClaimRecord:
        eid, _, _ = pipe.canonicalizer.resolve_entity(subj)
        cl = ClaimRecord(
            claim_id=cid,
            subject_id=eid,
            subject_name=subj,
            predicate="state",
            object_text="ok",
            claim_text=text,
            t_valid_from="2026-11-01T00:00:00Z",
            t_created="2026-11-01T00:00:00Z",
            pos_evidence=3.8,
            neg_evidence=0.2,
            base_rate=0.5,
            belief=0.63,
            disbelief=0.03,
            uncertainty=0.34,
            confidence=0.80,
            status=status,
        )
        pipe.db.insert_claim(cl)
        return cl

    _mk("clm_a", "svc-a", "svc-a ok", ClaimStatus.ACTIVE)
    _mk("clm_b", "svc-b", "svc-b ok", ClaimStatus.CASCADE_IMPACTED)
    _mk("clm_x", "svc-x", "svc-x ok", ClaimStatus.CASCADE_IMPACTED)
    _mk("clm_c", "svc-c", "svc-c ok", ClaimStatus.CASCADE_IMPACTED)
    _mk("clm_d", "svc-d", "svc-d ok", ClaimStatus.CASCADE_IMPACTED)
    # Duplicate supporting + contradicting provenance on clm_d
    pipe.db.insert_provenance(
        ProvenanceRecord(
            prov_id="prov_d1",
            claim_id="clm_d",
            source_id="src_cicd",
            raw_excerpt="svc-d ok",
            ingested_at="2026-11-01T00:00:00Z",
            extraction_conf=1.0,
            stance=Stance.SUPPORTS,
        )
    )
    pipe.db.insert_provenance(
        ProvenanceRecord(
            prov_id="prov_d2",
            claim_id="clm_d",
            source_id="src_cicd",
            raw_excerpt="svc-d ok duplicate",
            ingested_at="2026-11-01T01:00:00Z",
            extraction_conf=1.0,
            stance=Stance.SUPPORTS,
        )
    )
    pipe.db.insert_provenance(
        ProvenanceRecord(
            prov_id="prov_d3",
            claim_id="clm_d",
            source_id="src_intern_slack",
            raw_excerpt="svc-d broken rumor",
            ingested_at="2026-11-01T02:00:00Z",
            extraction_conf=1.0,
            stance=Stance.CONTRADICTS,
        )
    )
    # Asymmetric diamond: A -> B -> D and A -> X -> C -> D
    pipe.cascade.add_dependency("clm_a", "clm_b", DepType.DEPENDS_ON)
    pipe.cascade.add_dependency("clm_b", "clm_d", DepType.DEPENDS_ON)
    pipe.cascade.add_dependency("clm_a", "clm_x", DepType.DEPENDS_ON)
    pipe.cascade.add_dependency("clm_x", "clm_c", DepType.DEPENDS_ON)
    pipe.cascade.add_dependency("clm_c", "clm_d", DepType.DEPENDS_ON)

    cleared = pipe.cascade.clear_resolved_cascades("clm_a")
    assert set(cleared) == {"clm_b", "clm_x", "clm_c", "clm_d"}
    clm_d_after = pipe.db.get_claim("clm_d")
    assert clm_d_after is not None and clm_d_after.status == ClaimStatus.ACTIVE
    # Deduplicated single src_cicd (tau=0.95, unit=4.0 -> r=3.8, s=0.2)
    assert abs(clm_d_after.pos_evidence - 3.8) < 1e-4
    assert abs(clm_d_after.neg_evidence - 0.2) < 1e-4

    # 7. Conflict resolution re-anchors & clears CASCADE_IMPACTED downstream claims
    pipe.reset_all(keep_telemetry=False)
    rc1 = pipe.ingest_event(
        IngestRequest(
            text="Staff SRE A: auth-svc rate limit is 500 req/s.",
            source_id="src_sre_a",
            source_tier=SourceTier.HUMAN_EXPERT,
            t_valid_from="2026-11-12T10:00:00Z",
            t_created="2026-11-12T10:00:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="auth-svc",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    object_text="500 req/s",
                    claim_text="auth-svc rate limit is 500 req/s in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    auth_c1 = rc1.ingested_claims[0].claim_id
    rc_dep = pipe.ingest_event(
        IngestRequest(
            text="CI/CD: login-ui depends on auth-svc.",
            source_id="src_cicd",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            t_valid_from="2026-11-12T10:05:00Z",
            t_created="2026-11-12T10:05:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="login-ui",
                    subject_type=EntityType.SERVICE,
                    predicate="depends_on",
                    object_text="auth-svc",
                    claim_text="login-ui depends on auth-svc in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    dep_cid = rc_dep.ingested_claims[0].claim_id
    pipe.cascade.add_dependency(auth_c1, dep_cid, DepType.DEPENDS_ON)

    rc2 = pipe.ingest_event(
        IngestRequest(
            text="Staff SRE B: auth-svc rate limit is 200 req/s.",
            source_id="src_sre_b",
            source_tier=SourceTier.HUMAN_EXPERT,
            t_valid_from="2026-11-12T10:20:00Z",
            t_created="2026-11-12T10:20:00Z",
            context_scope={"env": "prod"},
            structured_claims=[
                ExtractedClaim(
                    subject="auth-svc",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    object_text="200 req/s",
                    claim_text="auth-svc rate limit is 200 req/s in prod.",
                    context_scope={"env": "prod"},
                )
            ],
        )
    )
    assert rc2.decisions[0].action == RevisionAction.FLAG_CONFLICT
    dep_during_conflict = pipe.db.get_claim(dep_cid)
    assert dep_during_conflict is not None and dep_during_conflict.status == ClaimStatus.CASCADE_IMPACTED

    conf_id = rc2.decisions[0].conflict_id
    assert conf_id is not None
    pipe.resolve_conflict(conflict_id=conf_id, resolution=ConflictResolutionChoice.ACCEPT_A)
    dep_after_resolve = pipe.db.get_claim(dep_cid)
    assert dep_after_resolve is not None and dep_after_resolve.status == ClaimStatus.ACTIVE

    # Double-resolve guard (must not double-boost confidence)
    with pytest.raises(ValueError, match="already resolved"):
        pipe.resolve_conflict(conflict_id=conf_id, resolution=ConflictResolutionChoice.ACCEPT_A)

    # HITL resolution must be recorded in revision_audit
    auth_audit = pipe.get_claim_audit(auth_c1)
    assert auth_audit is not None
    assert any(a.scores.get("hitl_resolution") == "accept_a" for a in auth_audit.audit_trail)

    # 8. Live provider telemetry & API hygiene checks via TestClient
    app.state.pipeline = pipe
    with TestClient(app) as client:
        # HTTP 409 on double conflict resolution
        r_dup = client.post(
            f"/api/conflicts/{conf_id}/resolve",
            json={"resolution": "accept_a"},
        )
        assert r_dup.status_code == 409

        r_sw = client.post("/api/provider", json={"provider": "gemini", "model": "gemini-2.5-flash"})
        assert r_sw.status_code == 200
        r_tel = client.get("/api/telemetry/summary?format=json")
        assert r_tel.status_code == 200
        tel_json = r_tel.json()
        assert tel_json["model_manifest"]["llm_provider"] == "gemini"
        assert tel_json["model_manifest"]["llm_model"] == "gemini-2.5-flash"

        # Audit dependency direction field
        r_aud = client.get(f"/api/claims/{auth_c1}/audit")
        assert r_aud.status_code == 200
        deps = r_aud.json()["dependencies"]
        assert any(d["direction"] == "downstream" and d["downstream_claim_id"] == dep_cid for d in deps)

        # Preset event objects include ctx_rel, time_rel, delta_a
        r_pre = client.post("/api/demo/preset/P3")
        assert r_pre.status_code == 200
        ev0 = r_pre.json()["events"][-1]
        assert "ctx_rel" in ev0 and "time_rel" in ev0 and "delta_a" in ev0

        # SSE emits canonicalized stage and real nli latency_ms
        r_sse = client.post(
            "/api/ingest/stream",
            json={
                "text": "CI/CD [prod]: worker-z runs Python 3.12.",
                "source_name": "CI/CD Deploy Hook",
                "source_tier": "VERIFIED_SYSTEM",
                "context_scope": {"env": "prod"},
            },
        )
        assert r_sse.status_code == 200
        assert "event: canonicalized" in r_sse.text


# =============================================================================
# 8. Real-World Webhooks (GitHub & PagerDuty) + Audit Report Export
# =============================================================================


def test_webhooks_and_audit_report_export(api_client: TestClient) -> None:
    pipe: MemoryMeshPipeline = app.state.pipeline

    # 1. POST /api/webhooks/github (nested GitHub deployment payload)
    r_gh_nested = api_client.post(
        "/api/webhooks/github",
        json={
            "repository": {"name": "edge-proxy"},
            "deployment": {
                "environment": "prod",
                "ref": "python-3.12",
                "description": "edge-proxy runs Python 3.12 in prod",
            },
            "sender": {"login": "release-bot"},
        },
    )
    assert r_gh_nested.status_code == 200
    gh1 = r_gh_nested.json()
    assert gh1["status"] == "ingested"
    assert gh1["webhook"] == "github"
    assert len(gh1["ingested_claims"]) >= 1
    gh1_cid = gh1["ingested_claims"][0]["claim_id"]
    gh1_provs = pipe.db.get_provenance_for_claim(gh1_cid)
    assert gh1_provs
    assert gh1_provs[0].source_id == "src_cicd"
    assert gh1_provs[0].doc_ref == "GitHub Webhook"
    assert gh1_provs[0].source_tier == SourceTier.VERIFIED_SYSTEM

    # 2. POST /api/webhooks/github (simple flat payload)
    r_gh_simple = api_client.post(
        "/api/webhooks/github",
        json={
            "repo": "search-api",
            "environment": "staging",
            "ref": "v2.4.0",
            "message": "search-api upgraded to v2.4.0 in staging",
        },
    )
    assert r_gh_simple.status_code == 200
    gh2 = r_gh_simple.json()
    assert gh2["status"] == "ingested"
    assert gh2["webhook"] == "github"
    assert len(gh2["ingested_claims"]) >= 1

    # 3. POST /api/webhooks/pagerduty (nested PagerDuty incident payload)
    r_pd_nested = api_client.post(
        "/api/webhooks/pagerduty",
        json={
            "incident": {
                "id": "INC-9042",
                "title": "payments-api rate limit degraded to 250 req/s",
                "service": {"summary": "payments-api"},
                "urgency": "high",
            }
        },
    )
    assert r_pd_nested.status_code == 200
    pd1 = r_pd_nested.json()
    assert pd1["status"] == "ingested"
    assert pd1["webhook"] == "pagerduty"
    assert len(pd1["ingested_claims"]) >= 1
    pd1_cid = pd1["ingested_claims"][0]["claim_id"]
    pd1_provs = pipe.db.get_provenance_for_claim(pd1_cid)
    assert pd1_provs
    assert pd1_provs[0].source_id == "src_pagerduty"
    assert pd1_provs[0].doc_ref == "PagerDuty INC-9042"
    assert pd1_provs[0].source_tier == SourceTier.AUTHORITATIVE_DOC

    # 4. POST /api/webhooks/pagerduty (simple flat payload)
    r_pd_simple = api_client.post(
        "/api/webhooks/pagerduty",
        json={
            "incident_id": "INC-9043",
            "service": "billing-worker",
            "title": "billing-worker elevated error rate in prod",
            "environment": "prod",
        },
    )
    assert r_pd_simple.status_code == 200
    pd2 = r_pd_simple.json()
    assert pd2["status"] == "ingested"
    assert pd2["webhook"] == "pagerduty"
    assert len(pd2["ingested_claims"]) >= 1
    pd2_cid = pd2["ingested_claims"][0]["claim_id"]
    pd2_provs = pipe.db.get_provenance_for_claim(pd2_cid)
    assert pd2_provs and pd2_provs[0].doc_ref == "PagerDuty INC-9043"

    # 5. Seed storyline up to E14 so active, conflicted, cascade-impacted, and quarantined claims all exist
    r_seed = api_client.post("/api/demo/seed", json={"up_to_event": "E14", "reset_first": True})
    assert r_seed.status_code == 200

    # 6. GET /api/export/audit-report (default markdown)
    r_md = api_client.get("/api/export/audit-report")
    assert r_md.status_code == 200
    assert "attachment" in r_md.headers.get("content-disposition", "")
    assert "memorymesh_audit_report.md" in r_md.headers.get("content-disposition", "")
    md_body = r_md.text
    assert "# MemoryMesh Incident Audit Report" in md_body
    assert "## Active Claims" in md_body
    assert "## Unresolved Conflicts" in md_body
    assert "Claim A" in md_body and "Claim B" in md_body
    assert "## Cascade-Impacted Claims" in md_body
    assert "## Quarantined Rumors" in md_body
    assert "## Telemetry Summary" in md_body

    # 7. GET /api/export/audit-report?format=json
    r_json = api_client.get("/api/export/audit-report?format=json")
    assert r_json.status_code == 200
    rep = r_json.json()
    assert rep["summary"]["active_claims_count"] >= 1
    assert rep["summary"]["unresolved_conflicts_count"] >= 1
    assert rep["summary"]["cascade_impacted_count"] >= 1
    assert rep["summary"]["quarantined_rumors_count"] >= 1
    assert len(rep["active_claims"]) == rep["summary"]["active_claims_count"]
    assert len(rep["unresolved_conflicts"]) == rep["summary"]["unresolved_conflicts_count"]
    assert "claim_a_text" in rep["unresolved_conflicts"][0]
    assert "claim_b_text" in rep["unresolved_conflicts"][0]
    assert len(rep["cascade_impacted_claims"]) == rep["summary"]["cascade_impacted_count"]
    assert len(rep["quarantined_rumors"]) == rep["summary"]["quarantined_rumors_count"]
    assert "telemetry" in rep and rep["telemetry"]["total_events"] > 0

    # 8. Invalid format returns 400
    r_bad_fmt = api_client.get("/api/export/audit-report?format=xml")
    assert r_bad_fmt.status_code == 400



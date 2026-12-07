"""FastAPI backend for SNH-AI-03: MemoryMesh — Conflict-Aware Bi-Temporal AI Memory Engine."""

from __future__ import annotations

import os

# CRITICAL macOS ARM64 fix: prevent OMP: Error #15 and SIGSEGV when torch + faiss-cpu coexist
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import torch  # noqa: E402,F401 — initialize PyTorch OpenMP before faiss-cpu

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from app.config import settings
from app.demo_data import (
    SPECTOCLOUD_EVENTS,
    serialize_arena_queries,
    serialize_presets,
)
from app.engine.pipeline import MemoryMeshPipeline
from app.ml.embeddings import resolve_device
from app.models import (
    ClaimStatus,
    ConflictResolutionChoice,
    IngestRequest,
    ResolveConflictRequest,
    SourceTier,
)
from app.telemetry import get_memory_mb

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_RESULTS_PATH = _BACKEND_DIR / "eval" / "results.json"


# =============================================================================
# Request Models (Superset of frontend/src/types.ts + backend/app/models.py)
# =============================================================================


class ProviderSwitchRequest(BaseModel):
    provider: str = Field(description="One of 'ollama', 'groq', 'gemini'")
    model: Optional[str] = Field(default=None, description="Optional model override")


class ApiIngestRequest(IngestRequest):
    llm_provider: Optional[str] = Field(default=None)


class ApiQueryRequest(BaseModel):
    query: str = Field(min_length=1)
    as_of_event: Optional[str] = None
    as_of_ingest: Optional[str] = None
    context_scope: Optional[dict[str, str]] = None
    context_filter: Optional[dict[str, str]] = None
    top_k: int = Field(default=8, ge=1, le=50)
    llm_provider: Optional[str] = None
    scenario_tag: Optional[str] = None


class SeedDemoRequest(BaseModel):
    up_to_event: Optional[str] = None
    preset_id: Optional[str] = None
    reset_first: bool = True


# =============================================================================
# Pipeline Lifecycle & Accessor
# =============================================================================


def _init_pipeline(prewarm: bool = True, auto_seed: bool = True) -> MemoryMeshPipeline:
    pipeline = MemoryMeshPipeline()
    if prewarm:
        try:
            pipeline.embedder._ensure_loaded()
            pipeline.nli._ensure_loaded()
            logger.info("Pre-warmed BGE embeddings + DeBERTa-v3 NLI models.")
        except Exception as exc:
            logger.warning("Model pre-warm warning (will lazy-load on demand): %s", exc)
    if auto_seed:
        try:
            if not pipeline.db.list_claims():
                logger.info("Empty database detected on startup — auto-seeding SpectoCloud InfraOps storyline.")
                pipeline.seed_demo_storyline(reset_first=False)
        except Exception as exc:
            logger.warning("Auto-seed skipped due to error: %s", exc)
    return pipeline


@asynccontextmanager
async def lifespan(app: FastAPI):
    skip_prewarm = os.environ.get("MEMORYMESH_SKIP_PREWARM", "0") == "1"
    auto_seed = os.environ.get("MEMORYMESH_AUTO_SEED", "1") != "0"
    if not hasattr(app.state, "pipeline") or app.state.pipeline is None:
        app.state.pipeline = await asyncio.to_thread(_init_pipeline, not skip_prewarm, auto_seed)
    yield


app = FastAPI(
    title="MemoryMesh API (SNH-AI-03)",
    description="Conflict-Aware, Bi-Temporal AI Memory Engine with Local DeBERTa-v3 NLI, Hansson Belief Revision, Subjective Logic, and ATMS Cascades.",
    version="1.0.0",
    lifespan=lifespan,
)

_cors_origins = settings.cors_origins_list
_cors_wildcard = not _cors_origins or "*" in _cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _cors_wildcard else _cors_origins,
    allow_credentials=not _cors_wildcard,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_pipeline(request: Request) -> MemoryMeshPipeline:
    pipeline: Optional[MemoryMeshPipeline] = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        pipeline = _init_pipeline(prewarm=False, auto_seed=False)
        request.app.state.pipeline = pipeline
    return pipeline


# =============================================================================
# Helper Serializers (100% alignment with frontend/src/types.ts)
# =============================================================================


def _parse_context_scope(
    context_scope: Optional[str],
    scope_env: Optional[str],
    scope_region: Optional[str],
) -> Optional[dict[str, str]]:
    scope: dict[str, str] = {}
    if context_scope:
        raw = context_scope.strip()
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    scope.update({str(k): str(v) for k, v in parsed.items() if v is not None and str(v).strip()})
            except json.JSONDecodeError:
                pass
        else:
            for part in raw.split(","):
                if "=" in part:
                    k, v = part.split("=", 1)
                    if k.strip() and v.strip():
                        scope[k.strip()] = v.strip()
    if scope_env and scope_env.strip():
        scope["env"] = scope_env.strip()
    if scope_region and scope_region.strip():
        scope["region"] = scope_region.strip()
    return scope or None


def _enrich_graph_response(pipeline: MemoryMeshPipeline, snapshot: dict[str, Any]) -> dict[str, Any]:
    """Ensure graph nodes, edges, and timeline_ticks match frontend/src/types.ts 100%."""
    all_claims = {c.claim_id: c for c in pipeline.db.list_claims()}
    all_conflicts = pipeline._list_all_conflicts()

    # Map claim_id -> active unresolved conflict_id (if any)
    claim_conflict_map: dict[str, str] = {}
    for conf in all_conflicts:
        if not conf.is_resolved:
            claim_conflict_map.setdefault(conf.claim_a_id, conf.conflict_id)
            claim_conflict_map.setdefault(conf.claim_b_id, conf.conflict_id)

    # Batch-fetch provenance in 1 SQL query instead of N+1
    prov_grouped = pipeline.db.get_all_provenance_grouped()
    prov_cache: dict[str, tuple[Optional[str], Optional[str]]] = {}
    for cid, provs in prov_grouped.items():
        if provs:
            p0 = provs[0]
            prov_cache[cid] = (
                p0.source_name or p0.source_id,
                p0.source_tier.value if p0.source_tier else None,
            )

    nodes = []
    for n in snapshot.get("nodes", []):
        nodes.append(
            {
                **n,
                "canonical_name": n.get("canonical_name") or n.get("label"),
                "active_claims": n.get("active_claims", n.get("claim_count", 0)),
            }
        )

    edges = []
    for e in snapshot.get("edges", []):
        cid = e.get("claim_id") or e.get("id")
        claim = all_claims.get(cid)
        src_name, src_tier = prov_cache.get(cid, (None, None))
        enriched = {
            **e,
            "belief": round(claim.belief, 4) if claim else None,
            "disbelief": round(claim.disbelief, 4) if claim else None,
            "uncertainty": round(claim.uncertainty, 4) if claim else None,
            "superseded_by": claim.superseded_by if claim else None,
            "source_name": src_name,
            "source_tier": src_tier,
            "conflict_id": claim_conflict_map.get(cid),
        }
        edges.append(enriched)

    timeline_ticks = []
    for idx, pt in enumerate(snapshot.get("timeline_ticks", [])):
        ts = pt.get("timestamp") or pt.get("t_valid_from") or pt.get("t_created") or ""
        timeline_ticks.append(
            {
                "timestamp": ts,
                "t_valid_from": pt.get("t_valid_from") or ts,
                "t_created": pt.get("t_created") or ts,
                "label": pt.get("label", f"T{idx + 1}"),
                "event_id": pt.get("event_id") or pt.get("claim_id"),
                "description": pt.get("label"),
                "kind": pt.get("kind", "event"),
                "status": pt.get("status"),
            }
        )

    return {
        "nodes": nodes,
        "edges": edges,
        "counts": snapshot.get("counts", {}),
        "stats": snapshot.get("stats", {}),
        "timeline_ticks": timeline_ticks,
    }


def _serialize_claim_audit(pipeline: MemoryMeshPipeline, claim_id: str) -> dict[str, Any]:
    """Serialize ClaimAuditResponse to match frontend/src/types.ts ClaimAuditResponse."""
    audit = pipeline.get_claim_audit(claim_id)
    if audit is None:
        raise HTTPException(status_code=404, detail=f"Claim not found: {claim_id}")

    c = audit.claim
    op = audit.opinion

    prov_list = [
        {
            "prov_id": p.prov_id,
            "source_id": p.source_id,
            "source_name": p.source_name or p.source_id,
            "source_tier": p.source_tier.value if p.source_tier else "USER_CHAT",
            "trust_reliability": p.source_reliability,
            "raw_excerpt": p.raw_excerpt,
            "doc_ref": p.doc_ref,
            "ingested_at": p.ingested_at,
            "extraction_conf": p.extraction_conf,
            "stance": p.stance.value,
        }
        for p in audit.provenance
    ]

    conflict_list = []
    for conf in audit.conflicts:
        ca = pipeline.db.get_claim(conf.claim_a_id)
        cb = pipeline.db.get_claim(conf.claim_b_id)
        pa = pipeline.db.get_provenance_for_claim(conf.claim_a_id)
        pb = pipeline.db.get_provenance_for_claim(conf.claim_b_id)
        conflict_list.append(
            {
                "conflict_id": conf.conflict_id,
                "claim_a_id": conf.claim_a_id,
                "claim_b_id": conf.claim_b_id,
                "claim_a_text": ca.claim_text if ca else conf.claim_a_id,
                "claim_b_text": cb.claim_text if cb else conf.claim_b_id,
                "claim_a_source": (pa[0].source_name or pa[0].source_id) if pa else None,
                "claim_b_source": (pb[0].source_name or pb[0].source_id) if pb else None,
                "nli_contra": conf.nli_contra,
                "structural_clash": bool(conf.structural_clash),
                "resolution_action": conf.resolution_action,
                "resolution_reason": conf.resolution_reason,
                "is_resolved": bool(conf.is_resolved),
                "resolved_at": conf.resolved_at,
            }
        )

    deps_list = []
    for direction, dep_group in (
        ("upstream", audit.upstream_dependencies),
        ("downstream", audit.downstream_dependencies),
    ):
        for d in dep_group:
            up = pipeline.db.get_claim(d.upstream_claim_id)
            down = pipeline.db.get_claim(d.downstream_claim_id)
            deps_list.append(
                {
                    "dep_id": d.dep_id,
                    "direction": direction,
                    "upstream_claim_id": d.upstream_claim_id,
                    "downstream_claim_id": d.downstream_claim_id,
                    "upstream_text": up.claim_text if up else d.upstream_claim_id,
                    "downstream_text": down.claim_text if down else d.downstream_claim_id,
                    "dep_type": d.dep_type.value,
                    "condition_expr": d.condition_expr,
                    "status": (down.status.value if down else None),
                }
            )

    revision_history = [
        {
            "audit_id": a.audit_id,
            "timestamp": a.timestamp,
            "incoming_claim_id": a.incoming_claim_id,
            "target_claim_id": a.target_claim_id,
            "action": a.action.value,
            "scores": a.scores,
            "cascade_ids": a.cascade_ids,
        }
        for a in audit.audit_trail
    ]

    return {
        "claim_id": c.claim_id,
        "subject_name": c.subject_name or c.subject_id,
        "predicate": c.predicate,
        "object_text": c.object_text,
        "claim_text": c.claim_text,
        "status": c.status.value,
        "context_scope": c.context_scope,
        "t_valid_from": c.t_valid_from,
        "t_valid_to": c.t_valid_to,
        "t_created": c.t_created,
        "t_expired": c.t_expired,
        "subjective_logic": {
            "belief": round(op.belief, 4),
            "disbelief": round(op.disbelief, 4),
            "uncertainty": round(op.uncertainty, 4),
            "base_rate": round(op.base_rate, 4),
            "confidence": round(op.confidence, 4),
            "pos_evidence": round(op.pos_evidence, 4),
            "neg_evidence": round(op.neg_evidence, 4),
        },
        "cascade_warning": c.cascade_warning,
        "superseded_by": c.superseded_by,
        "provenance": prov_list,
        "revision_history": revision_history,
        "conflicts": conflict_list,
        "dependencies": deps_list,
    }


def _serialize_compare_response(
    pipeline: MemoryMeshPipeline,
    raw_compare: Any,
    context_scope: Optional[dict[str, str]],
) -> dict[str, Any]:
    """Map pipeline.compare_query() output to frontend/src/types.ts CompareQueryResponse."""
    mm = raw_compare.memorymesh
    rag = raw_compare.naive_rag

    # Build MemoryMesh active_claims (union of active_facts, conflicts, cascade_warnings)
    all_mm_items = [*mm.active_facts, *mm.conflicts, *mm.cascade_warnings]
    active_claims = []
    for item in all_mm_items:
        c = item.claim
        p0 = item.provenance[0] if item.provenance else None
        active_claims.append(
            {
                "claim_id": c.claim_id,
                "claim_text": c.claim_text,
                "status": c.status.value,
                "confidence": round(c.confidence, 4),
                "source_name": (p0.source_name or p0.source_id) if p0 else "MemoryMesh",
                "source_tier": (p0.source_tier.value if p0 and p0.source_tier else "VERIFIED_SYSTEM"),
                "context_scope": c.context_scope,
                "t_valid_from": c.t_valid_from,
                "t_valid_to": c.t_valid_to,
            }
        )

    conflict_alerts = [
        f"CONFLICT: {item.claim.claim_text} (conf={item.claim.confidence:.2f})"
        for item in mm.conflicts
    ]
    cascade_alerts = [
        f"CASCADE: {item.claim.claim_text}"
        + (f" — {item.claim.cascade_warning}" if item.claim.cascade_warning else "")
        for item in mm.cascade_warnings
    ]

    # Inspect Naive RAG chunks dynamically against DB claims & provenance excerpts
    from app.engine.revision import parse_iso_utc

    all_claims = pipeline.db.list_claims()
    prov_grouped = pipeline.db.get_all_provenance_grouped()
    t_e_cmp = parse_iso_utc(raw_compare.as_of_event) if raw_compare.as_of_event else None

    quarantined_excerpts: set[str] = set()
    quarantined_texts: list[str] = []
    superseded_excerpts: set[str] = set()
    superseded_claim_texts: list[str] = []
    active_excerpts: set[str] = set()

    for c in all_claims:
        provs = prov_grouped.get(c.claim_id, [])
        excerpts = {p.raw_excerpt.strip().lower() for p in provs if p.raw_excerpt}
        if c.status == ClaimStatus.QUARANTINED:
            quarantined_excerpts.update(excerpts)
            quarantined_texts.append(c.claim_text.strip().lower())
            continue

        # Determine if this claim is stale at the query time (live or as_of_event)
        is_claim_stale = False
        if t_e_cmp is not None:
            c_from = parse_iso_utc(c.t_valid_from)
            c_to = parse_iso_utc(c.t_valid_to) if c.t_valid_to else None
            if c_to is not None and c_to <= t_e_cmp:
                is_claim_stale = True
            elif c_from > t_e_cmp:
                is_claim_stale = True
        else:
            if c.status in (ClaimStatus.SUPERSEDED, ClaimStatus.MODIFIED):
                is_claim_stale = True

        if is_claim_stale:
            superseded_excerpts.update(excerpts)
            superseded_claim_texts.append(c.claim_text.strip().lower())
        else:
            active_excerpts.update(excerpts)

    rag_chunks = []
    rag_warnings: list[str] = []
    stale_hits = 0
    rumor_hits = 0
    for ch in rag.retrieved_chunks:
        low_text = ch.text.strip().lower()
        low_src = (ch.source_name or "").lower()
        is_rumor = (
            low_text in quarantined_excerpts
            or "rumor" in low_src
            or any(qt in low_text for qt in quarantined_texts if len(qt) > 10)
        )
        is_stale = (
            not is_rumor
            and low_text not in active_excerpts
            and (
                low_text in superseded_excerpts
                or any(st in low_text for st in superseded_claim_texts if len(st) > 10)
            )
        )
        if is_rumor:
            rumor_hits += 1
        if is_stale:
            stale_hits += 1
        rag_chunks.append(
            {
                "text": ch.text,
                "score": round(ch.score, 4),
                "source": ch.source_name or "Unknown",
                "timestamp": ch.timestamp,
                "is_stale": is_stale,
                "is_rumor": is_rumor,
            }
        )

    if rumor_hits > 0:
        rag_warnings.append(f"Retrieved {rumor_hits} unverified/quarantined rumor chunk(s) without trust filtering.")
    if stale_hits > 0:
        rag_warnings.append(f"Retrieved {stale_hits} superseded/stale historical chunk(s) without temporal bounds.")
    if raw_compare.as_of_event:
        rag_warnings.append("Naive Vector RAG ignores bi-temporal as_of_event time-travel filters.")
    if conflict_alerts:
        rag_warnings.append("Naive Vector RAG has no conflict detection — may silently pick one side.")
    if cascade_alerts:
        rag_warnings.append("Naive Vector RAG has no dependency graph — misses downstream cascade warnings.")

    # Compute out_of_scope count
    out_of_scope = 0
    if context_scope:
        from app.engine.revision import classify_context_relation
        from app.models import ContextRelation

        out_of_scope = sum(
            1
            for c in all_claims
            if classify_context_relation(c.context_scope, context_scope) == ContextRelation.DISJOINT
        )

    diff_highlights: list[str] = []
    if mm.filtered_counts.get("superseded", 0) > 0:
        diff_highlights.append(
            f"MemoryMesh filtered out {mm.filtered_counts['superseded']} superseded historical claim(s)."
        )
    if mm.filtered_counts.get("quarantined", 0) > 0:
        diff_highlights.append(
            f"MemoryMesh quarantined {mm.filtered_counts['quarantined']} low-trust rumor claim(s)."
        )
    if conflict_alerts:
        diff_highlights.append(f"MemoryMesh surfaced {len(conflict_alerts)} unresolved conflict alert(s).")
    if cascade_alerts:
        diff_highlights.append(f"MemoryMesh surfaced {len(cascade_alerts)} downstream ATMS cascade warning(s).")

    return {
        "query": raw_compare.query,
        "as_of_event": raw_compare.as_of_event,
        "context_scope": context_scope,
        "naive_rag": {
            "answer": rag.answer,
            "retrieved_chunks": rag_chunks,
            "warnings": rag_warnings,
            "latency_ms": rag.latency_ms,
            "tokens_used": rag.tokens_used,
        },
        "memorymesh": {
            "answer": mm.answer,
            "active_claims": active_claims,
            "conflict_alerts": conflict_alerts,
            "cascade_alerts": cascade_alerts,
            "filtered_out": {
                "superseded": int(mm.filtered_counts.get("superseded", 0)),
                "quarantined": int(mm.filtered_counts.get("quarantined", 0)),
                "out_of_scope": out_of_scope,
            },
            "latency_ms": mm.latency_ms,
            "tokens_used": mm.tokens_used,
        },
        "diff_highlights": diff_highlights,
    }


def _serialize_telemetry_summary(raw: dict[str, Any]) -> dict[str, Any]:
    """Serialize TelemetryRecorder.get_summary() to match frontend/src/types.ts TelemetrySummary."""
    stages_dict = raw.get("stages", {})
    manifest = raw.get("model_manifest", {})

    nli_stage = stages_dict.get("nli", {})
    ret_stage = stages_dict.get("retrieve", {})
    rev_stage = stages_dict.get("revise", {})
    ext_stage = stages_dict.get("extract", {})

    ingest_p50 = round(
        float(ext_stage.get("p50_ms", 0.0))
        + float(ret_stage.get("p50_ms", 0.0))
        + float(nli_stage.get("p50_ms", 0.0))
        + float(rev_stage.get("p50_ms", 0.0)),
        2,
    )

    stages_list = [
        {
            "stage": st_name,
            "calls": int(m.get("count", 0)),
            "p50_ms": float(m.get("p50_ms", 0.0)),
            "p95_ms": float(m.get("p95_ms", 0.0)),
            "tokens": int(m.get("total_tokens", 0)),
        }
        for st_name, m in stages_dict.items()
    ]

    return {
        "total_events": int(raw.get("event_count", 0)),
        "nli_p50_ms": float(nli_stage.get("p50_ms", 0.0)),
        "nli_p95_ms": float(nli_stage.get("p95_ms", 0.0)),
        "retrieval_p50_ms": float(ret_stage.get("p50_ms", 0.0)),
        "retrieval_p95_ms": float(ret_stage.get("p95_ms", 0.0)),
        "ingest_p50_ms": ingest_p50,
        "total_llm_tokens": int(raw.get("total_tokens", 0)),
        "nli_pairs_evaluated": int(raw.get("total_nli_pairs", 0)),
        "llm_conflict_tokens_saved": int(raw.get("llm_conflict_tokens_saved", 0)),
        "token_savings_pct": float(raw.get("token_savings_pct", 0.0)),
        "rss_mb": float(raw.get("rss_mb", 0.0)),
        "mps_mb": float(raw.get("mps_mb", 0.0)),
        "device": str(manifest.get("nli_device", resolve_device(settings.ml_device))),
        "models": {
            "llm": f"{manifest.get('llm_provider', settings.resolved_llm_provider)} / {manifest.get('llm_model', settings.active_llm_model)}",
            "nli": str(manifest.get("nli_model", settings.nli_model_name)),
            "embeddings": str(manifest.get("embedding_model", settings.embedding_model_name)),
        },
        "stages": stages_list,
        "stages_by_name": stages_dict,
        "model_manifest": manifest,
        "markdown_checklist": raw.get("checklist_markdown", ""),
        "checklist_markdown": raw.get("checklist_markdown", ""),
    }


# =============================================================================
# 1. Health & Runtime Provider Switching
# =============================================================================


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    rss_mb, mps_mb = get_memory_mb()
    prov_info = pipeline.llm.get_active_provider()
    nli_loaded = getattr(pipeline.nli, "_model", None) is not None
    embed_loaded = getattr(pipeline.embedder, "_model", None) is not None
    device = resolve_device(settings.ml_device)
    claims = pipeline.db.list_claims()
    entities = pipeline.db.list_entities()

    return {
        "status": "ok",
        "device": device,
        "ml_device": device,
        "rss_mb": rss_mb,
        "mps_mb": mps_mb,
        "llm_provider": prov_info["provider"],
        "llm_model": prov_info["model"],
        "available_providers": prov_info["available_providers"],
        "models_loaded": bool(nli_loaded and embed_loaded),
        "nli_loaded": nli_loaded,
        "embeddings_loaded": embed_loaded,
        "nli_model": settings.nli_model_name,
        "embed_model": settings.embedding_model_name,
        "claim_count": len(claims),
        "entity_count": len(entities),
    }


@app.post("/api/provider")
async def switch_provider(req: ProviderSwitchRequest, request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    try:
        info = pipeline.llm.set_provider(req.provider, req.model)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", **info}


# =============================================================================
# 2. Bi-Temporal Knowledge Graph
# =============================================================================


@app.get("/api/graph")
async def get_graph(
    request: Request,
    as_of_event: Optional[str] = Query(default=None),
    as_of_ingest: Optional[str] = Query(default=None),
    context_scope: Optional[str] = Query(default=None),
    scope_env: Optional[str] = Query(default=None),
    scope_region: Optional[str] = Query(default=None),
    include_quarantined: bool = Query(default=True),
    include_inactive: bool = Query(default=True),
) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    parsed_scope = _parse_context_scope(context_scope, scope_env, scope_region)
    def _build_graph() -> dict[str, Any]:
        snap = pipeline.get_graph_snapshot(
            as_of_event=as_of_event,
            as_of_ingest=as_of_ingest,
            context_scope=parsed_scope,
            include_quarantined=include_quarantined,
            include_inactive=include_inactive,
        )
        return _enrich_graph_response(pipeline, snap)

    return await asyncio.to_thread(_build_graph)


# =============================================================================
# 3. Ingestion (REST + 4-Stage Live SSE Stream)
# =============================================================================


@app.post("/api/ingest")
async def ingest_event(req: ApiIngestRequest, request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    resp = await asyncio.to_thread(pipeline.ingest_event, req, llm_provider=req.llm_provider)
    return resp.model_dump()


@app.post("/api/ingest/stream")
async def ingest_event_stream(req: ApiIngestRequest, request: Request) -> EventSourceResponse:
    pipeline = get_pipeline(request)

    async def event_generator():
        try:
            async for ev in pipeline.ingest_event_stream(req, llm_provider=req.llm_provider):
                stage = ev.get("stage", "")
                data = ev.get("data", {})

                if stage == "extracted":
                    claims = data.get("claims", [])
                    triples = [
                        {
                            "subject": c.get("subject", ""),
                            "predicate": c.get("predicate", ""),
                            "object_text": c.get("object_text", ""),
                            "claim_text": c.get("claim_text", ""),
                            "context_scope": c.get("context_scope", {}),
                        }
                        for c in claims
                    ]
                    yield {
                        "event": "extract_canonicalize",
                        "data": json.dumps(
                            {
                                "stage": "extract_canonicalize",
                                "extracted_triples": triples,
                                "claims": triples,
                                "count": len(triples),
                            }
                        ),
                    }

                elif stage == "canonicalized":
                    yield {
                        "event": "canonicalized",
                        "data": json.dumps(
                            {
                                "stage": "canonicalized",
                                "canonicalized": data,
                            }
                        ),
                    }

                elif stage == "nli_scored":
                    scores = data.get("scores", [])
                    top = max(scores, key=lambda s: float(s.get("p_contra_eff", 0.0))) if scores else None
                    p_contra = float(top["p_contra_eff"]) if top else 0.0
                    p_entail = float(top["p_entail"]) if top else 0.0
                    p_neutral = max(0.0, round(1.0 - min(1.0, p_contra + p_entail), 3))
                    nli_ms = round(float(data.get("latency_ms", 0.0)), 2)
                    yield {
                        "event": "nli_scores",
                        "data": json.dumps(
                            {
                                "stage": "nli_scores",
                                "nli": {
                                    "candidate_claim": top.get("target_claim_text") if top else None,
                                    "p_contra": round(p_contra, 4),
                                    "p_entail": round(p_entail, 4),
                                    "p_neutral": p_neutral,
                                    "structural_clash": bool(top.get("structural_clash")) if top else False,
                                    "latency_ms": nli_ms,
                                    "llm_tokens_used": 0,
                                },
                                "nli_pairs_evaluated": data.get("nli_pairs_evaluated", 0),
                                "llm_conflict_tokens_saved": data.get("llm_conflict_tokens_saved", 0),
                            }
                        ),
                    }

                elif stage == "revised":
                    dec = data.get("decision", {})
                    sc = dec.get("scores", {}) or {}
                    yield {
                        "event": "revision_decision",
                        "data": json.dumps(
                            {
                                "stage": "revision_decision",
                                "decision": {
                                    "action": dec.get("action", "ASSERT"),
                                    "reason": dec.get("reason", "Evaluated deterministic Hansson R0-R8 rules"),
                                    "authority_delta": sc.get("delta_A"),
                                    "ctx_rel": sc.get("ctx_rel"),
                                    "time_rel": sc.get("time_rel"),
                                },
                                "claim": data.get("claim"),
                            }
                        ),
                    }

                elif stage == "cascaded":
                    impacted = data.get("cascade_impacted_ids", [])
                    cleared = data.get("cleared_cascade_ids", [])
                    summary = (
                        f"{len(impacted)} downstream claim(s) marked CASCADE_IMPACTED"
                        if impacted
                        else (
                            f"Auto-reconciled {len(cleared)} downstream cascade claim(s)."
                            if cleared
                            else "Graph updated cleanly with zero downstream cascade impact."
                        )
                    )
                    yield {
                        "event": "cascade_and_graph",
                        "data": json.dumps(
                            {
                                "stage": "cascade_and_graph",
                                "cascade": {
                                    "impacted_claims": impacted,
                                    "cleared_claims": cleared,
                                    "summary": summary,
                                },
                            }
                        ),
                    }

                elif stage == "complete":
                    impacted_all = data.get("cascade_impacted_ids", [])
                    cleared_all = data.get("cleared_cascade_ids", [])
                    complete_summary = (
                        f"{len(impacted_all)} downstream claim(s) impacted."
                        if impacted_all
                        else (
                            f"Auto-reconciled {len(cleared_all)} downstream cascade claim(s)."
                            if cleared_all
                            else "Ingestion complete."
                        )
                    )
                    yield {
                        "event": "complete",
                        "data": json.dumps(
                            {
                                "stage": "done",
                                "cascade": {
                                    "impacted_claims": impacted_all,
                                    "cleared_claims": cleared_all,
                                    "summary": complete_summary,
                                },
                                "result": data,
                            }
                        ),
                    }
        except Exception as exc:
            logger.exception("SSE ingest stream error")
            yield {
                "event": "error",
                "data": json.dumps({"stage": "error", "error": str(exc)}),
            }

    return EventSourceResponse(event_generator())


# =============================================================================
# 4. Claim Audit Drawer & Human-in-the-Loop Conflict Resolution
# =============================================================================


@app.get("/api/claims/{claim_id}/audit")
async def get_claim_audit(claim_id: str, request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    return await asyncio.to_thread(_serialize_claim_audit, pipeline, claim_id)


@app.post("/api/conflicts/{conflict_id}/resolve")
async def resolve_conflict(
    conflict_id: str,
    req: ResolveConflictRequest,
    request: Request,
) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    try:
        res = await asyncio.to_thread(
            pipeline.resolve_conflict,
            conflict_id=conflict_id,
            resolution=req.resolution,
            resolution_note=req.reason or "Resolved via Human-in-the-Loop Audit Drawer",
        )
    except ValueError as exc:
        msg = str(exc)
        status_code = 409 if "already resolved" in msg.lower() else (404 if "not found" in msg.lower() else 400)
        raise HTTPException(status_code=status_code, detail=msg) from exc

    return {
        "status": "resolved",
        "conflict_id": conflict_id,
        "resolution": req.resolution.value if isinstance(req.resolution, ConflictResolutionChoice) else str(req.resolution),
        "conflict": res.conflict.model_dump(),
        "updated_claim_ids": res.updated_claim_ids,
        "cascade_impacted_ids": res.cascade_impacted_ids,
    }


# =============================================================================
# 5. MemoryMesh QA & Side-by-Side Arena Comparison
# =============================================================================


@app.post("/api/query")
async def query_memory(req: ApiQueryRequest, request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    scope = req.context_scope or req.context_filter
    resp = await asyncio.to_thread(
        pipeline.query_memory,
        query=req.query,
        as_of_event=req.as_of_event,
        as_of_ingest=req.as_of_ingest,
        context_scope=scope,
        top_k=req.top_k,
        scenario_tag=req.scenario_tag,
        llm_provider=req.llm_provider,
    )
    return resp.model_dump()


@app.post("/api/query/compare")
async def query_compare(req: ApiQueryRequest, request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    scope = req.context_scope or req.context_filter
    def _run_and_serialize() -> dict[str, Any]:
        raw = pipeline.compare_query(
            query=req.query,
            as_of_event=req.as_of_event,
            as_of_ingest=req.as_of_ingest,
            context_scope=scope,
            top_k=req.top_k,
            llm_provider=req.llm_provider,
        )
        return _serialize_compare_response(pipeline, raw, scope)

    return await asyncio.to_thread(_run_and_serialize)


# =============================================================================
# 6. SpectoV AI Track Telemetry & Benchmarks
# =============================================================================


@app.get("/api/telemetry/summary")
async def telemetry_summary(
    request: Request,
    format: str = Query(default="json"),
) -> Any:
    pipeline = get_pipeline(request)
    prov_info = pipeline.llm.get_active_provider()
    raw = await asyncio.to_thread(
        pipeline.telemetry.get_summary,
        llm_provider=prov_info["provider"],
        llm_model=prov_info["model"],
    )
    if format.strip().lower() == "markdown":
        return PlainTextResponse(raw.get("checklist_markdown", ""), media_type="text/markdown")
    return _serialize_telemetry_summary(raw)


@app.get("/api/benchmarks")
async def get_benchmarks() -> dict[str, Any]:
    if not _RESULTS_PATH.exists():
        raise HTTPException(
            status_code=404,
            detail="Benchmark results not yet generated. Call POST /api/benchmarks/run or run backend/eval/run_benchmarks.py.",
        )
    try:
        return json.loads(_RESULTS_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read benchmark results: {exc}") from exc


@app.post("/api/benchmarks/run")
async def run_benchmarks_endpoint(request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    try:
        from eval.run_benchmarks import run_full_benchmark_suite

        report = await asyncio.to_thread(
            run_full_benchmark_suite,
            embedder=pipeline.embedder,
            nli=pipeline.nli,
            output_path=_RESULTS_PATH,
        )
        return report
    except Exception as exc:
        logger.exception("Benchmark execution failed")
        raise HTTPException(status_code=500, detail=f"Benchmark execution failed: {exc}") from exc


# =============================================================================
# 7. SpectoCloud InfraOps Demo Controls (Seed / Presets / Reset / Metadata)
# =============================================================================


@app.post("/api/demo/seed")
async def demo_seed(
    request: Request,
    body: Optional[SeedDemoRequest] = None,
) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    req_body = body or SeedDemoRequest()
    responses = await asyncio.to_thread(
        pipeline.seed_demo_storyline,
        up_to_event=req_body.up_to_event,
        preset_id=req_body.preset_id,
        reset_first=req_body.reset_first,
    )
    decisions_summary = [
        {
            "claim_id": d.incoming_claim_id,
            "action": d.action.value,
            "reason": d.reason,
            "cascade_ids": d.cascade_impacted_ids,
        }
        for r in responses
        for d in r.decisions
    ]
    return {
        "status": "seeded",
        "events_ingested": len(responses),
        "decisions": decisions_summary,
        "total_nli_pairs": sum(r.nli_pairs_evaluated for r in responses),
        "llm_conflict_tokens_saved": sum(r.llm_conflict_tokens_saved for r in responses),
    }


@app.post("/api/demo/preset/{preset_id}")
async def demo_preset(preset_id: str, request: Request) -> dict[str, Any]:
    from app.demo_data import get_events_for_preset

    pipeline = get_pipeline(request)
    key = preset_id.strip().upper()

    try:
        if key == "ALL":
            responses = await asyncio.to_thread(
                pipeline.seed_demo_storyline,
                preset_id="ALL",
                reset_first=True,
            )
            focus_responses = responses
        else:
            preset_events = get_events_for_preset(key)
            target_event_id = preset_events[-1].event_id
            responses = await asyncio.to_thread(
                pipeline.seed_demo_storyline,
                up_to_event=target_event_id,
                reset_first=True,
            )
            focus_responses = responses[-len(preset_events) :]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    events_out = []
    for resp in focus_responses:
        dec = resp.decisions[-1] if resp.decisions else None
        top_nli = (
            max(resp.nli_scores, key=lambda s: s.p_contra_eff)
            if resp.nli_scores
            else None
        )
        claims_out = []
        for c in resp.ingested_claims:
            subj = pipeline.db.get_entity(c.subject_id)
            d = c.model_dump()
            d["subject"] = subj.canonical_name if subj else c.subject_id
            claims_out.append(d)
        dec_scores = (dec.scores if dec and dec.scores else {})
        events_out.append(
            {
                "action": dec.action.value if dec else "ASSERT",
                "reason": dec.reason if dec else "Ingested event",
                "ctx_rel": dec_scores.get("ctx_rel"),
                "time_rel": dec_scores.get("time_rel"),
                "delta_a": dec_scores.get("delta_A"),
                "cascade_ids": resp.cascade_impacted_ids,
                "nli": {
                    "p_contra": round(top_nli.p_contra_eff, 4) if top_nli else 0.0,
                    "p_entail": round(top_nli.p_entail, 4) if top_nli else 0.0,
                    "structural_clash": bool(top_nli.structural_clash) if top_nli else False,
                    "latency_ms": resp.latency_ms,
                    "llm_tokens_used": 0,
                },
                "claims": claims_out,
            }
        )

    return {
        "status": "ok",
        "preset_id": key,
        "events_ingested": len(responses),
        "events": events_out,
    }


@app.post("/api/demo/reset")
async def demo_reset(request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)
    await asyncio.to_thread(pipeline.reset_all, keep_telemetry=False)
    return {"status": "reset"}


@app.get("/api/demo/metadata")
async def demo_metadata() -> dict[str, Any]:
    return {
        "storyline": "SpectoCloud InfraOps",
        "total_events": len(SPECTOCLOUD_EVENTS),
        "presets": serialize_presets(),
        "arena_queries": serialize_arena_queries(),
    }


# =============================================================================
# 8. Real-World Webhook Ingestion (GitHub & PagerDuty)
# =============================================================================


@app.post("/api/webhooks/github")
async def webhook_github(payload: dict[str, Any], request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)

    repo_raw = payload.get("repository")
    if isinstance(repo_raw, dict):
        repo = str(repo_raw.get("name") or repo_raw.get("full_name") or "unknown-repo")
    elif isinstance(repo_raw, str) and repo_raw.strip():
        repo = repo_raw.strip()
    else:
        repo = str(payload.get("repo") or "unknown-repo")

    deployment = payload.get("deployment") if isinstance(payload.get("deployment"), dict) else {}
    release = payload.get("release") if isinstance(payload.get("release"), dict) else {}
    head_commit = payload.get("head_commit") if isinstance(payload.get("head_commit"), dict) else {}
    sender_raw = payload.get("sender")
    sender_login = (
        sender_raw.get("login")
        if isinstance(sender_raw, dict)
        else (sender_raw if isinstance(sender_raw, str) else None)
    )

    environment = str(
        deployment.get("environment")
        or payload.get("environment")
        or payload.get("env")
        or "prod"
    ).strip()
    ref = str(
        deployment.get("ref")
        or release.get("tag_name")
        or payload.get("ref")
        or ""
    ).strip()
    description = str(
        deployment.get("description")
        or release.get("body")
        or release.get("name")
        or head_commit.get("message")
        or payload.get("message")
        or payload.get("description")
        or ""
    ).strip()
    t_valid_from = (
        deployment.get("created_at")
        or release.get("published_at")
        or head_commit.get("timestamp")
        or payload.get("timestamp")
        or payload.get("t_valid_from")
    )

    if description and ref:
        text = f"GitHub Deploy [{environment}]: {repo} deployed {ref} — {description}"
    elif description:
        text = f"GitHub Deploy [{environment}]: {repo} — {description}"
    elif ref:
        text = f"GitHub Deploy [{environment}]: {repo} runs {ref}."
    else:
        text = f"GitHub Deploy [{environment}]: {repo} deployment event received."

    if sender_login:
        text = f"{text} (triggered by {sender_login})"

    context_scope: dict[str, str] = {}
    if environment:
        context_scope["env"] = environment
    if payload.get("region"):
        context_scope["region"] = str(payload["region"]).strip()

    ingest_req = IngestRequest(
        text=text,
        source_id="src_cicd",
        source_name="GitHub Deploy Webhook",
        source_tier=SourceTier.VERIFIED_SYSTEM,
        doc_ref="GitHub Webhook",
        t_valid_from=str(t_valid_from) if t_valid_from else None,
        context_scope=context_scope or None,
        scenario_tag="webhook_github",
    )
    resp = await asyncio.to_thread(pipeline.ingest_event, ingest_req)
    return {"status": "ingested", "webhook": "github", **resp.model_dump()}


@app.post("/api/webhooks/pagerduty")
async def webhook_pagerduty(payload: dict[str, Any], request: Request) -> dict[str, Any]:
    pipeline = get_pipeline(request)

    event_obj = payload.get("event") if isinstance(payload.get("event"), dict) else {}
    event_data = event_obj.get("data") if isinstance(event_obj.get("data"), dict) else {}
    incident = payload.get("incident") if isinstance(payload.get("incident"), dict) else event_data

    incident_id = str(
        incident.get("id")
        or incident.get("incident_number")
        or payload.get("incident_id")
        or payload.get("id")
        or "INC-UNKNOWN"
    ).strip()
    title = str(
        incident.get("title")
        or incident.get("summary")
        or payload.get("title")
        or payload.get("message")
        or "Incident triggered"
    ).strip()

    svc_raw = incident.get("service") or payload.get("service")
    if isinstance(svc_raw, dict):
        service = str(svc_raw.get("summary") or svc_raw.get("name") or svc_raw.get("id") or "unknown-service")
    elif svc_raw is not None and str(svc_raw).strip():
        service = str(svc_raw).strip()
    else:
        service = "unknown-service"

    urgency = str(incident.get("urgency") or payload.get("urgency") or "high").strip()
    environment = str(
        incident.get("environment")
        or payload.get("environment")
        or payload.get("env")
        or "prod"
    ).strip()
    t_valid_from = (
        incident.get("created_at")
        or payload.get("timestamp")
        or payload.get("t_valid_from")
    )

    text = f"PagerDuty Incident {incident_id} [{environment}] ({urgency} urgency) on {service}: {title}"

    context_scope: dict[str, str] = {}
    if environment:
        context_scope["env"] = environment
    if payload.get("region"):
        context_scope["region"] = str(payload["region"]).strip()

    ingest_req = IngestRequest(
        text=text,
        source_id="src_pagerduty",
        source_name="PagerDuty Incident Feed",
        source_tier=SourceTier.AUTHORITATIVE_DOC,
        doc_ref=f"PagerDuty {incident_id}",
        t_valid_from=str(t_valid_from) if t_valid_from else None,
        context_scope=context_scope or None,
        scenario_tag="webhook_pagerduty",
    )
    resp = await asyncio.to_thread(pipeline.ingest_event, ingest_req)
    return {"status": "ingested", "webhook": "pagerduty", **resp.model_dump()}


# =============================================================================
# 9. Incident Audit Report Export (Markdown & JSON)
# =============================================================================


def _build_audit_report_data(pipeline: MemoryMeshPipeline) -> dict[str, Any]:
    all_claims = pipeline.db.list_claims()
    claims_by_id = {c.claim_id: c for c in all_claims}
    prov_grouped = pipeline.db.get_all_provenance_grouped()
    all_conflicts = pipeline._list_all_conflicts()

    def _source_meta(claim_id: str) -> tuple[str, str]:
        provs = prov_grouped.get(claim_id, [])
        if provs:
            p0 = provs[0]
            return (
                p0.source_name or p0.source_id,
                p0.source_tier.value if p0.source_tier else "USER_CHAT",
            )
        return ("Unknown", "USER_CHAT")

    def _serialize_claim(c: Any) -> dict[str, Any]:
        src_name, src_tier = _source_meta(c.claim_id)
        return {
            "claim_id": c.claim_id,
            "subject_name": c.subject_name or c.subject_id,
            "predicate": c.predicate,
            "object_text": c.object_text,
            "claim_text": c.claim_text,
            "status": c.status.value,
            "confidence": round(c.confidence, 4),
            "context_scope": c.context_scope,
            "t_valid_from": c.t_valid_from,
            "t_valid_to": c.t_valid_to,
            "source_name": src_name,
            "source_tier": src_tier,
            "cascade_warning": c.cascade_warning,
        }

    active_claims = [_serialize_claim(c) for c in all_claims if c.status == ClaimStatus.ACTIVE]
    cascade_impacted = [
        _serialize_claim(c) for c in all_claims if c.status == ClaimStatus.CASCADE_IMPACTED
    ]
    quarantined_rumors = [
        _serialize_claim(c) for c in all_claims if c.status == ClaimStatus.QUARANTINED
    ]

    unresolved_conflicts = []
    for conf in all_conflicts:
        if conf.is_resolved:
            continue
        ca = claims_by_id.get(conf.claim_a_id)
        cb = claims_by_id.get(conf.claim_b_id)
        src_a, _ = _source_meta(conf.claim_a_id)
        src_b, _ = _source_meta(conf.claim_b_id)
        unresolved_conflicts.append(
            {
                "conflict_id": conf.conflict_id,
                "claim_a_id": conf.claim_a_id,
                "claim_a_text": ca.claim_text if ca else conf.claim_a_id,
                "claim_a_source": src_a,
                "claim_a_confidence": round(ca.confidence, 4) if ca else None,
                "claim_b_id": conf.claim_b_id,
                "claim_b_text": cb.claim_text if cb else conf.claim_b_id,
                "claim_b_source": src_b,
                "claim_b_confidence": round(cb.confidence, 4) if cb else None,
                "nli_contra": round(float(conf.nli_contra), 4),
                "structural_clash": bool(conf.structural_clash),
                "resolution_action": conf.resolution_action,
                "resolution_reason": conf.resolution_reason,
            }
        )

    prov_info = pipeline.llm.get_active_provider()
    raw_telemetry = pipeline.telemetry.get_summary(
        llm_provider=prov_info["provider"],
        llm_model=prov_info["model"],
    )
    telemetry_summary = _serialize_telemetry_summary(raw_telemetry)

    return {
        "title": "MemoryMesh Incident Audit Report",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {
            "total_claims": len(all_claims),
            "active_claims_count": len(active_claims),
            "unresolved_conflicts_count": len(unresolved_conflicts),
            "cascade_impacted_count": len(cascade_impacted),
            "quarantined_rumors_count": len(quarantined_rumors),
        },
        "active_claims": active_claims,
        "unresolved_conflicts": unresolved_conflicts,
        "cascade_impacted_claims": cascade_impacted,
        "quarantined_rumors": quarantined_rumors,
        "telemetry": telemetry_summary,
    }


def _render_audit_report_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    tel = report["telemetry"]
    lines: list[str] = [
        f"# {report['title']}",
        "",
        f"**Generated At:** `{report['generated_at']}`",
        "",
        "## Executive Summary",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| Total Claims | {s['total_claims']} |",
        f"| Active Claims | {s['active_claims_count']} |",
        f"| Unresolved Conflicts | {s['unresolved_conflicts_count']} |",
        f"| Cascade-Impacted Claims | {s['cascade_impacted_count']} |",
        f"| Quarantined Rumors | {s['quarantined_rumors_count']} |",
        "",
        "## Active Claims",
        "",
    ]

    if report["active_claims"]:
        lines.extend(
            [
                "| Claim | Scope | Confidence | Source | Valid From |",
                "| --- | --- | ---: | --- | --- |",
            ]
        )
        for c in report["active_claims"]:
            scope_str = (
                ", ".join(f"{k}={v}" for k, v in c["context_scope"].items())
                if c["context_scope"]
                else "global"
            )
            claim_text = c["claim_text"].replace("|", "\\|")
            src = f"{c['source_name']} ({c['source_tier']})"
            lines.append(
                f"| {claim_text} | `{scope_str}` | {c['confidence']:.2f} | {src} | `{c['t_valid_from']}` |"
            )
    else:
        lines.append("_No active claims recorded._")

    lines.extend(["", "## Unresolved Conflicts", ""])
    if report["unresolved_conflicts"]:
        for conf in report["unresolved_conflicts"]:
            lines.extend(
                [
                    f"### Conflict `{conf['conflict_id']}` (NLI Contradiction: `{conf['nli_contra']:.2f}`, Structural Clash: `{conf['structural_clash']}`)",
                    f"- **Claim A** (`{conf['claim_a_id']}` — {conf['claim_a_source']}): {conf['claim_a_text']}",
                    f"- **Claim B** (`{conf['claim_b_id']}` — {conf['claim_b_source']}): {conf['claim_b_text']}",
                    "",
                ]
            )
    else:
        lines.append("_No unresolved conflicts._")

    lines.extend(["", "## Cascade-Impacted Claims", ""])
    if report["cascade_impacted_claims"]:
        for c in report["cascade_impacted_claims"]:
            warn = f" — {c['cascade_warning']}" if c.get("cascade_warning") else ""
            lines.append(
                f"- `{c['claim_id']}` ({c['confidence']:.2f}): {c['claim_text']}{warn}"
            )
    else:
        lines.append("_No cascade-impacted claims._")

    lines.extend(["", "## Quarantined Rumors", ""])
    if report["quarantined_rumors"]:
        for c in report["quarantined_rumors"]:
            lines.append(
                f"- `{c['claim_id']}` ({c['source_name']}, conf={c['confidence']:.2f}): {c['claim_text']}"
            )
    else:
        lines.append("_No quarantined rumors._")

    models = tel.get("models", {})
    lines.extend(
        [
            "",
            "## Telemetry Summary",
            "",
            "| Indicator | Value |",
            "| --- | --- |",
            f"| Total Telemetry Events | {tel.get('total_events', 0)} |",
            f"| Local DeBERTa-v3 NLI p50 / p95 | {tel.get('nli_p50_ms', 0.0)} ms / {tel.get('nli_p95_ms', 0.0)} ms |",
            f"| Hybrid Retrieval p50 / p95 | {tel.get('retrieval_p50_ms', 0.0)} ms / {tel.get('retrieval_p95_ms', 0.0)} ms |",
            f"| NLI Pairs Evaluated | {tel.get('nli_pairs_evaluated', 0)} |",
            f"| LLM Conflict Tokens Saved | {tel.get('llm_conflict_tokens_saved', 0)} ({tel.get('token_savings_pct', 0.0)}%) |",
            f"| Memory (RSS / MPS) | {tel.get('rss_mb', 0.0)} MB / {tel.get('mps_mb', 0.0)} MB |",
            f"| Compute Device | `{tel.get('device', 'cpu')}` |",
            f"| Models | LLM: `{models.get('llm', 'n/a')}` · NLI: `{models.get('nli', 'n/a')}` · Embeddings: `{models.get('embeddings', 'n/a')}` |",
            "",
        ]
    )
    return "\n".join(lines)


@app.get("/api/export/audit-report")
async def export_audit_report(
    request: Request,
    format: str = Query(default="markdown"),
) -> Any:
    fmt = format.strip().lower()
    if fmt not in ("markdown", "json"):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported export format '{format}'. Expected 'markdown' or 'json'.",
        )
    pipeline = get_pipeline(request)
    report_data = await asyncio.to_thread(_build_audit_report_data, pipeline)
    if fmt == "json":
        return report_data
    md_text = _render_audit_report_markdown(report_data)
    return PlainTextResponse(
        content=md_text,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="memorymesh_audit_report.md"'
        },
    )

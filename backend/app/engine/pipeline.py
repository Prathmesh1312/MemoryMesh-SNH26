"""MemoryMeshPipeline: end-to-end bi-temporal belief revision, cascade, QA, Arena, and Graph orchestrator."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import uuid
from typing import Any, AsyncIterator, Optional

from app.config import RevisionConfig, revision_config, settings
from app.db import Database, db as default_db, utc_now_iso
from app.demo_data import DemoEvent, get_events_for_preset, get_events_up_to
from app.engine.cascade import DependencyCascadeEngine
from app.engine.naive_rag import NaiveRAGBaseline
from app.engine.retrieval import HybridRetriever
from app.engine.revision import (
    BeliefRevisionEngine,
    classify_context_relation,
    compute_opinion,
    initial_opinion,
    parse_iso_utc,
)
from app.ml.canonicalizer import EntityCanonicalizer
from app.ml.embeddings import EmbeddingModel
from app.ml.llm_client import LLMClient
from app.ml.nli import NLIScorer
from app.models import (
    ClaimAuditResponse,
    ClaimRecord,
    ClaimStatus,
    CompareQueryResponse,
    ConflictRecord,
    ConflictResolutionChoice,
    ContextRelation,
    EntityType,
    ExtractedClaim,
    GraphEdge,
    GraphNode,
    IngestRequest,
    IngestResponse,
    NaiveRAGChunk,
    NaiveRAGResponse,
    NLIScoreDetail,
    QueryResponse,
    ResolveConflictResponse,
    RetrievedClaimItem,
    RevisionAction,
    RevisionAuditRecord,
    RevisionDecisionResult,
    SourceRecord,
    SourceTier,
    SubjectiveOpinion,
)
from app.telemetry import TelemetryRecorder

logger = logging.getLogger(__name__)

MEMORYMESH_QA_SYSTEM_PROMPT = """You are MemoryMesh, a conflict-aware, bi-temporal SRE knowledge assistant.
Answer the user's question strictly using the structured evidence sections provided below:
1. Cite exact sources and timestamps from [VERIFIED ACTIVE FACTS].
2. If [UNRESOLVED CONFLICTS] contains entries relevant to the question, you MUST explicitly report BOTH conflicting positions and their sources rather than silently picking one.
3. If [CASCADE-IMPACTED DEPENDENCIES] contains entries relevant to the question, explicitly warn the user about the downstream impact and constraint violation.
4. Never cite facts that were filtered out as superseded or quarantined unless explicitly explaining why a rumor/stale fact was rejected.
Be concise, accurate, and directly answer the question."""


class MemoryMeshPipeline:
    """Top-level orchestrator coordinating ML models, belief revision, cascade, retrieval, and QA."""

    def __init__(
        self,
        db: Optional[Database] = None,
        embedder: Optional[EmbeddingModel] = None,
        nli: Optional[NLIScorer] = None,
        canonicalizer: Optional[EntityCanonicalizer] = None,
        llm_client: Optional[LLMClient] = None,
        retriever: Optional[HybridRetriever] = None,
        revision_engine: Optional[BeliefRevisionEngine] = None,
        cascade_engine: Optional[DependencyCascadeEngine] = None,
        naive_rag: Optional[NaiveRAGBaseline] = None,
        telemetry: Optional[TelemetryRecorder] = None,
        cfg: RevisionConfig = revision_config,
    ) -> None:
        self.db = db or default_db
        self.cfg = cfg
        self._lock = threading.RLock()
        self.db.init_schema(seed_sources=True)

        self.embedder = embedder or EmbeddingModel()
        self.nli = nli or NLIScorer()
        self.llm = llm_client or LLMClient()
        self.canonicalizer = canonicalizer or EntityCanonicalizer(self.db, self.embedder)
        self.retriever = retriever or HybridRetriever(self.db, self.embedder)
        self.revision = revision_engine or BeliefRevisionEngine(self.db, self.cfg)
        self.cascade = cascade_engine or DependencyCascadeEngine(self.db, self.cfg)
        self.naive_rag = naive_rag or NaiveRAGBaseline(self.embedder, self.llm)
        self.telemetry = telemetry or TelemetryRecorder(self.db)

        self.retriever.rebuild_index()
        self.cascade.rebuild_graph()
        self._hydrate_naive_rag_from_db()

    def _hydrate_naive_rag_from_db(self) -> int:
        """Hydrate in-memory NaiveRAGBaseline from persisted SQLite provenance on restart."""
        if self.naive_rag._chunks:
            return 0
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT p.raw_excerpt, s.name AS source_name, s.source_tier AS source_tier,
                                p.source_id, p.ingested_at, p.doc_ref, c.t_valid_from
                FROM provenance p
                JOIN sources s ON p.source_id = s.source_id
                JOIN claims c ON p.claim_id = c.claim_id
                ORDER BY p.ingested_at ASC
                """
            ).fetchall()
        count = 0
        seen: set[tuple[str, str, str]] = set()
        for r in rows:
            ts_val = r["t_valid_from"] or r["ingested_at"]
            key = (r["raw_excerpt"], r["source_name"], ts_val)
            if key in seen:
                continue
            seen.add(key)
            self.naive_rag.ingest_chunk(
                text=r["raw_excerpt"],
                metadata={
                    "source_id": r["source_id"],
                    "source_name": r["source_name"],
                    "source_tier": r["source_tier"],
                    "timestamp": ts_val,
                    "doc_ref": r["doc_ref"],
                },
            )
            count += 1
        return count

    # =========================================================================
    # Source Resolution & Helpers
    # =========================================================================

    def _resolve_source(self, event: IngestRequest) -> SourceRecord:
        if event.source_id:
            existing = self.db.get_source(event.source_id)
            if existing:
                return existing
            return self.db.upsert_source(
                source_id=event.source_id,
                name=event.source_name or event.source_id,
                source_tier=event.source_tier,
            )

        # Ad-hoc source derived from source_name + source_tier
        tier = event.source_tier
        display = event.source_name or f"{tier.value.replace('_', ' ').title()}"
        slug = "".join(ch if ch.isalnum() else "_" for ch in display.lower()).strip("_")[:32]
        source_id = f"src_{slug or tier.value.lower()}"
        existing = self.db.get_source(source_id)
        if existing:
            return existing
        return self.db.upsert_source(
            source_id=source_id,
            name=display,
            source_tier=tier,
        )

    def _find_upstream_claim_for_dep(
        self,
        upstream_subject_id: str,
        upstream_predicate: Optional[str],
        context_scope: dict[str, str],
        exclude_claim_id: str,
    ) -> Optional[ClaimRecord]:
        """Locate the best active/live upstream claim matching (upstream_subject_id, upstream_predicate)."""
        candidates = self.db.list_claims(
            statuses=[ClaimStatus.ACTIVE, ClaimStatus.CONFLICTED, ClaimStatus.CASCADE_IMPACTED],
            subject_id=upstream_subject_id,
            predicate=upstream_predicate,
        )
        if not candidates and upstream_predicate:
            candidates = self.db.list_claims(
                statuses=[ClaimStatus.ACTIVE, ClaimStatus.CONFLICTED, ClaimStatus.CASCADE_IMPACTED],
                subject_id=upstream_subject_id,
            )
        non_disjoint = [
            c
            for c in candidates
            if c.claim_id != exclude_claim_id
            and classify_context_relation(context_scope, c.context_scope) != ContextRelation.DISJOINT
        ]
        if not non_disjoint:
            return None
        # Prefer ACTIVE and most recent t_valid_from
        non_disjoint.sort(
            key=lambda c: (c.status == ClaimStatus.ACTIVE, c.t_valid_from),
            reverse=True,
        )
        return non_disjoint[0]

    def _wire_claim_dependencies(
        self,
        claim: ClaimRecord,
        extracted: ExtractedClaim,
    ) -> list[dict[str, Any]]:
        wired: list[dict[str, Any]] = []
        if not extracted.dependencies or claim.status == ClaimStatus.QUARANTINED:
            return wired

        for dep in extracted.dependencies:
            up_eid, _, _ = self.canonicalizer.resolve_entity(dep.upstream_subject, EntityType.SERVICE.value)
            up_claim = self._find_upstream_claim_for_dep(
                upstream_subject_id=up_eid,
                upstream_predicate=dep.upstream_predicate,
                context_scope=claim.context_scope,
                exclude_claim_id=claim.claim_id,
            )
            if up_claim:
                rec = self.cascade.add_dependency(
                    upstream_claim_id=up_claim.claim_id,
                    downstream_claim_id=claim.claim_id,
                    dep_type=dep.dep_type,
                    condition_expr=dep.condition_expr,
                    strength=dep.strength,
                )
                wired.append(rec.model_dump())
        return wired

    # =========================================================================
    # Ingestion (Synchronous + Async SSE Stream)
    # =========================================================================

    def _ingest_single_extracted_claim(
        self,
        extracted: ExtractedClaim,
        source: SourceRecord,
        event: IngestRequest,
        scenario: str,
    ) -> dict[str, Any]:
        """Run canonicalization -> retrieval -> NLI -> revision -> cascade for one ExtractedClaim."""
        with self._lock:
            return self._ingest_single_extracted_claim_unlocked(
                extracted=extracted,
                source=source,
                event=event,
                scenario=scenario,
            )

    def _ingest_single_extracted_claim_unlocked(
        self,
        extracted: ExtractedClaim,
        source: SourceRecord,
        event: IngestRequest,
        scenario: str,
    ) -> dict[str, Any]:
        """Internal unlocked implementation of single-claim ingestion (caller holds self._lock)."""
        # 1. Canonicalize subject (and optional object entity)
        t_can = time.perf_counter()
        subj_id, subj_name, subj_is_new = self.canonicalizer.resolve_entity(
            extracted.subject,
            extracted.subject_type.value,
        )
        obj_eid: Optional[str] = None
        obj_ename: Optional[str] = None
        if extracted.object_entity:
            obj_type = (
                extracted.object_entity_type.value
                if extracted.object_entity_type
                else EntityType.OTHER.value
            )
            obj_eid, obj_ename, _ = self.canonicalizer.resolve_entity(extracted.object_entity, obj_type)
        can_ms = (time.perf_counter() - t_can) * 1000.0
        self.telemetry.record(stage="canonicalize", latency_ms=can_ms, scenario=scenario)

        # Merge context scope
        merged_scope = dict(event.context_scope or {})
        merged_scope.update(extracted.context_scope or {})

        fallback_valid_from = event.t_valid_from or utc_now_iso()
        t_valid_from = fallback_valid_from
        if extracted.t_valid_from:
            try:
                parse_iso_utc(extracted.t_valid_from)
                t_valid_from = extracted.t_valid_from
            except (ValueError, TypeError):
                t_valid_from = fallback_valid_from
        t_created = event.t_created or utc_now_iso()

        # Compute initial Subjective Logic opinion
        opinion = initial_opinion(
            tau=source.reliability,
            extraction_conf=extracted.extraction_conf,
            cfg=self.cfg,
        )

        new_claim = ClaimRecord(
            claim_id=f"clm_{uuid.uuid4().hex[:10]}",
            subject_id=subj_id,
            subject_name=subj_name,
            predicate=extracted.predicate.strip().lower(),
            predicate_cardinality=extracted.predicate_cardinality,
            object_text=extracted.object_text.strip(),
            object_entity_id=obj_eid,
            object_entity_name=obj_ename,
            claim_text=extracted.claim_text.strip(),
            context_scope=merged_scope,
            t_valid_from=t_valid_from,
            t_valid_to=None,
            t_created=t_created,
            t_expired=None,
            pos_evidence=opinion.pos_evidence,
            neg_evidence=opinion.neg_evidence,
            base_rate=opinion.base_rate,
            belief=opinion.belief,
            disbelief=opinion.disbelief,
            uncertainty=opinion.uncertainty,
            confidence=opinion.confidence,
            status=ClaimStatus.ACTIVE,
        )

        # 2. Embed & retrieve revision candidates
        t_ret = time.perf_counter()
        claim_vec = self.embedder.encode_one(new_claim.claim_text)
        cand_dicts = self.retriever.find_revision_candidates(
            subject_id=new_claim.subject_id,
            predicate=new_claim.predicate,
            claim_text=new_claim.claim_text,
            claim_vec=claim_vec,
            top_k=self.cfg.retrieval_top_k,
        )
        candidates: list[ClaimRecord] = [d["claim"] for d in cand_dicts]
        ret_ms = (time.perf_counter() - t_ret) * 1000.0
        self.telemetry.record(stage="retrieve", latency_ms=ret_ms, scenario=scenario)

        # 3. Bidirectional Local DeBERTa-v3 NLI (0 LLM tokens!)
        nli_scores: list[Any] = []
        nli_pairs = len(candidates)
        nli_ms = 0.0
        if candidates:
            t_nli = time.perf_counter()
            pairs = [(c.claim_text, new_claim.claim_text) for c in candidates]
            nli_scores = self.nli.score_batch_bidirectional(pairs)
            nli_ms = (time.perf_counter() - t_nli) * 1000.0
            self.telemetry.record(
                stage="nli",
                latency_ms=nli_ms,
                nli_pairs=nli_pairs,
                model=settings.nli_model_name,
                scenario=scenario,
            )

        # Snapshot prior statuses of candidates before revision (to detect CASCADE_IMPACTED fixes)
        prior_statuses = {c.claim_id: c.status for c in candidates}

        # 4. Hansson R0–R8 + Subjective Logic Belief Revision
        t_rev = time.perf_counter()
        persisted_claim, decision, nli_details, superseded_ids = self.revision.revise_claim(
            new_claim=new_claim,
            new_embedding=claim_vec,
            new_source=source,
            raw_excerpt=event.text,
            doc_ref=event.doc_ref,
            extraction_conf=extracted.extraction_conf,
            candidates=candidates,
            nli_scores=nli_scores,
        )
        rev_ms = (time.perf_counter() - t_rev) * 1000.0
        self.telemetry.record(stage="revise", latency_ms=rev_ms, scenario=scenario)

        # Update vector/BM25/graph index for newly inserted non-quarantined claims
        if (
            decision.action != RevisionAction.REINFORCE
            and persisted_claim.status != ClaimStatus.QUARANTINED
        ):
            self.retriever.add_claim_vector(
                claim_id=persisted_claim.claim_id,
                vec=claim_vec,
                text=persisted_claim.claim_text,
            )

        # 5. Wire any extracted dependencies onto the new claim
        wired_deps = self._wire_claim_dependencies(persisted_claim, extracted)

        # 6. ATMS Dependency Cascade & Auto-Reconciliation
        t_cas = time.perf_counter()
        cascade_impacted: list[dict[str, Any]] = []
        cleared_cascade_ids: list[str] = []

        if decision.action in (RevisionAction.REPLACE, RevisionAction.MODIFY):
            for old_id in superseded_ids:
                was_cascade_impacted = prior_statuses.get(old_id) == ClaimStatus.CASCADE_IMPACTED
                if was_cascade_impacted:
                    # Downstream fix arrived (e.g. E15 py-modern-sdk replacing E03): clear cascades!
                    cleared = self.cascade.clear_resolved_cascades(
                        upgraded_claim_id=persisted_claim.claim_id,
                        replaced_claim_id=old_id,
                    )
                    cleared_cascade_ids.extend(cleared)
                else:
                    # Upstream fact changed (e.g. E09 3.10->3.11 or E13 3.11->3.12):
                    # First propagate invalidation on violated constraints, then re-anchor surviving edges.
                    impacted = self.cascade.propagate_invalidation(
                        changed_claim_id=old_id,
                        reason=f"{persisted_claim.subject_name or persisted_claim.subject_id} {persisted_claim.predicate} changed to {persisted_claim.object_text}",
                        new_object_text=persisted_claim.object_text,
                        max_depth=self.cfg.cascade_max_depth,
                        incoming_claim_id=persisted_claim.claim_id,
                    )
                    cascade_impacted.extend(impacted)
                    self.cascade.reanchor_dependencies(
                        old_claim_id=old_id,
                        new_claim_id=persisted_claim.claim_id,
                        new_object_text=persisted_claim.object_text,
                        only_satisfied=False,
                    )
        elif decision.action == RevisionAction.FLAG_CONFLICT and decision.target_claim_id:
            impacted = self.cascade.propagate_invalidation(
                changed_claim_id=decision.target_claim_id,
                reason=f"Conflict flagged on {persisted_claim.subject_name or persisted_claim.subject_id} {persisted_claim.predicate}",
                new_object_text=None,
                max_depth=self.cfg.cascade_max_depth,
                incoming_claim_id=persisted_claim.claim_id,
            )
            cascade_impacted.extend(impacted)

        cas_ms = (time.perf_counter() - t_cas) * 1000.0
        if cascade_impacted or cleared_cascade_ids:
            self.telemetry.record(stage="cascade", latency_ms=cas_ms, scenario=scenario)

        impacted_ids = [item["claim_id"] for item in cascade_impacted]
        decision.cascade_impacted_ids = impacted_ids

        return {
            "claim": persisted_claim,
            "decision": decision,
            "nli_details": nli_details,
            "nli_pairs": nli_pairs,
            "nli_ms": round(nli_ms, 2),
            "canonicalized": {
                "subject_id": subj_id,
                "subject_name": subj_name,
                "is_new": subj_is_new,
                "object_entity_id": obj_eid,
                "object_entity_name": obj_ename,
            },
            "wired_dependencies": wired_deps,
            "cascade_impacted": cascade_impacted,
            "cascade_impacted_ids": impacted_ids,
            "cleared_cascade_ids": cleared_cascade_ids,
        }

    def ingest_event(
        self,
        event: IngestRequest,
        pre_extracted_claims: Optional[list[ExtractedClaim]] = None,
        llm_provider: Optional[str] = None,
    ) -> IngestResponse:
        """Synchronously ingest an event through Extract -> Canonicalize -> NLI -> Revise -> Cascade."""
        t0 = time.perf_counter()
        scenario = event.scenario_tag or "live_ingest"

        with self._lock:
            source = self._resolve_source(event)
            # Also ingest raw text into NaiveRAGBaseline for apples-to-apples Arena comparison
            self.naive_rag.ingest_chunk(
                text=event.text,
                metadata={
                    "source_id": source.source_id,
                    "source_name": source.name,
                    "source_tier": source.source_tier.value,
                    "timestamp": event.t_valid_from or event.t_created or utc_now_iso(),
                    "doc_ref": event.doc_ref,
                    "context_scope": event.context_scope or {},
                },
            )

        # Stage 1: Claim Extraction (deterministic pre-extracted OR live LLM)
        claims_to_process = pre_extracted_claims or event.structured_claims
        if not claims_to_process:
            t_ext = time.perf_counter()
            claims_to_process, ext_usage = self.llm.extract_claims(
                text=event.text,
                default_valid_from=event.t_valid_from or utc_now_iso(),
                default_context=event.context_scope,
                provider=llm_provider,
            )
            ext_ms = (time.perf_counter() - t_ext) * 1000.0
            self.telemetry.record(
                stage="extract",
                latency_ms=ext_ms,
                prompt_tokens=int(ext_usage.get("prompt_tokens", 0)),
                completion_tokens=int(ext_usage.get("completion_tokens", 0)),
                provider=str(ext_usage.get("provider", "")),
                model=str(ext_usage.get("model", "")),
                scenario=scenario,
            )

        ingested_claims: list[ClaimRecord] = []
        decisions: list[RevisionDecisionResult] = []
        all_nli_details: list[NLIScoreDetail] = []
        all_cascade_ids: list[str] = []
        total_nli_pairs = 0

        with self._lock:
            for extracted in claims_to_process:
                res = self._ingest_single_extracted_claim_unlocked(
                    extracted=extracted,
                    source=source,
                    event=event,
                    scenario=scenario,
                )
                ingested_claims.append(res["claim"])
                decisions.append(res["decision"])
                all_nli_details.extend(res["nli_details"])
                all_cascade_ids.extend(res["cascade_impacted_ids"])
                total_nli_pairs += res["nli_pairs"]

        total_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        tokens_saved = total_nli_pairs * self.cfg.llm_tokens_per_nli_pair_saved

        return IngestResponse(
            ingested_claims=ingested_claims,
            decisions=decisions,
            nli_scores=all_nli_details,
            cascade_impacted_ids=list(dict.fromkeys(all_cascade_ids)),
            latency_ms=total_ms,
            nli_pairs_evaluated=total_nli_pairs,
            llm_conflict_tokens_saved=tokens_saved,
        )

    async def ingest_event_stream(
        self,
        event: IngestRequest,
        pre_extracted_claims: Optional[list[ExtractedClaim]] = None,
        llm_provider: Optional[str] = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Async SSE generator yielding structured stage events: extracted, canonicalized, nli_scored, revised, cascaded, complete."""
        t0 = time.perf_counter()
        scenario = event.scenario_tag or "live_ingest"

        def _prepare_source_and_rag() -> SourceRecord:
            with self._lock:
                src = self._resolve_source(event)
                self.naive_rag.ingest_chunk(
                    text=event.text,
                    metadata={
                        "source_id": src.source_id,
                        "source_name": src.name,
                        "source_tier": src.source_tier.value,
                        "timestamp": event.t_valid_from or event.t_created or utc_now_iso(),
                        "doc_ref": event.doc_ref,
                        "context_scope": event.context_scope or {},
                    },
                )
                return src

        source = await asyncio.to_thread(_prepare_source_and_rag)

        # Stage 1: Extracted
        claims_to_process = pre_extracted_claims or event.structured_claims
        if not claims_to_process:
            t_ext = time.perf_counter()
            claims_to_process, ext_usage = await asyncio.to_thread(
                self.llm.extract_claims,
                event.text,
                event.t_valid_from or utc_now_iso(),
                event.context_scope,
                llm_provider,
            )
            ext_ms = (time.perf_counter() - t_ext) * 1000.0
            self.telemetry.record(
                stage="extract",
                latency_ms=ext_ms,
                prompt_tokens=int(ext_usage.get("prompt_tokens", 0)),
                completion_tokens=int(ext_usage.get("completion_tokens", 0)),
                provider=str(ext_usage.get("provider", "")),
                model=str(ext_usage.get("model", "")),
                scenario=scenario,
            )

        yield {
            "stage": "extracted",
            "data": {
                "source": source.model_dump(),
                "claims": [c.model_dump() for c in claims_to_process],
                "count": len(claims_to_process),
            },
        }

        ingested_claims: list[ClaimRecord] = []
        decisions: list[RevisionDecisionResult] = []
        all_nli_details: list[NLIScoreDetail] = []
        all_cascade_ids: list[str] = []
        all_cleared_ids: list[str] = []
        total_nli_pairs = 0

        for extracted in claims_to_process:
            res = await asyncio.to_thread(
                self._ingest_single_extracted_claim,
                extracted,
                source,
                event,
                scenario,
            )
            yield {
                "stage": "canonicalized",
                "data": res["canonicalized"],
            }
            yield {
                "stage": "nli_scored",
                "data": {
                    "nli_pairs_evaluated": res["nli_pairs"],
                    "llm_conflict_tokens_saved": res["nli_pairs"] * self.cfg.llm_tokens_per_nli_pair_saved,
                    "latency_ms": res["nli_ms"],
                    "scores": [d.model_dump() for d in res["nli_details"]],
                },
            }
            yield {
                "stage": "revised",
                "data": {
                    "claim": res["claim"].model_dump(),
                    "decision": res["decision"].model_dump(),
                },
            }
            yield {
                "stage": "cascaded",
                "data": {
                    "cascade_impacted": res["cascade_impacted"],
                    "cascade_impacted_ids": res["cascade_impacted_ids"],
                    "cleared_cascade_ids": res["cleared_cascade_ids"],
                    "wired_dependencies": res["wired_dependencies"],
                },
            }

            ingested_claims.append(res["claim"])
            decisions.append(res["decision"])
            all_nli_details.extend(res["nli_details"])
            all_cascade_ids.extend(res["cascade_impacted_ids"])
            all_cleared_ids.extend(res["cleared_cascade_ids"])
            total_nli_pairs += res["nli_pairs"]

        total_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        response = IngestResponse(
            ingested_claims=ingested_claims,
            decisions=decisions,
            nli_scores=all_nli_details,
            cascade_impacted_ids=list(dict.fromkeys(all_cascade_ids)),
            latency_ms=total_ms,
            nli_pairs_evaluated=total_nli_pairs,
            llm_conflict_tokens_saved=total_nli_pairs * self.cfg.llm_tokens_per_nli_pair_saved,
        )
        complete_data = response.model_dump()
        complete_data["cleared_cascade_ids"] = list(dict.fromkeys(all_cleared_ids))
        yield {
            "stage": "complete",
            "data": complete_data,
        }

    # =========================================================================
    # Bi-Temporal Status Projection Helper (for Time-Travel QA & Graph Scrubber)
    # =========================================================================

    def _project_status_at_time(
        self,
        claim: ClaimRecord,
        as_of_event: Optional[str],
        as_of_ingest: Optional[str],
        all_conflicts: list[ConflictRecord],
        all_audits: list[RevisionAuditRecord],
    ) -> tuple[ClaimStatus, Optional[str]]:
        """Project a claim's effective (status, cascade_warning) at (as_of_event, as_of_ingest)."""
        if not as_of_event and not as_of_ingest:
            return claim.status, claim.cascade_warning

        if claim.status == ClaimStatus.QUARANTINED:
            return ClaimStatus.QUARANTINED, None

        t_e = parse_iso_utc(as_of_event) if as_of_event else None
        t_i = parse_iso_utc(as_of_ingest) if as_of_ingest else None
        t_from = parse_iso_utc(claim.t_valid_from)
        t_to = parse_iso_utc(claim.t_valid_to) if claim.t_valid_to else None
        t_created = parse_iso_utc(claim.t_created)
        t_exp = parse_iso_utc(claim.t_expired) if claim.t_expired else None

        # Bi-temporal supersession check:
        # - If both t_e and t_i are given: superseded iff t_to <= t_e AND (t_exp is None or t_exp <= t_i)
        # - If only t_e is given: superseded iff t_to <= t_e
        # - If only t_i is given: superseded iff t_exp <= t_i
        if t_e is not None and t_i is not None:
            if t_to is not None and t_to <= t_e and (t_exp is None or t_exp <= t_i):
                return ClaimStatus.SUPERSEDED, None
        elif t_e is not None:
            if t_to is not None and t_to <= t_e:
                return ClaimStatus.SUPERSEDED, None
        elif t_i is not None:
            if t_exp is not None and t_exp <= t_i:
                return ClaimStatus.SUPERSEDED, None

        # Check if claim was in an active conflict at (t_e, t_i):
        for conf in all_conflicts:
            if conf.resolution_action != RevisionAction.FLAG_CONFLICT.value:
                continue
            if claim.claim_id not in (conf.claim_a_id, conf.claim_b_id):
                continue
            partner_id = conf.claim_b_id if conf.claim_a_id == claim.claim_id else conf.claim_a_id
            partner = self.db.get_claim(partner_id)
            if not partner:
                continue
            partner_from = parse_iso_utc(partner.t_valid_from)
            partner_to = parse_iso_utc(partner.t_valid_to) if partner.t_valid_to else None
            partner_created = parse_iso_utc(partner.t_created)
            partner_exp = parse_iso_utc(partner.t_expired) if partner.t_expired else None

            if t_i is not None:
                if partner_created > t_i:
                    continue
                if partner_exp is not None and partner_exp <= t_i:
                    continue
            if t_e is not None:
                partner_valid_at_e = partner_from <= t_e and (
                    partner_to is None
                    or partner_to > t_e
                    or (t_i is not None and partner_exp is not None and partner_exp > t_i)
                )
                if not partner_valid_at_e:
                    continue
            return ClaimStatus.CONFLICTED, None

        # Check if a cascade impacted this claim on or before (t_e, t_i) (and was not yet cleared)
        for aud in all_audits:
            if claim.claim_id in aud.cascade_ids:
                trigger_claim = self.db.get_claim(aud.incoming_claim_id)
                if trigger_claim:
                    trig_from = parse_iso_utc(trigger_claim.t_valid_from)
                    trig_created = parse_iso_utc(trigger_claim.t_created)
                    if t_i is not None and trig_created > t_i:
                        continue
                    if t_e is not None and trig_from > t_e:
                        continue
                    if claim.status == ClaimStatus.CASCADE_IMPACTED:
                        return ClaimStatus.CASCADE_IMPACTED, claim.cascade_warning
                    if not self._was_cascade_cleared_by(claim.claim_id, t_e, t_i):
                        return (
                            ClaimStatus.CASCADE_IMPACTED,
                            claim.cascade_warning
                            or f"Cascade impacted by {trigger_claim.claim_text}",
                        )

        event_live = (t_e is None) or (
            t_from <= t_e
            and (
                t_to is None
                or t_to > t_e
                or (t_i is not None and t_exp is not None and t_exp > t_i)
            )
        )
        ingest_live = (t_i is None) or (t_created <= t_i and (t_exp is None or t_exp > t_i))
        if event_live and ingest_live:
            return ClaimStatus.ACTIVE, None

        return claim.status, claim.cascade_warning

    def _was_cascade_cleared_by(self, claim_id: str, t_e: Any, t_i: Any = None) -> bool:
        """Check if a cascade-impacted claim had its upstream broken claim replaced by an active fix <= (t_e, t_i)."""
        if claim_id not in self.cascade.graph:
            return False
        for u_id in self.cascade.graph.predecessors(claim_id):
            u_claim = self.db.get_claim(u_id)
            if not u_claim or not u_claim.superseded_by:
                continue
            fixer = self.db.get_claim(u_claim.superseded_by)
            if fixer:
                fixer_from = parse_iso_utc(fixer.t_valid_from)
                fixer_created = parse_iso_utc(fixer.t_created)
                event_ok = t_e is None or fixer_from <= t_e
                ingest_ok = t_i is None or fixer_created <= t_i
                if event_ok and ingest_ok:
                    if fixer.predicate == u_claim.predicate and fixer.predicate != "uses_runtime":
                        return True
        return False

    def _list_all_conflicts(self) -> list[ConflictRecord]:
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT * FROM conflicts").fetchall()
            return [self.db._row_to_conflict(r) for r in rows]

    def _list_all_audits(self) -> list[RevisionAuditRecord]:
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT * FROM revision_audit ORDER BY timestamp ASC").fetchall()
            return [
                RevisionAuditRecord(
                    audit_id=r["audit_id"],
                    timestamp=r["timestamp"],
                    incoming_claim_id=r["incoming_claim_id"],
                    target_claim_id=r["target_claim_id"],
                    action=RevisionAction(r["action"]),
                    scores=json.loads(r["scores_json"] or "{}"),
                    cascade_ids=json.loads(r["cascade_ids_json"] or "[]"),
                )
                for r in rows
            ]

    # =========================================================================
    # MemoryMesh Query & Side-by-Side Arena Comparison
    # =========================================================================

    def query_memory(
        self,
        query: str,
        as_of_event: Optional[str] = None,
        as_of_ingest: Optional[str] = None,
        context_scope: Optional[dict[str, str]] = None,
        top_k: int = 8,
        scenario_tag: Optional[str] = None,
        llm_provider: Optional[str] = None,
    ) -> QueryResponse:
        """Run bi-temporal, conflict-aware, cascade-aware QA over MemoryMesh."""
        t0 = time.perf_counter()
        scenario = scenario_tag or "qa"

        with self._lock:
            hits = self.retriever.retrieve_for_query(
                query=query,
                as_of_event=as_of_event,
                as_of_ingest=as_of_ingest,
                context_scope=context_scope,
                top_k=top_k,
            )

            all_conflicts = self._list_all_conflicts() if (as_of_event or as_of_ingest) else []
            all_audits = self._list_all_audits() if (as_of_event or as_of_ingest) else []

            active_facts: list[RetrievedClaimItem] = []
            conflicts: list[RetrievedClaimItem] = []
            cascade_warnings: list[RetrievedClaimItem] = []

            for h in hits:
                claim: ClaimRecord = h["claim"]
                proj_status, proj_warn = self._project_status_at_time(
                    claim=claim,
                    as_of_event=as_of_event,
                    as_of_ingest=as_of_ingest,
                    all_conflicts=all_conflicts,
                    all_audits=all_audits,
                )
                projected_claim = claim.model_copy(
                    update={"status": proj_status, "cascade_warning": proj_warn}
                )
                provs = h.get("provenance") or self.db.get_provenance_for_claim(claim.claim_id)
                item = RetrievedClaimItem(
                    claim=projected_claim,
                    score=float(h.get("score", 0.0)),
                    provenance=provs,
                )
                if proj_status == ClaimStatus.CONFLICTED:
                    conflicts.append(item)
                elif proj_status == ClaimStatus.CASCADE_IMPACTED:
                    cascade_warnings.append(item)
                else:
                    active_facts.append(item)

            # Compute bi-temporally accurate filtered-out summary counts
            all_claims = self.db.list_claims()
            if as_of_event or as_of_ingest:
                t_e_f = parse_iso_utc(as_of_event) if as_of_event else None
                t_i_f = parse_iso_utc(as_of_ingest) if as_of_ingest else None
                sup_cnt = 0
                quar_cnt = 0
                mod_cnt = 0
                for c in all_claims:
                    if t_i_f is not None and parse_iso_utc(c.t_created) > t_i_f:
                        continue
                    if t_e_f is not None and parse_iso_utc(c.t_valid_from) > t_e_f:
                        continue
                    p_st, _ = self._project_status_at_time(
                        claim=c,
                        as_of_event=as_of_event,
                        as_of_ingest=as_of_ingest,
                        all_conflicts=all_conflicts,
                        all_audits=all_audits,
                    )
                    if p_st == ClaimStatus.SUPERSEDED:
                        sup_cnt += 1
                    elif p_st == ClaimStatus.QUARANTINED:
                        quar_cnt += 1
                    elif p_st == ClaimStatus.MODIFIED:
                        mod_cnt += 1
                filtered_counts = {
                    "superseded": sup_cnt,
                    "quarantined": quar_cnt,
                    "modified": mod_cnt,
                }
            else:
                filtered_counts = {
                    "superseded": sum(1 for c in all_claims if c.status == ClaimStatus.SUPERSEDED),
                    "quarantined": sum(1 for c in all_claims if c.status == ClaimStatus.QUARANTINED),
                    "modified": sum(1 for c in all_claims if c.status == ClaimStatus.MODIFIED),
                }

        # Package 4-section anti-hallucination prompt context
        context_block = self._build_qa_context_block(
            active_facts=active_facts,
            conflicts=conflicts,
            cascade_warnings=cascade_warnings,
            filtered_counts=filtered_counts,
            as_of_event=as_of_event,
            as_of_ingest=as_of_ingest,
        )

        try:
            answer, usage = self.llm.answer_query(
                query=query,
                context_block=context_block,
                system_prompt=MEMORYMESH_QA_SYSTEM_PROMPT,
                provider=llm_provider,
            )
        except Exception as exc:
            logger.warning("LLM answer_query failed (%s); falling back to structured summary.", exc)
            answer = self._deterministic_fallback_answer(active_facts, conflicts, cascade_warnings)
            usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": "fallback"}

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        self.telemetry.record(
            stage="qa",
            latency_ms=latency_ms,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            provider=str(usage.get("provider", "")),
            model=str(usage.get("model", "")),
            scenario=scenario,
        )

        return QueryResponse(
            answer=answer,
            active_facts=active_facts,
            conflicts=conflicts,
            cascade_warnings=cascade_warnings,
            filtered_counts=filtered_counts,
            latency_ms=latency_ms,
            model_id=usage.get("model"),
            tokens_used=int(usage.get("total_tokens", 0)),
        )

    def compare_query(
        self,
        query: str,
        as_of_event: Optional[str] = None,
        as_of_ingest: Optional[str] = None,
        context_scope: Optional[dict[str, str]] = None,
        top_k: int = 8,
        llm_provider: Optional[str] = None,
    ) -> CompareQueryResponse:
        """Run MemoryMesh and NaiveRAGBaseline side-by-side for the Arena tab."""
        mm_resp = self.query_memory(
            query=query,
            as_of_event=as_of_event,
            as_of_ingest=as_of_ingest,
            context_scope=context_scope,
            top_k=top_k,
            scenario_tag="arena_memorymesh",
            llm_provider=llm_provider,
        )

        try:
            rag_raw = self.naive_rag.query(question=query, top_k=5, llm_provider=llm_provider)
        except Exception as exc:
            logger.warning("NaiveRAG query failed (%s); returning fallback.", exc)
            rag_raw = {
                "answer": f"Naive RAG unavailable ({exc}).",
                "retrieved_chunks": [],
                "latency_ms": 0.0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "model": "fallback",
                "provider": "",
            }

        self.telemetry.record(
            stage="naive_rag_qa",
            latency_ms=float(rag_raw.get("latency_ms", 0.0)),
            prompt_tokens=int(rag_raw.get("prompt_tokens", 0)),
            completion_tokens=int(rag_raw.get("completion_tokens", 0)),
            provider=str(rag_raw.get("provider", "")),
            model=str(rag_raw.get("model", "")),
            scenario="arena_naive_rag",
        )

        rag_chunks = [
            NaiveRAGChunk(
                chunk_id=ch["chunk_id"],
                text=ch["text"],
                score=float(ch.get("score", 0.0)),
                source_name=ch.get("source_name"),
                timestamp=ch.get("timestamp"),
            )
            for ch in rag_raw.get("retrieved_chunks", [])
        ]
        naive_resp = NaiveRAGResponse(
            answer=str(rag_raw.get("answer", "")),
            retrieved_chunks=rag_chunks,
            latency_ms=float(rag_raw.get("latency_ms", 0.0)),
            model_id=rag_raw.get("model"),
            tokens_used=int(rag_raw.get("total_tokens", 0)),
        )

        return CompareQueryResponse(
            query=query,
            as_of_event=as_of_event,
            memorymesh=mm_resp,
            naive_rag=naive_resp,
        )

    @staticmethod
    def _format_claim_line(item: RetrievedClaimItem) -> str:
        c = item.claim
        src_str = ", ".join(
            f"{p.source_name or p.source_id} ({p.source_tier.value if p.source_tier else 'UNKNOWN'})"
            for p in item.provenance
        ) or "Unknown Source"
        scope_str = json.dumps(c.context_scope) if c.context_scope else "global"
        warn_str = f" | WARNING: {c.cascade_warning}" if c.cascade_warning else ""
        return (
            f"- [{c.claim_id}] {c.claim_text} "
            f"(scope={scope_str}, valid_from={c.t_valid_from}, conf={c.confidence:.2f}, sources={src_str}){warn_str}"
        )

    def _build_qa_context_block(
        self,
        active_facts: list[RetrievedClaimItem],
        conflicts: list[RetrievedClaimItem],
        cascade_warnings: list[RetrievedClaimItem],
        filtered_counts: dict[str, int],
        as_of_event: Optional[str],
        as_of_ingest: Optional[str],
    ) -> str:
        sections: list[str] = []
        if as_of_event or as_of_ingest:
            sections.append(
                f"[TIME-TRAVEL CONTEXT]\nas_of_event={as_of_event or 'now'}, as_of_ingest={as_of_ingest or 'now'}"
            )

        active_lines = [self._format_claim_line(i) for i in active_facts] or ["(None)"]
        sections.append("[VERIFIED ACTIVE FACTS]\n" + "\n".join(active_lines))

        conflict_lines = [self._format_claim_line(i) for i in conflicts] or ["(None)"]
        sections.append("[UNRESOLVED CONFLICTS — MUST REPORT BOTH SIDES]\n" + "\n".join(conflict_lines))

        cascade_lines = [self._format_claim_line(i) for i in cascade_warnings] or ["(None)"]
        sections.append("[CASCADE-IMPACTED DEPENDENCIES — WARN USER]\n" + "\n".join(cascade_lines))

        sections.append(
            f"[FILTERED OUT SUMMARY]\n"
            f"Excluded {filtered_counts.get('superseded', 0)} superseded historical claims, "
            f"{filtered_counts.get('quarantined', 0)} quarantined low-trust rumors, "
            f"and {filtered_counts.get('modified', 0)} modified claims."
        )
        return "\n\n".join(sections)

    @staticmethod
    def _deterministic_fallback_answer(
        active_facts: list[RetrievedClaimItem],
        conflicts: list[RetrievedClaimItem],
        cascade_warnings: list[RetrievedClaimItem],
    ) -> str:
        parts: list[str] = []
        if active_facts:
            parts.append("Verified facts: " + "; ".join(i.claim.claim_text for i in active_facts[:3]))
        if conflicts:
            parts.append("UNRESOLVED CONFLICT detected between: " + " VS ".join(i.claim.claim_text for i in conflicts[:2]))
        if cascade_warnings:
            parts.append("CASCADE WARNINGS: " + "; ".join(f"{i.claim.claim_text} ({i.claim.cascade_warning})" for i in cascade_warnings[:3]))
        return " ".join(parts) if parts else "No relevant verified facts found in MemoryMesh."

    # =========================================================================
    # Human-in-the-Loop Conflict Resolution
    # =========================================================================

    def resolve_conflict(
        self,
        conflict_id: str,
        winning_claim_id: Optional[str] = None,
        resolution_note: str = "Resolved via Human-in-the-Loop Audit Drawer",
        resolution: Optional[ConflictResolutionChoice | str] = None,
    ) -> ResolveConflictResponse:
        """Resolve an unresolved conflict by accepting claim A, accepting claim B, or allowing coexistence."""
        with self._lock:
            return self._resolve_conflict_unlocked(
                conflict_id=conflict_id,
                winning_claim_id=winning_claim_id,
                resolution_note=resolution_note,
                resolution=resolution,
            )

    def _resolve_conflict_unlocked(
        self,
        conflict_id: str,
        winning_claim_id: Optional[str] = None,
        resolution_note: str = "Resolved via Human-in-the-Loop Audit Drawer",
        resolution: Optional[ConflictResolutionChoice | str] = None,
    ) -> ResolveConflictResponse:
        """Internal unlocked conflict resolution (caller holds self._lock)."""
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM conflicts WHERE conflict_id = ?", (conflict_id,)).fetchone()
            if not row:
                raise ValueError(f"Conflict not found: {conflict_id}")
            conflict = self.db._row_to_conflict(row)

        if conflict.is_resolved:
            raise ValueError(f"Conflict already resolved: {conflict_id}")

        now = utc_now_iso()
        updated_ids: list[str] = []
        cascade_impacted_ids: list[str] = []

        # Determine mode from either `resolution` enum or `winning_claim_id`
        res_mode: Optional[str] = None
        if resolution is not None:
            res_mode = resolution.value if isinstance(resolution, ConflictResolutionChoice) else str(resolution).lower()
        elif winning_claim_id:
            if winning_claim_id == conflict.claim_a_id:
                res_mode = ConflictResolutionChoice.ACCEPT_A.value
            elif winning_claim_id == conflict.claim_b_id:
                res_mode = ConflictResolutionChoice.ACCEPT_B.value
            else:
                raise ValueError(
                    f"winning_claim_id {winning_claim_id!r} is neither claim_a ({conflict.claim_a_id}) nor claim_b ({conflict.claim_b_id})."
                )
        else:
            raise ValueError("Either winning_claim_id or resolution must be provided.")

        claim_a = self.db.get_claim(conflict.claim_a_id)
        claim_b = self.db.get_claim(conflict.claim_b_id)
        if not claim_a or not claim_b:
            raise ValueError("One or both claims in conflict no longer exist.")

        if res_mode == ConflictResolutionChoice.COEXIST.value:
            for c in (claim_a, claim_b):
                op = compute_opinion(
                    pos_evidence=c.pos_evidence,
                    neg_evidence=max(0.0, c.neg_evidence - self.cfg.conflict_mutual_disbelief),
                    base_rate=c.base_rate,
                    prior_weight=self.cfg.sl_prior_weight,
                )
                self.db.update_claim_fields(
                    c.claim_id,
                    status=ClaimStatus.ACTIVE,
                    pos_evidence=op.pos_evidence,
                    neg_evidence=op.neg_evidence,
                    belief=op.belief,
                    disbelief=op.disbelief,
                    uncertainty=op.uncertainty,
                    confidence=op.confidence,
                )
                updated_ids.append(c.claim_id)
            self.cascade.clear_resolved_cascades(upgraded_claim_id=claim_a.claim_id)
            self.cascade.clear_resolved_cascades(upgraded_claim_id=claim_b.claim_id)
            action_label = RevisionAction.COEXIST.value
        else:
            winner = claim_a if res_mode == ConflictResolutionChoice.ACCEPT_A.value else claim_b
            loser = claim_b if winner.claim_id == claim_a.claim_id else claim_a

            win_op = compute_opinion(
                pos_evidence=winner.pos_evidence + 1.0,
                neg_evidence=max(0.0, winner.neg_evidence - self.cfg.conflict_mutual_disbelief),
                base_rate=winner.base_rate,
                prior_weight=self.cfg.sl_prior_weight,
            )
            self.db.update_claim_fields(
                winner.claim_id,
                status=ClaimStatus.ACTIVE,
                t_valid_to=None,
                t_expired=None,
                superseded_by=None,
                pos_evidence=win_op.pos_evidence,
                neg_evidence=win_op.neg_evidence,
                belief=win_op.belief,
                disbelief=win_op.disbelief,
                uncertainty=win_op.uncertainty,
                confidence=win_op.confidence,
            )
            self.db.update_claim_fields(
                loser.claim_id,
                status=ClaimStatus.SUPERSEDED,
                t_valid_to=now,
                t_expired=now,
                superseded_by=winner.claim_id,
            )
            updated_ids.extend([winner.claim_id, loser.claim_id])
            action_label = RevisionAction.REPLACE.value

            # Re-anchor loser's surviving dependencies to winner, clear conflict-induced cascades,
            # then propagate invalidation only if winner violates any conditional constraint on loser's dependents.
            self.cascade.reanchor_dependencies(loser.claim_id, winner.claim_id)
            self.cascade.clear_resolved_cascades(
                upgraded_claim_id=winner.claim_id,
                replaced_claim_id=loser.claim_id,
            )
            has_conditional_out = (
                loser.claim_id in self.cascade.graph
                and any(
                    bool(d.get("condition_expr"))
                    for _, _, d in self.cascade.graph.out_edges(loser.claim_id, data=True)
                )
            )
            if has_conditional_out:
                impacted = self.cascade.propagate_invalidation(
                    changed_claim_id=loser.claim_id,
                    reason=f"Conflict resolved in favor of {winner.claim_text}",
                    new_object_text=winner.object_text,
                )
                cascade_impacted_ids = [i["claim_id"] for i in impacted]

        # Record HITL resolution in revision_audit for complete Audit Drawer lineage
        self.db.insert_revision_audit(
            RevisionAuditRecord(
                audit_id=f"aud_{uuid.uuid4().hex[:10]}",
                timestamp=now,
                incoming_claim_id=claim_a.claim_id if res_mode != ConflictResolutionChoice.ACCEPT_B.value else claim_b.claim_id,
                target_claim_id=claim_b.claim_id if res_mode != ConflictResolutionChoice.ACCEPT_B.value else claim_a.claim_id,
                action=RevisionAction.COEXIST if res_mode == ConflictResolutionChoice.COEXIST.value else RevisionAction.REPLACE,
                scores={
                    "hitl_resolution": res_mode,
                    "conflict_id": conflict_id,
                    "note": resolution_note,
                },
                cascade_ids=cascade_impacted_ids,
            )
        )

        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE conflicts
                SET is_resolved = 1, resolved_at = ?, resolution_action = ?, resolution_reason = ?
                WHERE conflict_id = ?
                """,
                (now, action_label, resolution_note, conflict_id),
            )
            updated_row = conn.execute("SELECT * FROM conflicts WHERE conflict_id = ?", (conflict_id,)).fetchone()
            updated_conflict = self.db._row_to_conflict(updated_row)

        return ResolveConflictResponse(
            conflict=updated_conflict,
            updated_claim_ids=updated_ids,
            cascade_impacted_ids=cascade_impacted_ids,
        )

    # =========================================================================
    # Graph Snapshot (React Flow + Dual-Timeline Time-Scrubber) & Audit Drawer
    # =========================================================================

    def get_graph_snapshot(
        self,
        as_of_event: Optional[str] = None,
        as_of_ingest: Optional[str] = None,
        context_scope: Optional[dict[str, str]] = None,
        include_quarantined: bool = True,
        include_inactive: bool = True,
    ) -> dict[str, Any]:
        """Build a React Flow-friendly graph snapshot with bi-temporal projection and timeline ticks."""
        with self._lock:
            return self._get_graph_snapshot_unlocked(
                as_of_event=as_of_event,
                as_of_ingest=as_of_ingest,
                context_scope=context_scope,
                include_quarantined=include_quarantined,
                include_inactive=include_inactive,
            )

    def _get_graph_snapshot_unlocked(
        self,
        as_of_event: Optional[str] = None,
        as_of_ingest: Optional[str] = None,
        context_scope: Optional[dict[str, str]] = None,
        include_quarantined: bool = True,
        include_inactive: bool = True,
    ) -> dict[str, Any]:
        """Internal unlocked graph snapshot builder (caller holds self._lock)."""
        entities = self.db.list_entities()
        all_claims = self.db.list_claims()
        all_deps = self.db.list_dependencies()
        all_conflicts = self._list_all_conflicts() if (as_of_event or as_of_ingest) else []
        all_audits = self._list_all_audits() if (as_of_event or as_of_ingest) else []

        t_e = parse_iso_utc(as_of_event) if as_of_event else None
        t_i = parse_iso_utc(as_of_ingest) if as_of_ingest else None

        # Collect distinct timeline ticks (Event Time T and Ingestion Time T')
        timeline_points: list[dict[str, Any]] = []
        seen_ticks: set[tuple[str, str]] = set()
        for c in all_claims:
            key = (c.t_valid_from, c.t_created)
            if key not in seen_ticks:
                seen_ticks.add(key)
                timeline_points.append(
                    {
                        "t_valid_from": c.t_valid_from,
                        "t_created": c.t_created,
                        "claim_id": c.claim_id,
                        "label": f"{c.subject_name or c.subject_id}: {c.predicate} -> {c.object_text}",
                        "status": c.status.value,
                    }
                )
        timeline_points.sort(key=lambda x: x["t_valid_from"])

        # Filter and project claims
        visible_claims: list[ClaimRecord] = []
        for c in all_claims:
            # Ingestion-time filter: hide claims not yet ingested at t_i
            if t_i is not None and parse_iso_utc(c.t_created) > t_i:
                continue
            # Event-time filter: hide claims whose event hasn't happened yet at t_e
            if t_e is not None and parse_iso_utc(c.t_valid_from) > t_e:
                continue
            # Context scope filter (hard exclude DISJOINT)
            if context_scope:
                if classify_context_relation(c.context_scope, context_scope) == ContextRelation.DISJOINT:
                    continue

            proj_status, proj_warn = self._project_status_at_time(
                claim=c,
                as_of_event=as_of_event,
                as_of_ingest=as_of_ingest,
                all_conflicts=all_conflicts,
                all_audits=all_audits,
            )

            if not include_quarantined and proj_status == ClaimStatus.QUARANTINED:
                continue
            if not include_inactive and proj_status in (
                ClaimStatus.SUPERSEDED,
                ClaimStatus.MODIFIED,
                ClaimStatus.QUARANTINED,
            ):
                continue

            visible_claims.append(
                c.model_copy(update={"status": proj_status, "cascade_warning": proj_warn})
            )

        # Build nodes & edges
        entity_map = {e.entity_id: e for e in entities}
        node_map: dict[str, GraphNode] = {}
        edges: list[GraphEdge] = []

        def _ensure_node(nid: str, label: str, etype: str) -> GraphNode:
            if nid not in node_map:
                node_map[nid] = GraphNode(
                    id=nid,
                    label=label,
                    entity_type=etype,
                )
            return node_map[nid]

        counts: dict[str, int] = {s.value: 0 for s in ClaimStatus}
        visible_claim_map: dict[str, ClaimRecord] = {}

        for c in visible_claims:
            visible_claim_map[c.claim_id] = c
            counts[c.status.value] = counts.get(c.status.value, 0) + 1

            subj_ent = entity_map.get(c.subject_id)
            subj_node = _ensure_node(
                c.subject_id,
                subj_ent.canonical_name if subj_ent else (c.subject_name or c.subject_id),
                subj_ent.entity_type if subj_ent else EntityType.SERVICE.value,
            )
            subj_node.claim_count += 1
            if c.status == ClaimStatus.CONFLICTED:
                subj_node.has_conflict = True
            if c.status == ClaimStatus.CASCADE_IMPACTED:
                subj_node.has_cascade = True

            if c.object_entity_id and c.object_entity_id in entity_map:
                obj_ent = entity_map[c.object_entity_id]
                target_id = obj_ent.entity_id
                _ensure_node(target_id, obj_ent.canonical_name, obj_ent.entity_type)
            else:
                # Create a clean literal/value node for scalar attributes (e.g. "800 req/s", "py-legacy-sdk")
                slug = "".join(ch if ch.isalnum() else "_" for ch in c.object_text.lower()).strip("_")[:40]
                target_id = f"val_{c.predicate}_{slug}"
                _ensure_node(target_id, c.object_text, EntityType.POLICY.value)

            edges.append(
                GraphEdge(
                    id=f"edge_{c.claim_id}",
                    source=c.subject_id,
                    target=target_id,
                    claim_id=c.claim_id,
                    predicate=c.predicate,
                    object_text=c.object_text,
                    claim_text=c.claim_text,
                    status=c.status,
                    confidence=round(c.confidence, 4),
                    context_scope=c.context_scope,
                    t_valid_from=c.t_valid_from,
                    t_valid_to=c.t_valid_to,
                    t_created=c.t_created,
                    t_expired=c.t_expired,
                    cascade_warning=c.cascade_warning,
                    is_dependency=False,
                )
            )

        # Also surface explicit ATMS dependency edges between subjects when both claims are visible
        # Prioritize active/conflicted/cascade-impacted downstream claims over superseded ones during dedup
        _dep_status_rank = {
            ClaimStatus.CONFLICTED: 4,
            ClaimStatus.CASCADE_IMPACTED: 3,
            ClaimStatus.ACTIVE: 2,
            ClaimStatus.MODIFIED: 1,
            ClaimStatus.SUPERSEDED: 0,
            ClaimStatus.QUARANTINED: -1,
        }
        sorted_deps = sorted(
            all_deps,
            key=lambda d: (
                _dep_status_rank.get(visible_claim_map[d.downstream_claim_id].status, -1)
                if d.downstream_claim_id in visible_claim_map
                else -2,
                d.created_at,
            ),
            reverse=True,
        )
        dep_edges_seen: set[tuple[str, str, str]] = set()
        for dep in sorted_deps:
            up = visible_claim_map.get(dep.upstream_claim_id)
            down = visible_claim_map.get(dep.downstream_claim_id)
            if not up or not down:
                continue
            if up.subject_id == down.subject_id:
                continue
            dedup_key = (up.subject_id, down.subject_id, dep.dep_type.value)
            if dedup_key in dep_edges_seen:
                continue
            dep_edges_seen.add(dedup_key)
            edges.append(
                GraphEdge(
                    id=f"dep_{dep.dep_id}",
                    source=down.subject_id,
                    target=up.subject_id,
                    claim_id=down.claim_id,
                    predicate=dep.dep_type.value.lower(),
                    object_text=dep.condition_expr or dep.dep_type.value,
                    claim_text=f"{down.subject_name or down.subject_id} {dep.dep_type.value} {up.subject_name or up.subject_id}"
                    + (f" ({dep.condition_expr})" if dep.condition_expr else ""),
                    status=down.status,
                    confidence=round(down.confidence, 4),
                    context_scope=down.context_scope,
                    t_valid_from=down.t_valid_from,
                    t_valid_to=down.t_valid_to,
                    t_created=down.t_created,
                    t_expired=down.t_expired,
                    cascade_warning=down.cascade_warning,
                    is_dependency=True,
                    dep_type=dep.dep_type.value,
                    condition_expr=dep.condition_expr,
                )
            )

        stats = {
            "total_nodes": len(node_map),
            "total_edges": len(edges),
            "total_claims": len(visible_claims),
            **counts,
        }

        return {
            "nodes": [n.model_dump() for n in node_map.values()],
            "edges": [e.model_dump() for e in edges],
            "counts": counts,
            "stats": stats,
            "timeline_ticks": timeline_points,
            "timeline_points": timeline_points,
        }

    def get_claim_audit(self, claim_id: str) -> Optional[ClaimAuditResponse]:
        """Return complete bi-temporal audit record for the Audit Drawer."""
        claim = self.db.get_claim(claim_id)
        if not claim:
            return None

        opinion = SubjectiveOpinion(
            pos_evidence=claim.pos_evidence,
            neg_evidence=claim.neg_evidence,
            base_rate=claim.base_rate,
            belief=claim.belief,
            disbelief=claim.disbelief,
            uncertainty=claim.uncertainty,
            confidence=claim.confidence,
        )
        provenance = self.db.get_provenance_for_claim(claim_id)
        conflicts = self.db.get_conflicts_for_claim(claim_id)

        with self.db.transaction() as conn:
            audit_rows = conn.execute(
                """
                SELECT * FROM revision_audit
                WHERE incoming_claim_id = ? OR target_claim_id = ?
                ORDER BY timestamp ASC
                """,
                (claim_id, claim_id),
            ).fetchall()
            audit_trail = [
                RevisionAuditRecord(
                    audit_id=r["audit_id"],
                    timestamp=r["timestamp"],
                    incoming_claim_id=r["incoming_claim_id"],
                    target_claim_id=r["target_claim_id"],
                    action=RevisionAction(r["action"]),
                    scores=json.loads(r["scores_json"] or "{}"),
                    cascade_ids=json.loads(r["cascade_ids_json"] or "[]"),
                )
                for r in audit_rows
            ]

            supersedes_rows = conn.execute(
                """
                SELECT c.*, e1.canonical_name AS subject_name, e2.canonical_name AS object_entity_name
                FROM claims c
                LEFT JOIN entities e1 ON c.subject_id = e1.entity_id
                LEFT JOIN entities e2 ON c.object_entity_id = e2.entity_id
                WHERE c.superseded_by = ?
                """,
                (claim_id,),
            ).fetchall()
            supersedes_claims = [self.db._row_to_claim(r) for r in supersedes_rows]

        all_deps = self.db.list_dependencies()
        upstream_deps = [d for d in all_deps if d.downstream_claim_id == claim_id]
        downstream_deps = [d for d in all_deps if d.upstream_claim_id == claim_id]
        superseded_by_claim = self.db.get_claim(claim.superseded_by) if claim.superseded_by else None

        return ClaimAuditResponse(
            claim=claim,
            opinion=opinion,
            provenance=provenance,
            conflicts=conflicts,
            audit_trail=audit_trail,
            upstream_dependencies=upstream_deps,
            downstream_dependencies=downstream_deps,
            superseded_by_claim=superseded_by_claim,
            supersedes_claims=supersedes_claims,
        )

    # =========================================================================
    # Reset & SpectoCloud Demo Seeding
    # =========================================================================

    def reset_all(self, keep_telemetry: bool = False) -> None:
        """Clear all stored claims, entities, indices, and Naive RAG baseline."""
        with self._lock:
            self.db.reset_data(keep_telemetry=keep_telemetry)
            self.naive_rag.reset()
            self.retriever.rebuild_index()
            self.cascade.rebuild_graph()

    def seed_demo_storyline(
        self,
        up_to_event: Optional[str] = None,
        preset_id: Optional[str] = None,
        reset_first: bool = False,
    ) -> list[IngestResponse]:
        """Seed the deterministic SpectoCloud InfraOps storyline through the REAL NLI/Revision/Cascade engine."""
        with self._lock:
            if reset_first:
                self.reset_all(keep_telemetry=False)

            events: list[DemoEvent]
            if preset_id:
                events = get_events_for_preset(preset_id)
            else:
                events = get_events_up_to(up_to_event)

            responses: list[IngestResponse] = []
            for ev in events:
                resp = self.ingest_event(
                    event=ev.request,
                    pre_extracted_claims=ev.request.structured_claims,
                )
                responses.append(resp)
            return responses

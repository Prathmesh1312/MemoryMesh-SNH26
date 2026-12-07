"""Hybrid bi-temporal retrieval engine: FAISS IndexFlatIP + BM25Okapi RRF + NetworkX 1-hop boost."""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Optional

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import faiss
import networkx as nx
import numpy as np
from rank_bm25 import BM25Okapi

from app.config import revision_config
from app.db import Database, utc_now_iso
from app.ml.embeddings import EmbeddingModel
from app.models import ClaimRecord, ClaimStatus

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)*")
_CANDIDATE_STATUSES = [
    ClaimStatus.ACTIVE,
    ClaimStatus.CONFLICTED,
    ClaimStatus.CASCADE_IMPACTED,
]


def _normalize_iso_utc(ts: str) -> str:
    """Normalize an ISO-8601 timestamp string to YYYY-MM-DDTHH:MM:SSZ (stripping fractional seconds)."""
    raw = ts.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except ValueError:
        return ts.strip()


def _tokenize(text: str) -> list[str]:
    """Lightweight tokenizer preserving version numbers (e.g. '3.12') and hyphenated sub-parts."""
    return _TOKEN_RE.findall((text or "").lower())


def _context_multiplier(
    claim_scope: dict[str, str],
    filter_scope: Optional[dict[str, str]],
) -> float:
    """Compute context scope multiplier gamma_ctx.

    - If filter_scope is None or empty: 1.0 (no scope filtering)
    - If any shared key disagrees (DISJOINT): 0.0 (hard exclude)
    - If exact match: 1.0
    - If claim is broader/global (subset of filter): 0.80
    - If claim is narrower (superset of filter, all filter keys match): 0.90
    """
    if not filter_scope:
        return 1.0
    c_scope = claim_scope or {}
    for k, v in filter_scope.items():
        if k in c_scope and str(c_scope[k]).lower() != str(v).lower():
            return 0.0
    if c_scope == filter_scope:
        return 1.0
    if all(k in filter_scope and str(filter_scope[k]).lower() == str(v).lower() for k, v in c_scope.items()):
        # Claim is broader or global (including {})
        return 0.80
    if all(k in c_scope and str(c_scope[k]).lower() == str(v).lower() for k, v in filter_scope.items()):
        # Claim is more specific than filter but compatible
        return 0.90
    return 0.80


class HybridRetriever:
    """FAISS IndexFlatIP + BM25Okapi RRF (k=60) + NetworkX 1-hop boost + Bi-Temporal SQL filtering."""

    def __init__(
        self,
        db: Database,
        embedder: EmbeddingModel,
        rrf_k: Optional[int] = None,
        cosine_floor: Optional[float] = None,
    ) -> None:
        self.db = db
        self.embedder = embedder
        self.rrf_k = rrf_k if rrf_k is not None else revision_config.retrieval_rrf_k
        self.cosine_floor = cosine_floor if cosine_floor is not None else revision_config.retrieval_cosine_floor

        self._dim = embedder.dim
        self._faiss_index = faiss.IndexFlatIP(self._dim)
        self._claim_ids: list[str] = []
        self._claim_id_to_pos: dict[str, int] = {}
        self._claim_texts: dict[str, str] = {}
        self._tokenized_corpus: list[list[str]] = []
        self._bm25: Optional[BM25Okapi] = None
        self._bm25_dirty: bool = False

        # In-memory entity-claim projection (G_mem) for 1-hop entity-neighbor boost
        self.graph: nx.MultiDiGraph = nx.MultiDiGraph()

    def _rebuild_bm25_if_dirty(self) -> None:
        if not self._bm25_dirty:
            return
        if self._tokenized_corpus:
            self._bm25 = BM25Okapi(self._tokenized_corpus)
        else:
            self._bm25 = None
        self._bm25_dirty = False

    def _sync_graph_from_db(self) -> None:
        """Rebuild NetworkX MultiDiGraph G_mem from SQLite claims."""
        g = nx.MultiDiGraph()
        for ent in self.db.list_entities():
            g.add_node(ent.entity_id, canonical_name=ent.canonical_name, entity_type=ent.entity_type)
        for claim in self.db.list_claims():
            if claim.status == ClaimStatus.QUARANTINED:
                continue
            target = claim.object_entity_id or f"lit:{claim.object_text.lower()}"
            g.add_edge(
                claim.subject_id,
                target,
                key=claim.claim_id,
                claim_id=claim.claim_id,
                predicate=claim.predicate,
                status=claim.status.value,
                confidence=claim.confidence,
            )
        self.graph = g

    def rebuild_index(self) -> int:
        """Reload all non-quarantined claim embeddings from SQLite and rebuild FAISS, BM25, and G_mem."""
        rows = self.db.get_all_claim_embeddings(exclude_quarantined=True)

        self._faiss_index = faiss.IndexFlatIP(self._dim)
        self._claim_ids = []
        self._claim_id_to_pos = {}
        self._claim_texts = {}
        self._tokenized_corpus = []

        vectors: list[np.ndarray] = []
        for claim_id, claim_text, vec in rows:
            if vec is None or vec.size != self._dim:
                vec = self.embedder.encode_one(claim_text)
            arr = np.asarray(vec, dtype=np.float32).reshape(-1)
            norm = float(np.linalg.norm(arr))
            if norm > 1e-12:
                arr = arr / norm
            pos = len(self._claim_ids)
            self._claim_ids.append(claim_id)
            self._claim_id_to_pos[claim_id] = pos
            self._claim_texts[claim_id] = claim_text
            self._tokenized_corpus.append(_tokenize(claim_text) or ["_empty_"])
            vectors.append(arr)

        if vectors:
            mat = np.vstack(vectors).astype(np.float32)
            self._faiss_index.add(mat)
            self._bm25 = BM25Okapi(self._tokenized_corpus)
        else:
            self._bm25 = None

        self._bm25_dirty = False
        self._sync_graph_from_db()
        return len(self._claim_ids)

    def add_claim_vector(self, claim_id: str, vec: np.ndarray, text: str) -> None:
        """Incrementally add a claim vector and text to FAISS, BM25, and G_mem."""
        arr = np.asarray(vec, dtype=np.float32).reshape(-1)
        if arr.size != self._dim:
            raise ValueError(f"Expected vector dim {self._dim}, got {arr.size}")
        norm = float(np.linalg.norm(arr))
        if norm > 1e-12:
            arr = arr / norm

        if claim_id in self._claim_id_to_pos:
            # Update text and rebuild lazily on next rebuild if needed
            pos = self._claim_id_to_pos[claim_id]
            self._claim_texts[claim_id] = text
            self._tokenized_corpus[pos] = _tokenize(text) or ["_empty_"]
            self._bm25_dirty = True
        else:
            pos = len(self._claim_ids)
            self._claim_ids.append(claim_id)
            self._claim_id_to_pos[claim_id] = pos
            self._claim_texts[claim_id] = text
            self._tokenized_corpus.append(_tokenize(text) or ["_empty_"])
            self._faiss_index.add(arr.reshape(1, -1))
            self._bm25_dirty = True

        # Keep G_mem updated if claim is already persisted in SQLite
        claim = self.db.get_claim(claim_id)
        if claim is not None and claim.status != ClaimStatus.QUARANTINED:
            if not self.graph.has_node(claim.subject_id):
                self.graph.add_node(claim.subject_id, canonical_name=claim.subject_name or claim.subject_id)
            target = claim.object_entity_id or f"lit:{claim.object_text.lower()}"
            self.graph.add_edge(
                claim.subject_id,
                target,
                key=claim.claim_id,
                claim_id=claim.claim_id,
                predicate=claim.predicate,
                status=claim.status.value,
                confidence=claim.confidence,
            )

    def _hybrid_search_ids(
        self,
        query_vec: np.ndarray,
        query_text: str,
        allowed_ids: Optional[set[str]] = None,
        cosine_floor: Optional[float] = None,
        limit: int = 32,
    ) -> dict[str, dict[str, float]]:
        """Run FAISS + BM25 and fuse with RRF (k=60). Returns {claim_id: {cosine_sim, bm25_score, rrf_score}}."""
        if not self._claim_ids:
            return {}

        self._rebuild_bm25_if_dirty()

        q_arr = np.asarray(query_vec, dtype=np.float32).reshape(1, -1)
        norm = float(np.linalg.norm(q_arr))
        if norm > 1e-12:
            q_arr = q_arr / norm

        search_k = min(len(self._claim_ids), max(limit * 3, 50))
        sims, idxs = self._faiss_index.search(q_arr, search_k)

        vec_ranks: dict[str, int] = {}
        cos_scores: dict[str, float] = {}
        rank_counter = 1
        for sim, idx in zip(sims[0].tolist(), idxs[0].tolist()):
            if idx < 0 or idx >= len(self._claim_ids):
                continue
            cid = self._claim_ids[idx]
            if allowed_ids is not None and cid not in allowed_ids:
                continue
            cos_scores[cid] = float(sim)
            if cosine_floor is not None and sim < cosine_floor:
                continue
            vec_ranks[cid] = rank_counter
            rank_counter += 1

        bm25_ranks: dict[str, int] = {}
        bm25_scores: dict[str, float] = {}
        q_tokens = _tokenize(query_text)
        if self._bm25 is not None and q_tokens:
            raw_bm25 = self._bm25.get_scores(q_tokens)
            scored_bm25: list[tuple[float, str]] = []
            for pos, score in enumerate(raw_bm25):
                if score <= 0.0:
                    continue
                cid = self._claim_ids[pos]
                if allowed_ids is not None and cid not in allowed_ids:
                    continue
                scored_bm25.append((float(score), cid))
            scored_bm25.sort(key=lambda x: x[0], reverse=True)
            for r_idx, (sc, cid) in enumerate(scored_bm25[:search_k], start=1):
                bm25_ranks[cid] = r_idx
                bm25_scores[cid] = sc

        all_cids = set(vec_ranks.keys()) | set(bm25_ranks.keys())
        fused: dict[str, dict[str, float]] = {}
        for cid in all_cids:
            rrf = 0.0
            if cid in vec_ranks:
                rrf += 1.0 / (self.rrf_k + vec_ranks[cid])
            if cid in bm25_ranks:
                rrf += 1.0 / (self.rrf_k + bm25_ranks[cid])
            fused[cid] = {
                "cosine_sim": round(cos_scores.get(cid, 0.0), 6),
                "bm25_score": round(bm25_scores.get(cid, 0.0), 6),
                "rrf_score": round(rrf, 6),
            }
        return fused

    @staticmethod
    def _claim_to_result_dict(
        claim: ClaimRecord,
        score: float,
        match_source: str,
        cosine_sim: float = 0.0,
        bm25_score: float = 0.0,
        rrf_score: float = 0.0,
        graph_boost: float = 0.0,
        provenance: Optional[list[Any]] = None,
    ) -> dict[str, Any]:
        return {
            "claim_id": claim.claim_id,
            "claim": claim,
            "subject_id": claim.subject_id,
            "subject_name": claim.subject_name,
            "predicate": claim.predicate,
            "predicate_cardinality": claim.predicate_cardinality.value,
            "object_text": claim.object_text,
            "object_entity_id": claim.object_entity_id,
            "claim_text": claim.claim_text,
            "context_scope": claim.context_scope,
            "t_valid_from": claim.t_valid_from,
            "t_valid_to": claim.t_valid_to,
            "t_created": claim.t_created,
            "t_expired": claim.t_expired,
            "status": claim.status.value,
            "confidence": claim.confidence,
            "cascade_warning": claim.cascade_warning,
            "score": round(float(score), 6),
            "cosine_sim": round(float(cosine_sim), 6),
            "bm25_score": round(float(bm25_score), 6),
            "rrf_score": round(float(rrf_score), 6),
            "graph_boost": round(float(graph_boost), 6),
            "match_source": match_source,
            "provenance": provenance if provenance is not None else [],
        }

    def find_revision_candidates(
        self,
        subject_id: str,
        predicate: str,
        claim_text: str,
        claim_vec: np.ndarray,
        top_k: int = 8,
    ) -> list[dict[str, Any]]:
        """Retrieve revision candidates combining exact (subject_id, predicate) + FAISS + BM25 RRF."""
        # 1. Exact canonical (subject_id, predicate) match over live statuses
        exact_claims = self.db.list_claims(
            statuses=_CANDIDATE_STATUSES,
            subject_id=subject_id,
            predicate=predicate,
        )
        exact_map: dict[str, ClaimRecord] = {c.claim_id: c for c in exact_claims}

        # 2. All eligible live claims for hybrid RRF filtering
        live_claims = self.db.list_claims(statuses=_CANDIDATE_STATUSES)
        live_map: dict[str, ClaimRecord] = {c.claim_id: c for c in live_claims}

        if not live_map:
            return []

        # Ensure index is populated if DB already has claims
        if not self._claim_ids and live_map:
            self.rebuild_index()

        hybrid_hits = self._hybrid_search_ids(
            query_vec=claim_vec,
            query_text=claim_text,
            allowed_ids=set(live_map.keys()),
            cosine_floor=self.cosine_floor,
            limit=max(top_k * 2, 16),
        )

        # Merge exact + hybrid hits
        max_rrf = max((h["rrf_score"] for h in hybrid_hits.values()), default=1.0) or 1.0
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()

        # Always include exact canonical key matches first
        for cid, claim in exact_map.items():
            seen.add(cid)
            h = hybrid_hits.get(cid)
            norm_rrf = (h["rrf_score"] / max_rrf) if h else 0.0
            merged.append(
                self._claim_to_result_dict(
                    claim=claim,
                    score=1.0 + norm_rrf,
                    match_source="exact+hybrid" if h else "exact",
                    cosine_sim=h["cosine_sim"] if h else 0.0,
                    bm25_score=h["bm25_score"] if h else 0.0,
                    rrf_score=h["rrf_score"] if h else 0.0,
                )
            )

        # Add remaining hybrid matches ranked by RRF
        hybrid_only = [
            (cid, h)
            for cid, h in hybrid_hits.items()
            if cid not in seen and cid in live_map
        ]
        hybrid_only.sort(key=lambda x: (x[1]["rrf_score"], x[1]["cosine_sim"]), reverse=True)

        remaining_slots = max(0, top_k - len(merged))
        for cid, h in hybrid_only[:remaining_slots]:
            claim = live_map[cid]
            merged.append(
                self._claim_to_result_dict(
                    claim=claim,
                    score=h["rrf_score"] / max_rrf,
                    match_source="hybrid",
                    cosine_sim=h["cosine_sim"],
                    bm25_score=h["bm25_score"],
                    rrf_score=h["rrf_score"],
                )
            )

        merged.sort(key=lambda x: x["score"], reverse=True)
        return merged

    def _query_bitemporal_claims(
        self,
        as_of_event: Optional[str],
        as_of_ingest: Optional[str],
    ) -> list[ClaimRecord]:
        """Exact SQL bi-temporal filter over Event Time T and optional Ingestion Time T'."""
        if as_of_event is None and as_of_ingest is None:
            clauses = [
                "c.t_valid_to IS NULL",
                "c.status NOT IN ('SUPERSEDED', 'MODIFIED', 'QUARANTINED')",
            ]
            params: list[Any] = []
        else:
            clauses = ["c.status != 'QUARANTINED'"]
            params = []
            t_e = _normalize_iso_utc(as_of_event) if as_of_event is not None else None
            t_i = _normalize_iso_utc(as_of_ingest) if as_of_ingest is not None else None

            if t_e is not None:
                clauses.append("c.t_valid_from <= ?")
                params.append(t_e)
                if t_i is not None:
                    clauses.append("(c.t_valid_to IS NULL OR c.t_valid_to > ? OR (c.t_expired IS NOT NULL AND c.t_expired > ?))")
                    params.extend([t_e, t_i])
                else:
                    clauses.append("(c.t_valid_to IS NULL OR c.t_valid_to > ?)")
                    params.append(t_e)

            if t_i is not None:
                clauses.append("c.t_created <= ?")
                clauses.append("(c.t_expired IS NULL OR c.t_expired > ?)")
                params.extend([t_i, t_i])

        sql = f"""
            SELECT c.*, e1.canonical_name AS subject_name, e2.canonical_name AS object_entity_name
            FROM claims c
            LEFT JOIN entities e1 ON c.subject_id = e1.entity_id
            LEFT JOIN entities e2 ON c.object_entity_id = e2.entity_id
            WHERE {' AND '.join(clauses)}
            ORDER BY c.t_valid_from ASC, c.t_created ASC
        """
        with self.db.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self.db._row_to_claim(r) for r in rows]

    def retrieve_for_query(
        self,
        query: str,
        as_of_event: Optional[str] = None,
        as_of_ingest: Optional[str] = None,
        context_scope: Optional[dict[str, str]] = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """Bi-temporal + context-scoped + hybrid RRF + 1-hop NetworkX neighbor + confidence retrieval."""
        eligible_claims = self._query_bitemporal_claims(as_of_event=as_of_event, as_of_ingest=as_of_ingest)
        if not eligible_claims:
            return []

        # Apply context scope filter (hard-exclude DISJOINT claims)
        scoped_claims: dict[str, tuple[ClaimRecord, float]] = {}
        for claim in eligible_claims:
            gamma = _context_multiplier(claim.context_scope, context_scope)
            if gamma > 0.0:
                scoped_claims[claim.claim_id] = (claim, gamma)

        if not scoped_claims:
            return []

        if not self._claim_ids:
            self.rebuild_index()

        query_vec = self.embedder.encode_query(query)
        hybrid_hits = self._hybrid_search_ids(
            query_vec=query_vec,
            query_text=query,
            allowed_ids=set(scoped_claims.keys()),
            cosine_floor=None,
            limit=max(top_k * 3, 24),
        )

        # Normalize RRF to S_hybrid in [0, 1]
        max_rrf = max((h["rrf_score"] for h in hybrid_hits.values()), default=0.0)
        if max_rrf <= 0.0:
            max_rrf = 1.0

        # Identify seed entities from query text + top-3 hybrid hits for 1-hop NetworkX neighbor boost
        q_low = query.lower()
        seed_entities: set[str] = set()
        for cid, (claim, _) in scoped_claims.items():
            if claim.subject_name and claim.subject_name.lower() in q_low:
                seed_entities.add(claim.subject_id)
            if claim.object_entity_name and claim.object_entity_name.lower() in q_low:
                if claim.object_entity_id:
                    seed_entities.add(claim.object_entity_id)

        top_hybrid_cids = sorted(
            hybrid_hits.keys(),
            key=lambda cid: hybrid_hits[cid]["rrf_score"],
            reverse=True,
        )[:3]
        for cid in top_hybrid_cids:
            cl = scoped_claims[cid][0]
            seed_entities.add(cl.subject_id)
            if cl.object_entity_id:
                seed_entities.add(cl.object_entity_id)

        one_hop_entities: set[str] = set(seed_entities)
        for ent_id in seed_entities:
            if self.graph.has_node(ent_id):
                one_hop_entities.update(self.graph.successors(ent_id))
                one_hop_entities.update(self.graph.predecessors(ent_id))

        # Score every eligible claim using Blueprint Section 3.7 formula:
        # Score(c) = (0.85 * S_hybrid + S_graph) * (0.60 + 0.40 * E(omega_c)) * gamma_ctx
        scored_items: list[dict[str, Any]] = []
        for cid, (claim, gamma) in scoped_claims.items():
            h = hybrid_hits.get(cid, {"cosine_sim": 0.0, "bm25_score": 0.0, "rrf_score": 0.0})
            s_hybrid = h["rrf_score"] / max_rrf
            in_one_hop = (claim.subject_id in one_hop_entities) or (
                claim.object_entity_id is not None and claim.object_entity_id in one_hop_entities
            )
            s_graph = 0.15 if in_one_hop else 0.0
            conf_weight = 0.60 + 0.40 * float(claim.confidence)
            final_score = (0.85 * s_hybrid + s_graph) * conf_weight * gamma

            scored_items.append(
                self._claim_to_result_dict(
                    claim=claim,
                    score=final_score,
                    match_source="hybrid+graph" if s_graph > 0 else "hybrid",
                    cosine_sim=h["cosine_sim"],
                    bm25_score=h["bm25_score"],
                    rrf_score=h["rrf_score"],
                    graph_boost=s_graph,
                )
            )

        scored_items.sort(key=lambda x: x["score"], reverse=True)
        selected = scored_items[:top_k]
        selected_ids = {item["claim_id"] for item in selected}

        # Guarantee dedicated slots for CONFLICTED / CASCADE_IMPACTED claims touching seed/1-hop entities
        for item in scored_items[top_k:]:
            cl: ClaimRecord = item["claim"]
            if cl.status in (ClaimStatus.CONFLICTED, ClaimStatus.CASCADE_IMPACTED):
                if (cl.subject_id in one_hop_entities) or (
                    cl.object_entity_id is not None and cl.object_entity_id in one_hop_entities
                ):
                    if item["claim_id"] not in selected_ids:
                        selected.append(item)
                        selected_ids.add(item["claim_id"])

        # Attach provenance citations for QA packaging
        for item in selected:
            item["provenance"] = self.db.get_provenance_for_claim(item["claim_id"])

        return selected

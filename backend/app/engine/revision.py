"""Deterministic Hansson Non-Prioritized Belief Revision + Jøsang Subjective Logic Engine."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import RevisionConfig, revision_config
from app.db import Database, utc_now_iso
from app.models import (
    ClaimRecord,
    ClaimStatus,
    ConflictRecord,
    ContextRelation,
    NLIScoreDetail,
    PredicateCardinality,
    ProvenanceRecord,
    RevisionAction,
    RevisionAuditRecord,
    RevisionDecisionResult,
    SourceRecord,
    Stance,
    SubjectiveOpinion,
    TimeRelation,
)

# =============================================================================
# Jøsang Subjective Logic & Epistemic Authority Helpers
# =============================================================================


def source_reliability(trust_alpha: float, trust_beta: float) -> float:
    """Compute Beta reliability prior tau = alpha / (alpha + beta)."""
    denom = trust_alpha + trust_beta
    return trust_alpha / denom if denom > 0.0 else 0.5


def compute_opinion(
    pos_evidence: float,
    neg_evidence: float,
    base_rate: float = 0.5,
    prior_weight: float = 2.0,
) -> SubjectiveOpinion:
    """Map evidence (r, s) to a Jøsang Subjective Logic Binomial Opinion ω = (b, d, u, a)."""
    r = max(0.0, float(pos_evidence))
    s = max(0.0, float(neg_evidence))
    a = min(1.0, max(0.0, float(base_rate)))
    w = max(1e-6, float(prior_weight))
    denom = r + s + w
    b = r / denom
    d = s / denom
    u = w / denom
    confidence = b + a * u
    return SubjectiveOpinion(
        pos_evidence=r,
        neg_evidence=s,
        base_rate=a,
        belief=b,
        disbelief=d,
        uncertainty=u,
        confidence=confidence,
    )


def initial_opinion(
    tau: float,
    extraction_conf: float = 0.95,
    cfg: RevisionConfig = revision_config,
) -> SubjectiveOpinion:
    """Compute initial discounted Subjective Logic opinion from source reliability and extraction conf."""
    tau_c = min(1.0, max(0.0, float(tau)))
    e_c = min(1.0, max(0.0, float(extraction_conf)))
    r0 = tau_c * e_c * cfg.sl_unit_evidence
    s0 = (1.0 - tau_c) * e_c * cfg.sl_unit_evidence
    return compute_opinion(
        pos_evidence=r0,
        neg_evidence=s0,
        base_rate=cfg.sl_base_rate,
        prior_weight=cfg.sl_prior_weight,
    )


def cumulative_fuse(
    current_r: float,
    current_s: float,
    tau_new: float,
    extraction_conf_new: float = 0.95,
    cfg: RevisionConfig = revision_config,
) -> SubjectiveOpinion:
    """Apply Jøsang Cumulative Fusion (⊕) for independent corroborating evidence."""
    tau_c = min(1.0, max(0.0, float(tau_new)))
    e_c = min(1.0, max(0.0, float(extraction_conf_new)))
    delta_r = tau_c * e_c * cfg.sl_unit_evidence
    delta_s = (1.0 - tau_c) * e_c * cfg.sl_unit_evidence
    return compute_opinion(
        pos_evidence=current_r + delta_r,
        neg_evidence=current_s + delta_s,
        base_rate=cfg.sl_base_rate,
        prior_weight=cfg.sl_prior_weight,
    )


def epistemic_authority(
    confidence: float,
    max_source_tau: float,
    cfg: RevisionConfig = revision_config,
) -> float:
    """Compute Epistemic Authority A(c) = 0.65 * E(ω_c) + 0.35 * max_tau."""
    return (
        cfg.authority_opinion_weight * float(confidence)
        + cfg.authority_source_weight * float(max_source_tau)
    )


# =============================================================================
# Context Scope, Bi-Temporal & Normalization Helpers
# =============================================================================


def _norm_scope(scope: Optional[dict[str, str]]) -> dict[str, str]:
    if not scope:
        return {}
    return {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in scope.items()
        if str(k).strip() and str(v).strip()
    }


def classify_context_relation(
    ctx_new: Optional[dict[str, str]],
    ctx_old: Optional[dict[str, str]],
) -> ContextRelation:
    """Classify scope relation between incoming and existing claims.

    - DISJOINT: any shared key has a different value (e.g. prod vs staging, eu-west-1 vs us-east-1).
    - IDENTICAL: exact same normalized key-value dict.
    - NARROWING: old scope is a strict subset of new scope (new is more specific).
    - BROADENING: new scope is a strict subset of old scope (new is broader/global).
    """
    n = _norm_scope(ctx_new)
    o = _norm_scope(ctx_old)

    shared_keys = set(n.keys()) & set(o.keys())
    for k in shared_keys:
        if n[k] != o[k]:
            return ContextRelation.DISJOINT

    if n == o:
        return ContextRelation.IDENTICAL

    if set(o.keys()).issubset(set(n.keys())):
        return ContextRelation.NARROWING

    if set(n.keys()).issubset(set(o.keys())):
        return ContextRelation.BROADENING

    # Non-overlapping orthogonal scope keys without contradiction
    return ContextRelation.NARROWING if len(n) >= len(o) else ContextRelation.BROADENING


def parse_iso_utc(ts: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    raw = ts.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def classify_time_relation(
    t_valid_new: str,
    t_valid_old: str,
    t_created_new: Optional[str] = None,
    t_created_old: Optional[str] = None,
    window_sec: int = 3600,
) -> TimeRelation:
    """Classify bi-temporal relation between incoming and existing claims."""
    dt_new = parse_iso_utc(t_valid_new)
    dt_old = parse_iso_utc(t_valid_old)
    delta_sec = (dt_new - dt_old).total_seconds()

    if abs(delta_sec) <= window_sec:
        return TimeRelation.CONTEMPORANEOUS
    if delta_sec > window_sec:
        return TimeRelation.STRICTLY_NEWER
    # Incoming event occurred strictly earlier than existing claim -> HISTORICAL_BACKFILL
    return TimeRelation.HISTORICAL_BACKFILL


def _norm_object(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", " ", (text or "").lower()).strip()


def _extract_nli_fields(score_obj: Any) -> dict[str, float]:
    """Extract bidirectional NLI fields from either an NLIScore object or a dict."""
    if score_obj is None:
        return {
            "p_contra": 0.0,
            "p_entail": 0.0,
            "p_neutral": 1.0,
            "fwd_contra": 0.0,
            "rev_contra": 0.0,
            "fwd_entail": 0.0,
            "rev_entail": 0.0,
        }
    if isinstance(score_obj, dict):
        return {
            "p_contra": float(score_obj.get("p_contra", 0.0)),
            "p_entail": float(score_obj.get("p_entail", 0.0)),
            "p_neutral": float(score_obj.get("p_neutral", 0.0)),
            "fwd_contra": float(score_obj.get("fwd_contra", score_obj.get("p_contra_fwd", 0.0))),
            "rev_contra": float(score_obj.get("rev_contra", score_obj.get("p_contra_rev", 0.0))),
            "fwd_entail": float(score_obj.get("fwd_entail", score_obj.get("p_entail_fwd", 0.0))),
            "rev_entail": float(score_obj.get("rev_entail", score_obj.get("p_entail_rev", 0.0))),
        }
    return {
        "p_contra": float(getattr(score_obj, "p_contra", 0.0)),
        "p_entail": float(getattr(score_obj, "p_entail", 0.0)),
        "p_neutral": float(getattr(score_obj, "p_neutral", 0.0)),
        "fwd_contra": float(getattr(score_obj, "fwd_contra", 0.0)),
        "rev_contra": float(getattr(score_obj, "rev_contra", 0.0)),
        "fwd_entail": float(getattr(score_obj, "fwd_entail", 0.0)),
        "rev_entail": float(getattr(score_obj, "rev_entail", 0.0)),
    }


# =============================================================================
# BeliefRevisionEngine (Hansson R0–R8 + Subjective Logic)
# =============================================================================


class BeliefRevisionEngine:
    """Deterministic belief revision engine implementing Hansson R0–R8 + Jøsang Subjective Logic."""

    def __init__(self, db: Database, cfg: RevisionConfig = revision_config) -> None:
        self.db = db
        self.cfg = cfg

    def _max_source_tau_for_claim(self, claim_id: str, fallback: float = 0.5) -> float:
        provs = self.db.get_provenance_for_claim(claim_id)
        rels = [p.source_reliability for p in provs if p.source_reliability is not None]
        return max(rels) if rels else fallback

    def _check_structural_clash(self, new_claim: ClaimRecord, old_claim: ClaimRecord) -> bool:
        """Structural functional-dependency clash: same (subject, single-valued predicate), different object."""
        if new_claim.subject_id != old_claim.subject_id:
            return False
        if new_claim.predicate.strip().lower() != old_claim.predicate.strip().lower():
            return False
        if old_claim.predicate_cardinality != PredicateCardinality.SINGLE_VALUED:
            return False
        return _norm_object(new_claim.object_text) != _norm_object(old_claim.object_text)

    def _find_backfill_successor(self, new_claim: ClaimRecord, fallback_old: ClaimRecord) -> ClaimRecord:
        """Find the earliest claim with the same (subject, predicate, scope) whose t_valid_from > new_claim.t_valid_from.

        This ensures a delayed historical backfill (e.g. Oct 28 Python 3.9) gets closed cleanly at
        the start of the immediately following claim (e.g. Nov 01 Python 3.10) rather than jumping
        straight to the current active claim (Nov 15 Python 3.12).
        """
        new_dt = parse_iso_utc(new_claim.t_valid_from)
        same_key = self.db.list_claims(
            subject_id=new_claim.subject_id,
            predicate=new_claim.predicate,
        )
        candidates: list[tuple[datetime, ClaimRecord]] = []
        for c in same_key:
            if c.status == ClaimStatus.QUARANTINED or c.claim_id == new_claim.claim_id:
                continue
            if classify_context_relation(new_claim.context_scope, c.context_scope) == ContextRelation.DISJOINT:
                continue
            c_dt = parse_iso_utc(c.t_valid_from)
            if c_dt > new_dt:
                candidates.append((c_dt, c))
        if candidates:
            candidates.sort(key=lambda pair: pair[0])
            return candidates[0][1]
        return fallback_old

    def _find_backfill_predecessors(self, new_claim: ClaimRecord) -> list[ClaimRecord]:
        """Find same-key non-disjoint predecessors whose validity interval overlaps new_claim.t_valid_from."""
        new_dt = parse_iso_utc(new_claim.t_valid_from)
        same_key = self.db.list_claims(
            subject_id=new_claim.subject_id,
            predicate=new_claim.predicate,
        )
        preds: list[ClaimRecord] = []
        for c in same_key:
            if c.status == ClaimStatus.QUARANTINED or c.claim_id == new_claim.claim_id:
                continue
            if classify_context_relation(new_claim.context_scope, c.context_scope) == ContextRelation.DISJOINT:
                continue
            c_from = parse_iso_utc(c.t_valid_from)
            c_to = parse_iso_utc(c.t_valid_to) if c.t_valid_to else None
            if c_from < new_dt and (c_to is None or c_to > new_dt):
                preds.append(c)
        return preds

    def evaluate_candidate(
        self,
        new_claim: ClaimRecord,
        old_claim: ClaimRecord,
        new_source: SourceRecord,
        nli_score: Any,
    ) -> tuple[RevisionAction, str, dict[str, Any], NLIScoreDetail]:
        """Pure rule evaluation (R1–R8) for a single candidate pair without mutating DB."""
        nli = _extract_nli_fields(nli_score)
        structural_clash = self._check_structural_clash(new_claim, old_claim)

        p_contra = nli["p_contra"]
        p_entail = nli["p_entail"]
        p_entail_rev = nli["rev_entail"]
        p_contra_eff = (
            max(p_contra, self.cfg.structural_clash_contra_floor)
            if structural_clash
            else p_contra
        )

        ctx_rel = classify_context_relation(new_claim.context_scope, old_claim.context_scope)
        time_rel = classify_time_relation(
            t_valid_new=new_claim.t_valid_from,
            t_valid_old=old_claim.t_valid_from,
            t_created_new=new_claim.t_created,
            t_created_old=old_claim.t_created,
            window_sec=self.cfg.contemporaneous_window_sec,
        )

        tau_new = new_source.reliability
        tau_old = self._max_source_tau_for_claim(old_claim.claim_id, fallback=0.5)
        auth_new = epistemic_authority(new_claim.confidence, tau_new, self.cfg)
        auth_old = epistemic_authority(old_claim.confidence, tau_old, self.cfg)
        delta_a = auth_new - auth_old

        nli_detail = NLIScoreDetail(
            target_claim_id=old_claim.claim_id,
            target_claim_text=old_claim.claim_text,
            p_contra_fwd=round(nli["fwd_contra"], 4),
            p_contra_rev=round(nli["rev_contra"], 4),
            p_contra=round(p_contra, 4),
            p_entail_fwd=round(nli["fwd_entail"], 4),
            p_entail_rev=round(p_entail_rev, 4),
            p_entail=round(p_entail, 4),
            structural_clash=structural_clash,
            p_contra_eff=round(p_contra_eff, 4),
        )

        same_subject = new_claim.subject_id == old_claim.subject_id
        same_predicate = new_claim.predicate.strip().lower() == old_claim.predicate.strip().lower()

        scores = {
            "p_contra": round(p_contra, 4),
            "p_contra_eff": round(p_contra_eff, 4),
            "p_entail": round(p_entail, 4),
            "p_entail_rev": round(p_entail_rev, 4),
            "structural_clash": structural_clash,
            "same_subject": same_subject,
            "same_predicate": same_predicate,
            "ctx_rel": ctx_rel.value,
            "time_rel": time_rel.value,
            "tau_new": round(tau_new, 4),
            "tau_old": round(tau_old, 4),
            "auth_new": round(auth_new, 4),
            "auth_old": round(auth_old, 4),
            "delta_A": round(delta_a, 4),
        }

        # Guard: unrelated entities or orthogonal predicates from vector/BM25 retrieval
        # must NEVER trigger MODIFY / REPLACE / REJECT / FLAG_CONFLICT / REINFORCE / BACKFILL
        if not same_subject or not same_predicate:
            return (
                RevisionAction.COEXIST,
                f"Orthogonal claim key ({new_claim.subject_name or new_claim.subject_id}.{new_claim.predicate} vs {old_claim.subject_name or old_claim.subject_id}.{old_claim.predicate}); no cross-entity/predicate revision.",
                scores,
                nli_detail,
            )

        # R1: Disjoint context scopes -> COEXIST
        if ctx_rel == ContextRelation.DISJOINT:
            return (
                RevisionAction.COEXIST,
                f"R1 COEXIST: disjoint context scopes ({new_claim.context_scope} vs {old_claim.context_scope}).",
                scores,
                nli_detail,
            )

        # R2: Strong entailment + low contradiction + identical scope -> REINFORCE
        same_exact_value = (
            new_claim.subject_id == old_claim.subject_id
            and new_claim.predicate == old_claim.predicate
            and _norm_object(new_claim.object_text) == _norm_object(old_claim.object_text)
        )
        if ctx_rel == ContextRelation.IDENTICAL and (
            (p_entail >= self.cfg.entail_reinforce_min and p_contra_eff < self.cfg.contra_reinforce_max)
            or (same_exact_value and p_contra_eff < self.cfg.contra_reinforce_max)
        ):
            return (
                RevisionAction.REINFORCE,
                f"R2 REINFORCE: corroborates existing claim (p_entail={p_entail:.2f}, p_contra_eff={p_contra_eff:.2f}).",
                scores,
                nli_detail,
            )

        # R3: Scope narrowing or value refinement -> MODIFY
        is_narrowing_modify = (
            ctx_rel == ContextRelation.NARROWING
            and p_contra_eff >= self.cfg.contra_modify_narrowing_min
        )
        is_value_refinement = (
            p_entail_rev >= self.cfg.entail_rev_modify_min
            and p_contra_eff < self.cfg.contra_modify_refine_max
            and len(new_claim.object_text.strip()) > len(old_claim.object_text.strip())
        )
        if is_narrowing_modify or is_value_refinement:
            return (
                RevisionAction.MODIFY,
                f"R3 MODIFY: refines or narrows existing claim (ctx_rel={ctx_rel.value}, p_entail_rev={p_entail_rev:.2f}).",
                scores,
                nli_detail,
            )

        # Contradiction branch (R4 – R7)
        if p_contra_eff >= self.cfg.contra_threshold:
            # R4: Hansson Non-Prioritized Rejection of low-trust rumors
            if tau_new < self.cfg.rumor_trust_max and delta_a <= self.cfg.rumor_authority_margin_max:
                return (
                    RevisionAction.REJECT,
                    (
                        f"R4 REJECT (Hansson Quarantine): low-trust source "
                        f"(tau={tau_new:.2f} < {self.cfg.rumor_trust_max}, ΔA={delta_a:+.2f} <= {self.cfg.rumor_authority_margin_max})."
                    ),
                    scores,
                    nli_detail,
                )

            # R5: Out-of-order delayed past event -> HISTORICAL_BACKFILL
            if time_rel == TimeRelation.HISTORICAL_BACKFILL:
                return (
                    RevisionAction.HISTORICAL_BACKFILL,
                    (
                        f"R5 HISTORICAL_BACKFILL: incoming event ({new_claim.t_valid_from}) predates "
                        f"active claim ({old_claim.t_valid_from}); inserted as closed historical record."
                    ),
                    scores,
                    nli_detail,
                )

            # R6: Temporal supersession or higher-authority contemporaneous override -> REPLACE
            if (
                time_rel == TimeRelation.STRICTLY_NEWER
                and delta_a >= self.cfg.replace_newer_margin_min
            ) or (
                time_rel == TimeRelation.CONTEMPORANEOUS
                and delta_a >= self.cfg.replace_contemp_margin_min
            ):
                return (
                    RevisionAction.REPLACE,
                    (
                        f"R6 REPLACE: supersedes prior claim ({time_rel.value}, "
                        f"ΔA={delta_a:+.2f}, p_contra_eff={p_contra_eff:.2f})."
                    ),
                    scores,
                    nli_detail,
                )

            # R7: Comparable-authority contemporaneous clash or lower-trust newer clash -> FLAG_CONFLICT
            if (
                time_rel == TimeRelation.CONTEMPORANEOUS
                and abs(delta_a) < self.cfg.conflict_contemp_margin_abs_max
            ) or (
                time_rel == TimeRelation.STRICTLY_NEWER
                and self.cfg.conflict_newer_margin_min < delta_a < self.cfg.conflict_newer_margin_max
            ):
                return (
                    RevisionAction.FLAG_CONFLICT,
                    (
                        f"R7 FLAG_CONFLICT: unresolved contradiction between comparable sources "
                        f"({time_rel.value}, ΔA={delta_a:+.2f}, p_contra_eff={p_contra_eff:.2f})."
                    ),
                    scores,
                    nli_detail,
                )

            # Unconditional fallback: no high-contradiction pair may fall through to COEXIST
            return (
                RevisionAction.FLAG_CONFLICT,
                f"R7 FLAG_CONFLICT: lower-authority contradiction flagged for review ({time_rel.value}, ΔA={delta_a:+.2f}, p_contra_eff={p_contra_eff:.2f}).",
                scores,
                nli_detail,
            )

        # R8: Neutral / multi-valued non-conflicting -> COEXIST
        return (
            RevisionAction.COEXIST,
            f"R8 COEXIST: non-conflicting claim (p_contra_eff={p_contra_eff:.2f}, cardinality={new_claim.predicate_cardinality.value}).",
            scores,
            nli_detail,
        )

    def revise_claim(
        self,
        new_claim: ClaimRecord,
        new_embedding: Any,
        new_source: SourceRecord,
        raw_excerpt: str,
        doc_ref: Optional[str],
        extraction_conf: float,
        candidates: list[ClaimRecord],
        nli_scores: list[Any],
    ) -> tuple[ClaimRecord, RevisionDecisionResult, list[NLIScoreDetail], list[str]]:
        """Execute full Hansson R0–R8 belief revision and persist all state mutations.

        Returns:
            (persisted_claim, decision_result, nli_details, superseded_claim_ids)
        """
        now = utc_now_iso()
        nli_details: list[NLIScoreDetail] = []
        superseded_ids: list[str] = []

        # R0: No candidates -> ASSERT directly
        if not candidates:
            new_claim.status = ClaimStatus.ACTIVE
            self.db.insert_claim(new_claim, embedding=new_embedding)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )
            scores = {
                "p_contra": 0.0,
                "p_contra_eff": 0.0,
                "p_entail": 0.0,
                "structural_clash": False,
                "ctx_rel": "NONE",
                "time_rel": "NEW",
                "delta_A": 0.0,
            }
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=None,
                action=RevisionAction.ASSERT,
                scores=scores,
            )
            decision = RevisionDecisionResult(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=None,
                action=RevisionAction.ASSERT,
                reason="R0 ASSERT: no overlapping candidate claims found.",
                scores=scores,
            )
            return new_claim, decision, nli_details, superseded_ids

        # Evaluate all candidates
        evaluated: list[tuple[ClaimRecord, RevisionAction, str, dict[str, Any], NLIScoreDetail]] = []
        for idx, old_claim in enumerate(candidates):
            score_obj = nli_scores[idx] if idx < len(nli_scores) else None
            action, reason, scores, detail = self.evaluate_candidate(
                new_claim=new_claim,
                old_claim=old_claim,
                new_source=new_source,
                nli_score=score_obj,
            )
            nli_details.append(detail)
            evaluated.append((old_claim, action, reason, scores, detail))

        # Partition candidates:
        # 1. Relevant non-disjoint candidates (same subject+predicate, OR non-neutral NLI relation)
        # 2. Same-key DISJOINT candidates (true R1 COEXIST, e.g. prod vs staging, eu-west-1 vs us-east-1)
        def _is_same_key(old_c: ClaimRecord) -> bool:
            return old_c.subject_id == new_claim.subject_id and old_c.predicate == new_claim.predicate

        non_disjoint = [
            item
            for item in evaluated
            if item[3].get("ctx_rel") != ContextRelation.DISJOINT.value
            and (
                _is_same_key(item[0])
                or item[1] != RevisionAction.COEXIST
            )
        ]

        if not non_disjoint:
            # Check if we have a same-key DISJOINT candidate -> true R1 COEXIST
            same_key_disjoint = [
                item
                for item in evaluated
                if item[3].get("ctx_rel") == ContextRelation.DISJOINT.value
                and _is_same_key(item[0])
            ]
            if same_key_disjoint:
                best_old, action, reason, scores, _ = same_key_disjoint[0]
                target_id_out: Optional[str] = best_old.claim_id
                action_out = RevisionAction.COEXIST
            else:
                # Only unrelated neutral lexical candidates -> R0 ASSERT
                best_old, _, _, scores, _ = evaluated[0]
                target_id_out = None
                action_out = RevisionAction.ASSERT
                reason = "R0 ASSERT: no overlapping candidate for this (subject, predicate)."

            new_claim.status = ClaimStatus.ACTIVE
            self.db.insert_claim(new_claim, embedding=new_embedding)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=target_id_out,
                action=action_out,
                scores=scores,
            )
            decision = RevisionDecisionResult(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=target_id_out,
                action=action_out,
                reason=reason,
                scores=scores,
            )
            return new_claim, decision, nli_details, superseded_ids

        # Select primary non-disjoint candidate by rule priority & score strength
        action_priority = {
            RevisionAction.REJECT: 6,
            RevisionAction.HISTORICAL_BACKFILL: 5,
            RevisionAction.REPLACE: 4,
            RevisionAction.FLAG_CONFLICT: 3,
            RevisionAction.MODIFY: 2,
            RevisionAction.REINFORCE: 1,
            RevisionAction.COEXIST: 0,
        }
        non_disjoint.sort(
            key=lambda item: (
                action_priority.get(item[1], 0),
                item[3].get("p_contra_eff", 0.0),
                item[3].get("p_entail", 0.0),
            ),
            reverse=True,
        )
        primary_old, action, reason, scores, primary_detail = non_disjoint[0]
        conflict_id: Optional[str] = None

        # Execute state mutation for chosen RevisionAction
        if action == RevisionAction.REINFORCE:
            # Guard against same-source duplicate corroboration spam
            existing_provs = self.db.get_provenance_for_claim(primary_old.claim_id)
            same_source_exists = any(
                p.source_id == new_source.source_id and p.stance == Stance.SUPPORTS
                for p in existing_provs
            )
            if not same_source_exists:
                fused = cumulative_fuse(
                    current_r=primary_old.pos_evidence,
                    current_s=primary_old.neg_evidence,
                    tau_new=new_source.reliability,
                    extraction_conf_new=extraction_conf,
                    cfg=self.cfg,
                )
                self.db.update_claim_fields(
                    primary_old.claim_id,
                    pos_evidence=fused.pos_evidence,
                    neg_evidence=fused.neg_evidence,
                    belief=fused.belief,
                    disbelief=fused.disbelief,
                    uncertainty=fused.uncertainty,
                    confidence=fused.confidence,
                )
                primary_old.pos_evidence = fused.pos_evidence
                primary_old.neg_evidence = fused.neg_evidence
                primary_old.belief = fused.belief
                primary_old.disbelief = fused.disbelief
                primary_old.uncertainty = fused.uncertainty
                primary_old.confidence = fused.confidence

            self._insert_provenance(
                claim_id=primary_old.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )
            self._log_audit(
                incoming_claim_id=primary_old.claim_id,
                target_claim_id=primary_old.claim_id,
                action=RevisionAction.REINFORCE,
                scores=scores,
            )
            decision = RevisionDecisionResult(
                incoming_claim_id=primary_old.claim_id,
                target_claim_id=primary_old.claim_id,
                action=RevisionAction.REINFORCE,
                reason=reason,
                scores=scores,
            )
            return primary_old, decision, nli_details, superseded_ids

        elif action == RevisionAction.MODIFY:
            new_claim.status = ClaimStatus.ACTIVE
            self.db.insert_claim(new_claim, embedding=new_embedding)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )
            if scores.get("ctx_rel") == ContextRelation.IDENTICAL.value:
                self.db.update_claim_fields(
                    primary_old.claim_id,
                    status=ClaimStatus.MODIFIED,
                    t_valid_to=new_claim.t_valid_from,
                    t_expired=new_claim.t_created,
                    superseded_by=new_claim.claim_id,
                )
                superseded_ids.append(primary_old.claim_id)
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=primary_old.claim_id,
                action=RevisionAction.MODIFY,
                scores=scores,
            )

        elif action == RevisionAction.REJECT:
            # Hansson Non-Prioritized Rejection: quarantine incoming rumor, keep old ACTIVE
            new_claim.status = ClaimStatus.QUARANTINED
            new_claim.t_expired = new_claim.t_created
            self.db.insert_claim(new_claim, embedding=new_embedding)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.CONTRADICTS,
            )
            conflict_id = f"conf_{uuid.uuid4().hex[:10]}"
            self.db.insert_conflict(
                ConflictRecord(
                    conflict_id=conflict_id,
                    claim_a_id=primary_old.claim_id,
                    claim_b_id=new_claim.claim_id,
                    nli_contra=primary_detail.p_contra_eff,
                    structural_clash=1 if primary_detail.structural_clash else 0,
                    resolution_action=RevisionAction.REJECT.value,
                    resolution_reason=reason,
                    resolved_at=now,
                    is_resolved=True,
                )
            )
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=primary_old.claim_id,
                action=RevisionAction.REJECT,
                scores=scores,
            )

        elif action == RevisionAction.HISTORICAL_BACKFILL:
            successor = self._find_backfill_successor(new_claim, primary_old)
            new_claim.status = ClaimStatus.SUPERSEDED
            new_claim.t_valid_to = successor.t_valid_from
            new_claim.superseded_by = successor.claim_id
            self.db.insert_claim(new_claim, embedding=new_embedding)
            for pred_claim in self._find_backfill_predecessors(new_claim):
                update_kwargs: dict[str, Any] = {
                    "t_valid_to": new_claim.t_valid_from,
                    "superseded_by": new_claim.claim_id,
                }
                if pred_claim.status == ClaimStatus.ACTIVE:
                    update_kwargs["status"] = ClaimStatus.SUPERSEDED
                self.db.update_claim_fields(pred_claim.claim_id, **update_kwargs)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )
            conflict_id = f"conf_{uuid.uuid4().hex[:10]}"
            self.db.insert_conflict(
                ConflictRecord(
                    conflict_id=conflict_id,
                    claim_a_id=successor.claim_id,
                    claim_b_id=new_claim.claim_id,
                    nli_contra=primary_detail.p_contra_eff,
                    structural_clash=1 if primary_detail.structural_clash else 0,
                    resolution_action=RevisionAction.HISTORICAL_BACKFILL.value,
                    resolution_reason=reason,
                    resolved_at=now,
                    is_resolved=True,
                )
            )
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=successor.claim_id,
                action=RevisionAction.HISTORICAL_BACKFILL,
                scores=scores,
            )

        elif action == RevisionAction.REPLACE:
            # Insert new_claim FIRST to satisfy claims.superseded_by foreign key
            new_claim.status = ClaimStatus.ACTIVE
            self.db.insert_claim(new_claim, embedding=new_embedding)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )

            # Supersede primary_old AND any other non-disjoint contradicting/conflicted claims
            targets_to_supersede: dict[str, ClaimRecord] = {primary_old.claim_id: primary_old}
            for cand_old, cand_act, _, _, _ in non_disjoint:
                if cand_act == RevisionAction.REPLACE or cand_old.status == ClaimStatus.CONFLICTED:
                    targets_to_supersede[cand_old.claim_id] = cand_old

            # Also check if primary_old (or any target) had unresolved conflict partners in DB
            for tid in list(targets_to_supersede.keys()):
                for conf in self.db.get_conflicts_for_claim(tid):
                    if not conf.is_resolved:
                        partner_id = conf.claim_b_id if conf.claim_a_id == tid else conf.claim_a_id
                        if partner_id not in targets_to_supersede:
                            partner = self.db.get_claim(partner_id)
                            if partner and partner.status == ClaimStatus.CONFLICTED:
                                targets_to_supersede[partner_id] = partner
                        self._mark_conflict_resolved(
                            conf.conflict_id,
                            now,
                            f"Resolved by superseding claim {new_claim.claim_id} ({new_source.name}).",
                        )

            for tid, old_c in targets_to_supersede.items():
                self.db.update_claim_fields(
                    tid,
                    status=ClaimStatus.SUPERSEDED,
                    t_valid_to=new_claim.t_valid_from,
                    t_expired=new_claim.t_created,
                    superseded_by=new_claim.claim_id,
                    cascade_warning=None,
                )
                superseded_ids.append(tid)

            conflict_id = f"conf_{uuid.uuid4().hex[:10]}"
            self.db.insert_conflict(
                ConflictRecord(
                    conflict_id=conflict_id,
                    claim_a_id=primary_old.claim_id,
                    claim_b_id=new_claim.claim_id,
                    nli_contra=primary_detail.p_contra_eff,
                    structural_clash=1 if primary_detail.structural_clash else 0,
                    resolution_action=RevisionAction.REPLACE.value,
                    resolution_reason=reason,
                    resolved_at=now,
                    is_resolved=True,
                )
            )
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=primary_old.claim_id,
                action=RevisionAction.REPLACE,
                scores=scores,
            )

        elif action == RevisionAction.FLAG_CONFLICT:
            # Apply mutual disbelief penalty to both incoming and existing claims
            new_op = compute_opinion(
                pos_evidence=new_claim.pos_evidence,
                neg_evidence=new_claim.neg_evidence + self.cfg.conflict_mutual_disbelief,
                base_rate=self.cfg.sl_base_rate,
                prior_weight=self.cfg.sl_prior_weight,
            )
            new_claim.pos_evidence = new_op.pos_evidence
            new_claim.neg_evidence = new_op.neg_evidence
            new_claim.belief = new_op.belief
            new_claim.disbelief = new_op.disbelief
            new_claim.uncertainty = new_op.uncertainty
            new_claim.confidence = new_op.confidence
            new_claim.status = ClaimStatus.CONFLICTED
            self.db.insert_claim(new_claim, embedding=new_embedding)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )

            old_op = compute_opinion(
                pos_evidence=primary_old.pos_evidence,
                neg_evidence=primary_old.neg_evidence + self.cfg.conflict_mutual_disbelief,
                base_rate=self.cfg.sl_base_rate,
                prior_weight=self.cfg.sl_prior_weight,
            )
            self.db.update_claim_fields(
                primary_old.claim_id,
                status=ClaimStatus.CONFLICTED,
                pos_evidence=old_op.pos_evidence,
                neg_evidence=old_op.neg_evidence,
                belief=old_op.belief,
                disbelief=old_op.disbelief,
                uncertainty=old_op.uncertainty,
                confidence=old_op.confidence,
            )

            conflict_id = f"conf_{uuid.uuid4().hex[:10]}"
            self.db.insert_conflict(
                ConflictRecord(
                    conflict_id=conflict_id,
                    claim_a_id=primary_old.claim_id,
                    claim_b_id=new_claim.claim_id,
                    nli_contra=primary_detail.p_contra_eff,
                    structural_clash=1 if primary_detail.structural_clash else 0,
                    resolution_action=RevisionAction.FLAG_CONFLICT.value,
                    resolution_reason=reason,
                    resolved_at=None,
                    is_resolved=False,
                )
            )
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=primary_old.claim_id,
                action=RevisionAction.FLAG_CONFLICT,
                scores=scores,
            )

        else:
            # R8: Distinguish true COEXIST (same subject+predicate, e.g. MULTI_VALUED)
            # from R0 ASSERT (unrelated lexical/BM25 candidate on a different subject or predicate)
            same_key = (
                primary_old.subject_id == new_claim.subject_id
                and primary_old.predicate == new_claim.predicate
            )
            if not same_key:
                action = RevisionAction.ASSERT
                reason = "R0 ASSERT: no overlapping candidate for this (subject, predicate)."
                target_id_for_audit: Optional[str] = None
            else:
                target_id_for_audit = primary_old.claim_id

            new_claim.status = ClaimStatus.ACTIVE
            self.db.insert_claim(new_claim, embedding=new_embedding)
            self._insert_provenance(
                claim_id=new_claim.claim_id,
                source_id=new_source.source_id,
                raw_excerpt=raw_excerpt,
                doc_ref=doc_ref,
                ingested_at=new_claim.t_created,
                extraction_conf=extraction_conf,
                stance=Stance.SUPPORTS,
            )
            self._log_audit(
                incoming_claim_id=new_claim.claim_id,
                target_claim_id=target_id_for_audit,
                action=action,
                scores=scores,
            )

        decision = RevisionDecisionResult(
            incoming_claim_id=new_claim.claim_id,
            target_claim_id=None if action == RevisionAction.ASSERT else primary_old.claim_id,
            action=action,
            reason=reason,
            scores=scores,
            conflict_id=conflict_id,
        )
        return new_claim, decision, nli_details, superseded_ids

    def _insert_provenance(
        self,
        claim_id: str,
        source_id: str,
        raw_excerpt: str,
        doc_ref: Optional[str],
        ingested_at: str,
        extraction_conf: float,
        stance: Stance,
    ) -> ProvenanceRecord:
        prov = ProvenanceRecord(
            prov_id=f"prov_{uuid.uuid4().hex[:10]}",
            claim_id=claim_id,
            source_id=source_id,
            raw_excerpt=raw_excerpt,
            doc_ref=doc_ref,
            ingested_at=ingested_at,
            extraction_conf=extraction_conf,
            stance=stance,
        )
        return self.db.insert_provenance(prov)

    def _log_audit(
        self,
        incoming_claim_id: str,
        target_claim_id: Optional[str],
        action: RevisionAction,
        scores: dict[str, Any],
        cascade_ids: Optional[list[str]] = None,
    ) -> RevisionAuditRecord:
        audit = RevisionAuditRecord(
            audit_id=f"aud_{uuid.uuid4().hex[:10]}",
            timestamp=utc_now_iso(),
            incoming_claim_id=incoming_claim_id,
            target_claim_id=target_claim_id,
            action=action,
            scores=scores,
            cascade_ids=cascade_ids or [],
        )
        return self.db.insert_revision_audit(audit)

    def _mark_conflict_resolved(self, conflict_id: str, resolved_at: str, reason: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE conflicts
                SET is_resolved = 1, resolved_at = ?, resolution_reason = ?
                WHERE conflict_id = ?
                """,
                (resolved_at, reason, conflict_id),
            )

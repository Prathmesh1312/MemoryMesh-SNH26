"""ATMS Bounded-BFS Dependency Cascade Engine (NetworkX DiGraph + Version Constraint Evaluator)."""

from __future__ import annotations

import json
import re
import uuid
from collections import deque
from typing import Any, Optional

import networkx as nx

from app.config import RevisionConfig, revision_config
from app.db import Database, utc_now_iso
from app.engine.revision import compute_opinion
from app.models import ClaimStatus, DependencyRecord, DepType, Stance

# =============================================================================
# Lightweight Version / Constraint Evaluator
# =============================================================================

_COND_PATTERN = re.compile(
    r"(?:[a-zA-Z0-9_\-\s]*?)\s*(<=|>=|==|!=|<|>)\s*v?(\d+(?:\.\d+)*)",
    re.IGNORECASE,
)
_DOTTED_VER_PATTERN = re.compile(r"v?(\d+(?:\.\d+)+)", re.IGNORECASE)
_INT_VER_PATTERN = re.compile(r"\bv?(\d+)\b", re.IGNORECASE)


def _parse_version_tuple(ver_str: str) -> tuple[int, ...]:
    parts = [int(p) for p in ver_str.split(".") if p.isdigit()]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def evaluate_condition(condition_expr: Optional[str], new_object_text: Optional[str]) -> bool:
    """Evaluate whether a dependency condition is STILL SATISFIED by `new_object_text`.

    Returns:
        True  -> condition is satisfied (prune cascade branch — minimal change).
        False -> condition is violated or unconditional (propagate CASCADE_IMPACTED).
    """
    if not condition_expr or not condition_expr.strip():
        return False
    if not new_object_text or not new_object_text.strip():
        return False

    cond_match = _COND_PATTERN.search(condition_expr.strip())
    if not cond_match:
        return False

    op = cond_match.group(1)
    target_ver = _parse_version_tuple(cond_match.group(2))

    # Extract version from new_object_text (prefer dotted versions like "3.11" over bare integers like "server-2")
    text_clean = new_object_text.strip()
    ver_match = _DOTTED_VER_PATTERN.search(text_clean) or _INT_VER_PATTERN.search(text_clean)
    if not ver_match:
        return False
    actual_ver = _parse_version_tuple(ver_match.group(1))

    if op == "<=":
        return actual_ver <= target_ver
    if op == "<":
        return actual_ver < target_ver
    if op == ">=":
        return actual_ver >= target_ver
    if op == ">":
        return actual_ver > target_ver
    if op == "==":
        return actual_ver == target_ver
    if op == "!=":
        return actual_ver != target_ver
    return False


# =============================================================================
# DependencyCascadeEngine (NetworkX DiGraph + Bounded BFS + Auto-Reconciliation)
# =============================================================================


class DependencyCascadeEngine:
    """Maintains the ATMS dependency DAG and propagates / clears downstream invalidations."""

    def __init__(self, db: Database, cfg: RevisionConfig = revision_config) -> None:
        self.db = db
        self.cfg = cfg
        self.graph: nx.DiGraph = nx.DiGraph()
        self.rebuild_graph()

    def rebuild_graph(self) -> None:
        """Rebuild the in-memory NetworkX DiGraph from SQLite `dependencies`."""
        self.graph.clear()
        for dep in self.db.list_dependencies():
            self.graph.add_edge(
                dep.upstream_claim_id,
                dep.downstream_claim_id,
                dep_id=dep.dep_id,
                dep_type=dep.dep_type.value,
                condition_expr=dep.condition_expr,
                strength=dep.strength,
            )

    def add_dependency(
        self,
        upstream_claim_id: str,
        downstream_claim_id: str,
        dep_type: DepType | str = DepType.DEPENDS_ON,
        condition_expr: Optional[str] = None,
        strength: float = 1.0,
    ) -> DependencyRecord:
        """Persist a dependency edge and add it to the in-memory NetworkX DiGraph."""
        if upstream_claim_id == downstream_claim_id:
            raise ValueError("Self-referential dependency edge is not allowed.")
        dt = dep_type if isinstance(dep_type, DepType) else DepType(str(dep_type))
        # Avoid duplicate identical edges
        if self.graph.has_edge(upstream_claim_id, downstream_claim_id):
            existing = self.graph.edges[upstream_claim_id, downstream_claim_id]
            return DependencyRecord(
                dep_id=existing["dep_id"],
                upstream_claim_id=upstream_claim_id,
                downstream_claim_id=downstream_claim_id,
                dep_type=DepType(existing["dep_type"]),
                condition_expr=existing.get("condition_expr"),
                strength=float(existing.get("strength", 1.0)),
                created_at=utc_now_iso(),
            )

        dep = DependencyRecord(
            dep_id=f"dep_{uuid.uuid4().hex[:10]}",
            upstream_claim_id=upstream_claim_id,
            downstream_claim_id=downstream_claim_id,
            dep_type=dt,
            condition_expr=condition_expr,
            strength=float(strength),
            created_at=utc_now_iso(),
        )
        self.db.insert_dependency(dep)
        self.graph.add_edge(
            upstream_claim_id,
            downstream_claim_id,
            dep_id=dep.dep_id,
            dep_type=dep.dep_type.value,
            condition_expr=dep.condition_expr,
            strength=dep.strength,
        )
        return dep

    def reanchor_dependencies(
        self,
        old_claim_id: str,
        new_claim_id: str,
        new_object_text: Optional[str] = None,
        only_satisfied: bool = False,
    ) -> list[DependencyRecord]:
        """Copy outgoing dependency edges from a superseded claim to its replacement claim.

        When `E01 (Python 3.10)` is replaced by `E09 (Python 3.11)`, surviving dependencies
        (like `E03: billing-worker requires Python <= 3.11`) must be re-anchored to `E09`
        so future upgrades (`E13: Python 3.12`) properly detect and cascade to `E03` and `E04`.
        """
        if old_claim_id not in self.graph:
            return []
        created: list[DependencyRecord] = []
        for _, downstream_id, data in list(self.graph.out_edges(old_claim_id, data=True)):
            if downstream_id == new_claim_id:
                continue
            downstream_claim = self.db.get_claim(downstream_id)
            if not downstream_claim or downstream_claim.status in (
                ClaimStatus.SUPERSEDED,
                ClaimStatus.MODIFIED,
                ClaimStatus.QUARANTINED,
            ):
                continue
            cond = data.get("condition_expr")
            if only_satisfied and cond and not evaluate_condition(cond, new_object_text):
                continue
            rec = self.add_dependency(
                upstream_claim_id=new_claim_id,
                downstream_claim_id=downstream_id,
                dep_type=data.get("dep_type", DepType.DEPENDS_ON.value),
                condition_expr=cond,
                strength=float(data.get("strength", 1.0)),
            )
            created.append(rec)
        return created

    def propagate_invalidation(
        self,
        changed_claim_id: str,
        reason: str,
        new_object_text: Optional[str] = None,
        max_depth: Optional[int] = None,
        incoming_claim_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Run bounded BFS from `changed_claim_id`, flagging violated downstream claims as CASCADE_IMPACTED."""
        limit = max_depth if max_depth is not None else self.cfg.cascade_max_depth
        if changed_claim_id not in self.graph:
            return []

        impacted: list[dict[str, Any]] = []
        visited: set[str] = {changed_claim_id}
        queue: deque[tuple[str, int, list[str]]] = deque([(changed_claim_id, 1, [changed_claim_id])])

        while queue:
            u_id, depth, path = queue.popleft()
            if depth > limit:
                continue

            for _, v_id, edge_data in list(self.graph.out_edges(u_id, data=True)):
                if v_id in visited:
                    continue

                v_claim = self.db.get_claim(v_id)
                if not v_claim:
                    continue
                if v_claim.status in (
                    ClaimStatus.SUPERSEDED,
                    ClaimStatus.MODIFIED,
                    ClaimStatus.QUARANTINED,
                ):
                    continue

                dep_type = edge_data.get("dep_type", DepType.DEPENDS_ON.value)
                cond_expr = edge_data.get("condition_expr")
                strength = float(edge_data.get("strength", 1.0))

                # Depth 1 conditional pruning: if condition is still satisfied by the new value, prune!
                if depth == 1 and cond_expr and new_object_text is not None:
                    if evaluate_condition(cond_expr, new_object_text):
                        continue

                # Also skip unconditional DEPLOYED_ON when depth == 1 and a non-breaking upgrade occurred
                # (only propagate DEPLOYED_ON if it had no condition AND there's no satisfied constraint,
                # or if the caller explicitly triggered invalidation). Wait: in E09 (3.10 -> 3.11),
                # E02 is `billing-worker DEPLOYED_ON server-a` (no condition), while E03 has `python <= 3.11`.
                # Should E09 trigger cascade on E02? NO! Blueprint says:
                # "E09: REPLACE E01 (3.11 satisfies <=3.11 -> no cascade)"
                # "E13: REPLACE E09 + CASCADE_IMPACTED on E03 (billing-worker) -> 2-hop E04 (invoice-cron)"
                # So for `DEPLOYED_ON` without a condition_expr, only propagate if a sibling REQUIRES
                # constraint on the same upstream claim was violated OR if the upstream is CONFLICTED.
                if (
                    depth == 1
                    and dep_type == DepType.DEPLOYED_ON.value
                    and not cond_expr
                    and new_object_text is not None
                ):
                    # Check if any sibling REQUIRES constraint on u_id was violated
                    has_violated_constraint = False
                    has_any_constraint = False
                    for _, sib_id, sib_data in self.graph.out_edges(u_id, data=True):
                        sib_cond = sib_data.get("condition_expr")
                        if sib_cond:
                            has_any_constraint = True
                            if not evaluate_condition(sib_cond, new_object_text):
                                has_violated_constraint = True
                    if has_any_constraint and not has_violated_constraint:
                        continue

                visited.add(v_id)
                next_path = path + [v_id]

                # Add disbelief decay penalty and recompute Subjective Logic opinion
                disbelief_delta = (
                    self.cfg.cascade_disbelief_base
                    * strength
                    * (self.cfg.cascade_decay ** (depth - 1))
                )
                updated_op = compute_opinion(
                    pos_evidence=v_claim.pos_evidence,
                    neg_evidence=v_claim.neg_evidence + disbelief_delta,
                    base_rate=v_claim.base_rate,
                    prior_weight=self.cfg.sl_prior_weight,
                )

                cond_note = f" [constraint violated: {cond_expr}]" if cond_expr else ""
                warning_text = (
                    f"Cascade impact (hop {depth}, {dep_type}){cond_note}: {reason}"
                )

                self.db.update_claim_fields(
                    v_id,
                    status=ClaimStatus.CASCADE_IMPACTED,
                    cascade_warning=warning_text,
                    pos_evidence=updated_op.pos_evidence,
                    neg_evidence=updated_op.neg_evidence,
                    belief=updated_op.belief,
                    disbelief=updated_op.disbelief,
                    uncertainty=updated_op.uncertainty,
                    confidence=updated_op.confidence,
                )

                impacted.append(
                    {
                        "claim_id": v_id,
                        "subject_name": v_claim.subject_name,
                        "predicate": v_claim.predicate,
                        "object_text": v_claim.object_text,
                        "claim_text": v_claim.claim_text,
                        "depth": depth,
                        "dep_type": dep_type,
                        "condition_expr": cond_expr,
                        "warning": warning_text,
                        "path": next_path,
                    }
                )
                queue.append((v_id, depth + 1, next_path))

        # Attach cascade_ids to the latest revision_audit entry for incoming_claim_id if present
        if impacted and incoming_claim_id:
            impacted_ids = [item["claim_id"] for item in impacted]
            self._update_latest_audit_cascades(incoming_claim_id, impacted_ids)

        return impacted

    def clear_resolved_cascades(
        self,
        upgraded_claim_id: str,
        replaced_claim_id: Optional[str] = None,
    ) -> list[str]:
        """Clear CASCADE_IMPACTED back to ACTIVE on downstream claims once their upstream fix arrives.

        Example: When E15 (`billing-worker` migrated to `py-modern-sdk (Python 3.12)`) replaces E03,
        re-anchor E03's downstream edge (`E04: invoice-cron DEPENDS_ON billing-worker`) to E15,
        and restore `E04` (and any other resolved downstream claims) back to ACTIVE.
        """
        if replaced_claim_id:
            self.reanchor_dependencies(
                old_claim_id=replaced_claim_id,
                new_claim_id=upgraded_claim_id,
                only_satisfied=False,
            )

        cleared_ids: list[str] = []
        cleared_set: set[str] = set()
        seeds = [upgraded_claim_id]
        if replaced_claim_id and replaced_claim_id != upgraded_claim_id:
            seeds.append(replaced_claim_id)

        seed_set: set[str] = set(seeds)
        queue: deque[str] = deque(seeds)

        while queue:
            u_id = queue.popleft()
            if u_id not in self.graph:
                continue

            for _, v_id in list(self.graph.out_edges(u_id)):
                if v_id in cleared_set or v_id in seed_set:
                    continue

                v_claim = self.db.get_claim(v_id)
                if not v_claim:
                    continue

                if v_claim.status == ClaimStatus.CASCADE_IMPACTED:
                    # Check whether all current non-superseded upstream dependencies of v_id are healthy
                    if self._all_active_upstreams_healthy(v_id):
                        # Restore baseline disbelief cleanly by recomputing from original provenance
                        restored_op = self._recompute_clean_opinion(v_claim.claim_id, v_claim)
                        self.db.update_claim_fields(
                            v_id,
                            status=ClaimStatus.ACTIVE,
                            cascade_warning=None,
                            pos_evidence=restored_op.pos_evidence,
                            neg_evidence=restored_op.neg_evidence,
                            belief=restored_op.belief,
                            disbelief=restored_op.disbelief,
                            uncertainty=restored_op.uncertainty,
                            confidence=restored_op.confidence,
                        )
                        cleared_set.add(v_id)
                        cleared_ids.append(v_id)
                        queue.append(v_id)

        return cleared_ids

    def _all_active_upstreams_healthy(self, claim_id: str) -> bool:
        if claim_id not in self.graph:
            return True
        for u_id in self.graph.predecessors(claim_id):
            u_claim = self.db.get_claim(u_id)
            if not u_claim:
                continue
            # Ignore already-superseded historical upstream nodes
            if u_claim.status in (ClaimStatus.SUPERSEDED, ClaimStatus.MODIFIED, ClaimStatus.QUARANTINED):
                continue
            if u_claim.status in (ClaimStatus.CONFLICTED, ClaimStatus.CASCADE_IMPACTED):
                return False
            # Also verify any conditional constraint on the active upstream edge is satisfied
            edge_data = self.graph.edges[u_id, claim_id]
            cond_expr = edge_data.get("condition_expr")
            if cond_expr and not evaluate_condition(cond_expr, u_claim.object_text):
                return False
        return True

    def _recompute_clean_opinion(self, claim_id: str, fallback_claim: Any) -> Any:
        provs = self.db.get_provenance_for_claim(claim_id)
        supporting_by_source: dict[str, Any] = {}
        for p in provs:
            if p.stance != Stance.SUPPORTS:
                continue
            if p.source_id not in supporting_by_source:
                supporting_by_source[p.source_id] = p

        if not supporting_by_source:
            return compute_opinion(
                pos_evidence=fallback_claim.pos_evidence,
                neg_evidence=max(0.0, fallback_claim.neg_evidence - self.cfg.cascade_disbelief_base),
                base_rate=self.cfg.sl_base_rate,
                prior_weight=self.cfg.sl_prior_weight,
            )
        total_r = 0.0
        total_s = 0.0
        for p in supporting_by_source.values():
            tau = p.source_reliability if p.source_reliability is not None else 0.5
            e_c = p.extraction_conf
            total_r += tau * e_c * self.cfg.sl_unit_evidence
            total_s += (1.0 - tau) * e_c * self.cfg.sl_unit_evidence
        return compute_opinion(
            pos_evidence=total_r,
            neg_evidence=total_s,
            base_rate=self.cfg.sl_base_rate,
            prior_weight=self.cfg.sl_prior_weight,
        )

    def _update_latest_audit_cascades(self, incoming_claim_id: str, cascade_ids: list[str]) -> None:
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT audit_id FROM revision_audit
                WHERE incoming_claim_id = ?
                ORDER BY timestamp DESC LIMIT 1
                """,
                (incoming_claim_id,),
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE revision_audit SET cascade_ids_json = ? WHERE audit_id = ?",
                    (json.dumps(cascade_ids), row["audit_id"]),
                )

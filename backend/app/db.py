"""SQLite WAL database layer for MemoryMesh (9 canonical tables + indexes + CRUD helpers)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterator, Optional

import numpy as np

from app.config import SOURCE_TIER_PRIORS, settings
from app.models import (
    ClaimRecord,
    ClaimStatus,
    ConflictRecord,
    DependencyRecord,
    DepType,
    EntityRecord,
    PredicateCardinality,
    ProvenanceRecord,
    RevisionAction,
    RevisionAuditRecord,
    SourceRecord,
    SourceTier,
    Stance,
    TelemetryEventRecord,
)

# =============================================================================
# Canonical SQLite DDL (9 Tables + 6 Indexes — matches MEMORYMESH_BLUEPRINT.md)
# =============================================================================

SCHEMA_DDL = """
-- 1. Canonical Entities
CREATE TABLE IF NOT EXISTS entities (
    entity_id       TEXT PRIMARY KEY,
    canonical_name  TEXT NOT NULL UNIQUE,
    entity_type     TEXT NOT NULL,
    embedding       BLOB,
    created_at      TEXT NOT NULL
);

-- 2. Indexed Entity Aliases (O(1) lookup for anti-fragmentation canonicalization)
CREATE TABLE IF NOT EXISTS entity_aliases (
    alias_norm      TEXT PRIMARY KEY,
    raw_alias       TEXT NOT NULL,
    entity_id       TEXT NOT NULL REFERENCES entities(entity_id) ON DELETE CASCADE,
    created_at      TEXT NOT NULL
);

-- 3. Sources & Beta Trust Priors
CREATE TABLE IF NOT EXISTS sources (
    source_id       TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    source_tier     TEXT NOT NULL CHECK (source_tier IN (
                        'VERIFIED_SYSTEM','AUTHORITATIVE_DOC','HUMAN_EXPERT','USER_CHAT','UNVERIFIED_RUMOR'
                    )),
    trust_alpha     REAL NOT NULL,
    trust_beta      REAL NOT NULL,
    created_at      TEXT NOT NULL
);

-- 4. Bi-Temporal Claims (Core Memory Edges)
CREATE TABLE IF NOT EXISTS claims (
    claim_id              TEXT PRIMARY KEY,
    subject_id            TEXT NOT NULL REFERENCES entities(entity_id),
    predicate             TEXT NOT NULL,
    predicate_cardinality TEXT NOT NULL DEFAULT 'SINGLE_VALUED'
                          CHECK (predicate_cardinality IN ('SINGLE_VALUED','MULTI_VALUED')),
    object_text           TEXT NOT NULL,
    object_entity_id      TEXT REFERENCES entities(entity_id),
    claim_text            TEXT NOT NULL,
    context_scope_json    TEXT NOT NULL DEFAULT '{}',
    -- Bi-Temporal Coordinates (ISO-8601 UTC)
    t_valid_from          TEXT NOT NULL,
    t_valid_to            TEXT,
    t_created             TEXT NOT NULL,
    t_expired             TEXT,
    -- Subjective Logic Opinion ω = (b, d, u, a)
    pos_evidence          REAL NOT NULL,
    neg_evidence          REAL NOT NULL,
    base_rate             REAL NOT NULL DEFAULT 0.5,
    belief                REAL NOT NULL,
    disbelief             REAL NOT NULL,
    uncertainty           REAL NOT NULL,
    confidence            REAL NOT NULL,
    -- Lifecycle & Vector
    status                TEXT NOT NULL CHECK (status IN (
                              'ACTIVE','SUPERSEDED','MODIFIED','CONFLICTED','CASCADE_IMPACTED','QUARANTINED'
                          )),
    superseded_by         TEXT REFERENCES claims(claim_id),
    cascade_warning       TEXT,
    embedding             BLOB
);

-- 5. Provenance (Many-to-One per Claim; enables corroboration & audit citations)
CREATE TABLE IF NOT EXISTS provenance (
    prov_id         TEXT PRIMARY KEY,
    claim_id        TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    source_id       TEXT NOT NULL REFERENCES sources(source_id),
    raw_excerpt     TEXT NOT NULL,
    doc_ref         TEXT,
    ingested_at     TEXT NOT NULL,
    extraction_conf REAL NOT NULL DEFAULT 0.95,
    stance          TEXT NOT NULL DEFAULT 'SUPPORTS' CHECK (stance IN ('SUPPORTS','CONTRADICTS'))
);

-- 6. Conflicts Audit Log
CREATE TABLE IF NOT EXISTS conflicts (
    conflict_id       TEXT PRIMARY KEY,
    claim_a_id        TEXT NOT NULL REFERENCES claims(claim_id),
    claim_b_id        TEXT NOT NULL REFERENCES claims(claim_id),
    nli_contra        REAL NOT NULL,
    structural_clash  INTEGER NOT NULL DEFAULT 0,
    resolution_action TEXT NOT NULL CHECK (resolution_action IN (
                          'REPLACE','MODIFY','COEXIST','FLAG_CONFLICT','REJECT','HISTORICAL_BACKFILL'
                      )),
    resolution_reason TEXT NOT NULL,
    resolved_at       TEXT,
    is_resolved       INTEGER NOT NULL DEFAULT 0
);

-- 7. ATMS Dependency Justification Edges
CREATE TABLE IF NOT EXISTS dependencies (
    dep_id              TEXT PRIMARY KEY,
    upstream_claim_id   TEXT NOT NULL REFERENCES claims(claim_id),
    downstream_claim_id TEXT NOT NULL REFERENCES claims(claim_id),
    dep_type            TEXT NOT NULL CHECK (dep_type IN (
                            'REQUIRES','DEPENDS_ON','DEPLOYED_ON','DERIVED_FROM','COMPATIBLE_WITH'
                        )),
    condition_expr      TEXT,
    strength            REAL NOT NULL DEFAULT 1.0,
    created_at          TEXT NOT NULL
);

-- 8. SpectoV AI Track Telemetry Events
CREATE TABLE IF NOT EXISTS telemetry_events (
    event_id                  TEXT PRIMARY KEY,
    timestamp                 TEXT NOT NULL,
    stage                     TEXT NOT NULL,
    scenario_tag              TEXT,
    model_id                  TEXT,
    prompt_tokens             INTEGER NOT NULL DEFAULT 0,
    completion_tokens         INTEGER NOT NULL DEFAULT 0,
    thoughts_tokens           INTEGER NOT NULL DEFAULT 0,
    total_tokens              INTEGER NOT NULL DEFAULT 0,
    nli_pairs_evaluated       INTEGER NOT NULL DEFAULT 0,
    llm_conflict_tokens_saved INTEGER NOT NULL DEFAULT 0,
    latency_ms                REAL NOT NULL,
    rss_mb                    REAL,
    mps_mb                    REAL
);

-- 9. Replayable Revision Audit Trail (powers Audit Drawer & Time-Scrubber)
CREATE TABLE IF NOT EXISTS revision_audit (
    audit_id          TEXT PRIMARY KEY,
    timestamp         TEXT NOT NULL,
    incoming_claim_id TEXT NOT NULL REFERENCES claims(claim_id),
    target_claim_id   TEXT REFERENCES claims(claim_id),
    action            TEXT NOT NULL,
    scores_json       TEXT NOT NULL,
    cascade_ids_json  TEXT NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS idx_claims_subj_pred_status ON claims(subject_id, predicate, status);
CREATE INDEX IF NOT EXISTS idx_claims_valid_time       ON claims(t_valid_from, t_valid_to);
CREATE INDEX IF NOT EXISTS idx_claims_ingest_time      ON claims(t_created, t_expired);
CREATE INDEX IF NOT EXISTS idx_entity_aliases_eid      ON entity_aliases(entity_id);
CREATE INDEX IF NOT EXISTS idx_deps_upstream           ON dependencies(upstream_claim_id);
CREATE INDEX IF NOT EXISTS idx_telemetry_stage         ON telemetry_events(stage, scenario_tag);
"""

# Default SpectoCloud InfraOps sources covering all 5 SourceTiers
DEFAULT_SOURCES: list[tuple[str, str, str]] = [
    ("src_cicd", "CI/CD Deploy Hook", SourceTier.VERIFIED_SYSTEM.value),
    ("src_iac", "IaC / Terraform", SourceTier.VERIFIED_SYSTEM.value),
    ("src_audit_log", "Signed Audit Log", SourceTier.VERIFIED_SYSTEM.value),
    ("src_runbook", "Signed SRE Runbook", SourceTier.AUTHORITATIVE_DOC.value),
    ("src_pagerduty", "PagerDuty Incident Feed", SourceTier.AUTHORITATIVE_DOC.value),
    ("src_sre_a", "Staff SRE A (Slack)", SourceTier.HUMAN_EXPERT.value),
    ("src_sre_b", "Staff SRE B (Slack)", SourceTier.HUMAN_EXPERT.value),
    ("src_eng_chat", "Engineering Chat / Ticket", SourceTier.USER_CHAT.value),
    ("src_intern_slack", "Intern Slack Rumor", SourceTier.UNVERIFIED_RUMOR.value),
]

ALL_TABLE_NAMES: tuple[str, ...] = (
    "entities",
    "entity_aliases",
    "sources",
    "claims",
    "provenance",
    "conflicts",
    "dependencies",
    "telemetry_events",
    "revision_audit",
)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def encode_embedding(vec: Optional[np.ndarray]) -> Optional[bytes]:
    """Serialize a 1D float32 numpy embedding to raw bytes for SQLite BLOB storage."""
    if vec is None:
        return None
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    return arr.tobytes()


def decode_embedding(blob: Optional[bytes]) -> Optional[np.ndarray]:
    """Deserialize raw SQLite BLOB bytes back into a 1D float32 numpy array."""
    if blob is None:
        return None
    return np.frombuffer(blob, dtype=np.float32).copy()


class Database:
    """SQLite WAL persistence manager for MemoryMesh."""

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else settings.resolved_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self, seed_sources: bool = True) -> None:
        """Create all 9 tables and indexes; optionally seed default SpectoCloud sources."""
        with self.transaction() as conn:
            conn.executescript(SCHEMA_DDL)
        if seed_sources:
            self.seed_default_sources()

    def seed_default_sources(self) -> int:
        """Insert default sources for all 5 SourceTiers (idempotent)."""
        now = utc_now_iso()
        inserted = 0
        with self.transaction() as conn:
            for source_id, name, tier in DEFAULT_SOURCES:
                alpha, beta = SOURCE_TIER_PRIORS[tier]
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO sources
                        (source_id, name, source_tier, trust_alpha, trust_beta, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (source_id, name, tier, alpha, beta, now),
                )
                inserted += cur.rowcount
        return inserted

    def reset_data(self, keep_telemetry: bool = False) -> None:
        """Clear all graph/memory tables and re-seed default sources."""
        tables_to_clear = [
            "revision_audit",
            "dependencies",
            "conflicts",
            "provenance",
            "claims",
            "entity_aliases",
            "entities",
            "sources",
        ]
        if not keep_telemetry:
            tables_to_clear.append("telemetry_events")

        with self.transaction() as conn:
            conn.execute("PRAGMA foreign_keys=OFF;")
            for table in tables_to_clear:
                conn.execute(f"DELETE FROM {table};")
            conn.execute("PRAGMA foreign_keys=ON;")
        self.seed_default_sources()

    def list_tables(self) -> list[str]:
        with self.transaction() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            ).fetchall()
            return [r["name"] for r in rows]

    # -------------------------------------------------------------------------
    # Sources
    # -------------------------------------------------------------------------

    def get_source(self, source_id: str) -> Optional[SourceRecord]:
        with self.transaction() as conn:
            row = conn.execute("SELECT * FROM sources WHERE source_id = ?", (source_id,)).fetchone()
            return self._row_to_source(row) if row else None

    def upsert_source(
        self,
        source_id: str,
        name: str,
        source_tier: SourceTier | str,
        trust_alpha: Optional[float] = None,
        trust_beta: Optional[float] = None,
    ) -> SourceRecord:
        tier_val = source_tier.value if isinstance(source_tier, SourceTier) else str(source_tier)
        default_alpha, default_beta = SOURCE_TIER_PRIORS[tier_val]
        alpha = trust_alpha if trust_alpha is not None else default_alpha
        beta = trust_beta if trust_beta is not None else default_beta
        now = utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO sources (source_id, name, source_tier, trust_alpha, trust_beta, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    name = excluded.name,
                    source_tier = excluded.source_tier,
                    trust_alpha = excluded.trust_alpha,
                    trust_beta = excluded.trust_beta
                """,
                (source_id, name, tier_val, alpha, beta, now),
            )
            row = conn.execute("SELECT * FROM sources WHERE source_id = ?", (source_id,)).fetchone()
            return self._row_to_source(row)

    def list_sources(self) -> list[SourceRecord]:
        with self.transaction() as conn:
            rows = conn.execute("SELECT * FROM sources ORDER BY trust_alpha DESC, name ASC").fetchall()
            return [self._row_to_source(r) for r in rows]

    # -------------------------------------------------------------------------
    # Entities & Aliases
    # -------------------------------------------------------------------------

    def get_entity(self, entity_id: str) -> Optional[EntityRecord]:
        with self.transaction() as conn:
            row = conn.execute("SELECT * FROM entities WHERE entity_id = ?", (entity_id,)).fetchone()
            return self._row_to_entity(row) if row else None

    def list_entities(self) -> list[EntityRecord]:
        with self.transaction() as conn:
            rows = conn.execute("SELECT * FROM entities ORDER BY canonical_name ASC").fetchall()
            return [self._row_to_entity(r) for r in rows]

    def get_all_entity_embeddings(self) -> list[tuple[str, str, Optional[np.ndarray]]]:
        with self.transaction() as conn:
            rows = conn.execute("SELECT entity_id, canonical_name, embedding FROM entities").fetchall()
            return [(r["entity_id"], r["canonical_name"], decode_embedding(r["embedding"])) for r in rows]

    def insert_entity(
        self,
        entity_id: str,
        canonical_name: str,
        entity_type: str,
        embedding: Optional[np.ndarray] = None,
        created_at: Optional[str] = None,
    ) -> EntityRecord:
        ts = created_at or utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO entities (entity_id, canonical_name, entity_type, embedding, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (entity_id, canonical_name, entity_type, encode_embedding(embedding), ts),
            )
        return EntityRecord(
            entity_id=entity_id,
            canonical_name=canonical_name,
            entity_type=entity_type,
            created_at=ts,
        )

    def lookup_alias(self, alias_norm: str) -> Optional[str]:
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT entity_id FROM entity_aliases WHERE alias_norm = ?",
                (alias_norm,),
            ).fetchone()
            return row["entity_id"] if row else None

    def insert_alias(
        self,
        alias_norm: str,
        raw_alias: str,
        entity_id: str,
        created_at: Optional[str] = None,
    ) -> None:
        ts = created_at or utc_now_iso()
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO entity_aliases (alias_norm, raw_alias, entity_id, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (alias_norm, raw_alias, entity_id, ts),
            )

    # -------------------------------------------------------------------------
    # Claims
    # -------------------------------------------------------------------------

    def insert_claim(self, claim: ClaimRecord, embedding: Optional[np.ndarray] = None) -> ClaimRecord:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO claims (
                    claim_id, subject_id, predicate, predicate_cardinality,
                    object_text, object_entity_id, claim_text, context_scope_json,
                    t_valid_from, t_valid_to, t_created, t_expired,
                    pos_evidence, neg_evidence, base_rate, belief, disbelief, uncertainty, confidence,
                    status, superseded_by, cascade_warning, embedding
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim.claim_id,
                    claim.subject_id,
                    claim.predicate,
                    claim.predicate_cardinality.value,
                    claim.object_text,
                    claim.object_entity_id,
                    claim.claim_text,
                    json.dumps(claim.context_scope, sort_keys=True),
                    claim.t_valid_from,
                    claim.t_valid_to,
                    claim.t_created,
                    claim.t_expired,
                    claim.pos_evidence,
                    claim.neg_evidence,
                    claim.base_rate,
                    claim.belief,
                    claim.disbelief,
                    claim.uncertainty,
                    claim.confidence,
                    claim.status.value,
                    claim.superseded_by,
                    claim.cascade_warning,
                    encode_embedding(embedding),
                ),
            )
        return claim

    def get_claim(self, claim_id: str) -> Optional[ClaimRecord]:
        with self.transaction() as conn:
            row = conn.execute(
                """
                SELECT c.*, e1.canonical_name AS subject_name, e2.canonical_name AS object_entity_name
                FROM claims c
                LEFT JOIN entities e1 ON c.subject_id = e1.entity_id
                LEFT JOIN entities e2 ON c.object_entity_id = e2.entity_id
                WHERE c.claim_id = ?
                """,
                (claim_id,),
            ).fetchone()
            return self._row_to_claim(row) if row else None

    def list_claims(
        self,
        statuses: Optional[list[ClaimStatus | str]] = None,
        subject_id: Optional[str] = None,
        predicate: Optional[str] = None,
    ) -> list[ClaimRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if statuses:
            vals = [s.value if isinstance(s, ClaimStatus) else str(s) for s in statuses]
            placeholders = ",".join("?" for _ in vals)
            clauses.append(f"c.status IN ({placeholders})")
            params.extend(vals)
        if subject_id:
            clauses.append("c.subject_id = ?")
            params.append(subject_id)
        if predicate:
            clauses.append("c.predicate = ?")
            params.append(predicate)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT c.*, e1.canonical_name AS subject_name, e2.canonical_name AS object_entity_name
            FROM claims c
            LEFT JOIN entities e1 ON c.subject_id = e1.entity_id
            LEFT JOIN entities e2 ON c.object_entity_id = e2.entity_id
            {where_sql}
            ORDER BY c.t_valid_from ASC, c.t_created ASC
        """
        with self.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_claim(r) for r in rows]

    def update_claim_fields(self, claim_id: str, **fields: Any) -> None:
        if not fields:
            return
        allowed = {
            "status",
            "t_valid_to",
            "t_expired",
            "superseded_by",
            "cascade_warning",
            "pos_evidence",
            "neg_evidence",
            "belief",
            "disbelief",
            "uncertainty",
            "confidence",
        }
        filtered = {}
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(f"Unsupported claim update field: {k}")
            filtered[k] = v.value if isinstance(v, Enum) else v

        set_clause = ", ".join(f"{k} = ?" for k in filtered)
        params = list(filtered.values()) + [claim_id]
        with self.transaction() as conn:
            conn.execute(f"UPDATE claims SET {set_clause} WHERE claim_id = ?", params)

    def get_all_claim_embeddings(
        self, exclude_quarantined: bool = True
    ) -> list[tuple[str, str, Optional[np.ndarray]]]:
        where_sql = "WHERE status != 'QUARANTINED'" if exclude_quarantined else ""
        with self.transaction() as conn:
            rows = conn.execute(f"SELECT claim_id, claim_text, embedding FROM claims {where_sql}").fetchall()
            return [(r["claim_id"], r["claim_text"], decode_embedding(r["embedding"])) for r in rows]

    # -------------------------------------------------------------------------
    # Provenance, Conflicts, Dependencies, Audit, Telemetry
    # -------------------------------------------------------------------------

    def insert_provenance(self, prov: ProvenanceRecord) -> ProvenanceRecord:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO provenance
                    (prov_id, claim_id, source_id, raw_excerpt, doc_ref, ingested_at, extraction_conf, stance)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prov.prov_id,
                    prov.claim_id,
                    prov.source_id,
                    prov.raw_excerpt,
                    prov.doc_ref,
                    prov.ingested_at,
                    prov.extraction_conf,
                    prov.stance.value,
                ),
            )
        return prov

    def get_provenance_for_claim(self, claim_id: str) -> list[ProvenanceRecord]:
        with self.transaction() as conn:
            rows = conn.execute(
                """
                SELECT p.*, s.name AS source_name, s.source_tier AS source_tier,
                       s.trust_alpha AS trust_alpha, s.trust_beta AS trust_beta
                FROM provenance p
                JOIN sources s ON p.source_id = s.source_id
                WHERE p.claim_id = ?
                ORDER BY p.ingested_at ASC
                """,
                (claim_id,),
            ).fetchall()
            result: list[ProvenanceRecord] = []
            for r in rows:
                denom = r["trust_alpha"] + r["trust_beta"]
                rel = r["trust_alpha"] / denom if denom > 0 else 0.5
                result.append(
                    ProvenanceRecord(
                        prov_id=r["prov_id"],
                        claim_id=r["claim_id"],
                        source_id=r["source_id"],
                        source_name=r["source_name"],
                        source_tier=SourceTier(r["source_tier"]),
                        source_reliability=rel,
                        raw_excerpt=r["raw_excerpt"],
                        doc_ref=r["doc_ref"],
                        ingested_at=r["ingested_at"],
                        extraction_conf=r["extraction_conf"],
                        stance=Stance(r["stance"]),
                    )
                )
            return result

    def get_all_provenance_grouped(self) -> dict[str, list[ProvenanceRecord]]:
        """Batch-fetch provenance for all claims in a single query to avoid N+1 lookups."""
        with self.transaction() as conn:
            rows = conn.execute(
                """
                SELECT p.*, s.name AS source_name, s.source_tier AS source_tier,
                       s.trust_alpha AS trust_alpha, s.trust_beta AS trust_beta
                FROM provenance p
                JOIN sources s ON p.source_id = s.source_id
                ORDER BY p.ingested_at ASC
                """
            ).fetchall()
            grouped: dict[str, list[ProvenanceRecord]] = {}
            for r in rows:
                denom = r["trust_alpha"] + r["trust_beta"]
                rel = r["trust_alpha"] / denom if denom > 0 else 0.5
                grouped.setdefault(r["claim_id"], []).append(
                    ProvenanceRecord(
                        prov_id=r["prov_id"],
                        claim_id=r["claim_id"],
                        source_id=r["source_id"],
                        source_name=r["source_name"],
                        source_tier=SourceTier(r["source_tier"]),
                        source_reliability=rel,
                        raw_excerpt=r["raw_excerpt"],
                        doc_ref=r["doc_ref"],
                        ingested_at=r["ingested_at"],
                        extraction_conf=r["extraction_conf"],
                        stance=Stance(r["stance"]),
                    )
                )
            return grouped

    def insert_conflict(self, conflict: ConflictRecord) -> ConflictRecord:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO conflicts (
                    conflict_id, claim_a_id, claim_b_id, nli_contra, structural_clash,
                    resolution_action, resolution_reason, resolved_at, is_resolved
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conflict.conflict_id,
                    conflict.claim_a_id,
                    conflict.claim_b_id,
                    conflict.nli_contra,
                    conflict.structural_clash,
                    conflict.resolution_action,
                    conflict.resolution_reason,
                    conflict.resolved_at,
                    1 if conflict.is_resolved else 0,
                ),
            )
        return conflict

    def get_conflicts_for_claim(self, claim_id: str) -> list[ConflictRecord]:
        with self.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM conflicts WHERE claim_a_id = ? OR claim_b_id = ? ORDER BY is_resolved ASC, rowid DESC",
                (claim_id, claim_id),
            ).fetchall()
            return [self._row_to_conflict(r) for r in rows]

    def insert_dependency(self, dep: DependencyRecord) -> DependencyRecord:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO dependencies (
                    dep_id, upstream_claim_id, downstream_claim_id,
                    dep_type, condition_expr, strength, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dep.dep_id,
                    dep.upstream_claim_id,
                    dep.downstream_claim_id,
                    dep.dep_type.value,
                    dep.condition_expr,
                    dep.strength,
                    dep.created_at,
                ),
            )
        return dep

    def list_dependencies(self) -> list[DependencyRecord]:
        with self.transaction() as conn:
            rows = conn.execute("SELECT * FROM dependencies ORDER BY created_at ASC").fetchall()
            return [self._row_to_dependency(r) for r in rows]

    def insert_revision_audit(self, audit: RevisionAuditRecord) -> RevisionAuditRecord:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO revision_audit (
                    audit_id, timestamp, incoming_claim_id, target_claim_id,
                    action, scores_json, cascade_ids_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit.audit_id,
                    audit.timestamp,
                    audit.incoming_claim_id,
                    audit.target_claim_id,
                    audit.action.value,
                    json.dumps(audit.scores),
                    json.dumps(audit.cascade_ids),
                ),
            )
        return audit

    def insert_telemetry_event(self, event: TelemetryEventRecord) -> TelemetryEventRecord:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO telemetry_events (
                    event_id, timestamp, stage, scenario_tag, model_id,
                    prompt_tokens, completion_tokens, thoughts_tokens, total_tokens,
                    nli_pairs_evaluated, llm_conflict_tokens_saved, latency_ms, rss_mb, mps_mb
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.timestamp,
                    event.stage,
                    event.scenario_tag,
                    event.model_id,
                    event.prompt_tokens,
                    event.completion_tokens,
                    event.thoughts_tokens,
                    event.total_tokens,
                    event.nli_pairs_evaluated,
                    event.llm_conflict_tokens_saved,
                    event.latency_ms,
                    event.rss_mb,
                    event.mps_mb,
                ),
            )
        return event

    # -------------------------------------------------------------------------
    # Row Mappers
    # -------------------------------------------------------------------------

    @staticmethod
    def _row_to_source(row: sqlite3.Row) -> SourceRecord:
        return SourceRecord(
            source_id=row["source_id"],
            name=row["name"],
            source_tier=SourceTier(row["source_tier"]),
            trust_alpha=row["trust_alpha"],
            trust_beta=row["trust_beta"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_entity(row: sqlite3.Row) -> EntityRecord:
        return EntityRecord(
            entity_id=row["entity_id"],
            canonical_name=row["canonical_name"],
            entity_type=row["entity_type"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_claim(row: sqlite3.Row) -> ClaimRecord:
        keys = row.keys()
        return ClaimRecord(
            claim_id=row["claim_id"],
            subject_id=row["subject_id"],
            subject_name=row["subject_name"] if "subject_name" in keys else None,
            predicate=row["predicate"],
            predicate_cardinality=PredicateCardinality(row["predicate_cardinality"]),
            object_text=row["object_text"],
            object_entity_id=row["object_entity_id"],
            object_entity_name=row["object_entity_name"] if "object_entity_name" in keys else None,
            claim_text=row["claim_text"],
            context_scope=json.loads(row["context_scope_json"] or "{}"),
            t_valid_from=row["t_valid_from"],
            t_valid_to=row["t_valid_to"],
            t_created=row["t_created"],
            t_expired=row["t_expired"],
            pos_evidence=row["pos_evidence"],
            neg_evidence=row["neg_evidence"],
            base_rate=row["base_rate"],
            belief=row["belief"],
            disbelief=row["disbelief"],
            uncertainty=row["uncertainty"],
            confidence=row["confidence"],
            status=ClaimStatus(row["status"]),
            superseded_by=row["superseded_by"],
            cascade_warning=row["cascade_warning"],
        )

    @staticmethod
    def _row_to_conflict(row: sqlite3.Row) -> ConflictRecord:
        return ConflictRecord(
            conflict_id=row["conflict_id"],
            claim_a_id=row["claim_a_id"],
            claim_b_id=row["claim_b_id"],
            nli_contra=row["nli_contra"],
            structural_clash=row["structural_clash"],
            resolution_action=row["resolution_action"],
            resolution_reason=row["resolution_reason"],
            resolved_at=row["resolved_at"],
            is_resolved=bool(row["is_resolved"]),
        )

    @staticmethod
    def _row_to_dependency(row: sqlite3.Row) -> DependencyRecord:
        return DependencyRecord(
            dep_id=row["dep_id"],
            upstream_claim_id=row["upstream_claim_id"],
            downstream_claim_id=row["downstream_claim_id"],
            dep_type=DepType(row["dep_type"]),
            condition_expr=row["condition_expr"],
            strength=row["strength"],
            created_at=row["created_at"],
        )


# Default singleton database instance
db = Database()

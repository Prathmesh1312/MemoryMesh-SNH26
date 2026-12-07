"""SpectoCloud InfraOps 18-event storyline (E01–E18), 6 UI presets (P1–P6), and 5 Arena queries (Q1–Q5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from app.models import (
    DepType,
    EntityType,
    ExtractedClaim,
    ExtractedDependency,
    IngestRequest,
    PredicateCardinality,
    SourceTier,
)


@dataclass(frozen=True)
class DemoEvent:
    """Single deterministic event in the SpectoCloud InfraOps storyline."""

    event_id: str
    preset_id: str
    title: str
    expected_action: str
    request: IngestRequest


@dataclass(frozen=True)
class DemoPreset:
    """One-click UI preset grouping 1 or more storyline events."""

    preset_id: str
    number: int
    title: str
    subtitle: str
    badge: str
    event_ids: list[str]


@dataclass(frozen=True)
class ArenaQueryPreset:
    """Signature side-by-side Naive RAG vs MemoryMesh Arena query."""

    query_id: str
    title: str
    badge: str
    query: str
    as_of_event: Optional[str] = None
    as_of_ingest: Optional[str] = None
    context_scope: Optional[dict[str, str]] = None
    expected_highlight: str = ""
    naive_rag_failure_mode: str = ""


# =============================================================================
# Complete 18-Event SpectoCloud InfraOps Storyline (E01 – E18)
# =============================================================================

SPECTOCLOUD_EVENTS: list[DemoEvent] = [
    # -------------------------------------------------------------------------
    # P1: Baseline Infrastructure & Context Coexistence (E01 – E08)
    # -------------------------------------------------------------------------
    DemoEvent(
        event_id="E01",
        preset_id="P1",
        title="server-a runs Python 3.10 (prod)",
        expected_action="ASSERT",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod]: Provisioned server-a running Python 3.10 runtime.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-101",
            t_valid_from="2026-11-01T09:00:00Z",
            t_created="2026-11-01T09:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e01",
            structured_claims=[
                ExtractedClaim(
                    subject="server-a",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.10",
                    object_entity="Python 3.10",
                    object_entity_type=EntityType.RUNTIME,
                    claim_text="server-a runs Python 3.10 in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-01T09:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E02",
        preset_id="P1",
        title="billing-worker deployed on server-a",
        expected_action="ASSERT",
        request=IngestRequest(
            text="IaC / Terraform [prod]: billing-worker is deployed on server-a.",
            source_id="src_iac",
            source_name="IaC / Terraform",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="TF-Apply-204",
            t_valid_from="2026-11-01T09:05:00Z",
            t_created="2026-11-01T09:05:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e02",
            structured_claims=[
                ExtractedClaim(
                    subject="billing-worker",
                    subject_type=EntityType.SERVICE,
                    predicate="deployed_on",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="server-a",
                    object_entity="server-a",
                    object_entity_type=EntityType.SERVER,
                    claim_text="billing-worker is deployed on server-a in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-01T09:05:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E03",
        preset_id="P1",
        title="billing-worker requires py-legacy-sdk (Python <= 3.11)",
        expected_action="ASSERT",
        request=IngestRequest(
            text="IaC / Terraform [prod]: billing-worker requires py-legacy-sdk which mandates Python <= 3.11 on server-a.",
            source_id="src_iac",
            source_name="IaC / Terraform",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="TF-Apply-205",
            t_valid_from="2026-11-01T09:06:00Z",
            t_created="2026-11-01T09:06:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e03",
            structured_claims=[
                ExtractedClaim(
                    subject="billing-worker",
                    subject_type=EntityType.SERVICE,
                    predicate="requires_sdk",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="py-legacy-sdk (Python <= 3.11)",
                    claim_text="billing-worker requires py-legacy-sdk (Python <= 3.11) in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-01T09:06:00Z",
                    extraction_conf=0.98,
                    dependencies=[
                        ExtractedDependency(
                            upstream_subject="server-a",
                            upstream_predicate="uses_runtime",
                            dep_type=DepType.REQUIRES,
                            condition_expr="python <= 3.11",
                            strength=1.0,
                        )
                    ],
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E04",
        preset_id="P1",
        title="invoice-cron depends on billing-worker",
        expected_action="ASSERT",
        request=IngestRequest(
            text="IaC / Terraform [prod]: invoice-cron depends on billing-worker for nightly invoice batch processing.",
            source_id="src_iac",
            source_name="IaC / Terraform",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="TF-Apply-206",
            t_valid_from="2026-11-01T09:10:00Z",
            t_created="2026-11-01T09:10:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e04",
            structured_claims=[
                ExtractedClaim(
                    subject="invoice-cron",
                    subject_type=EntityType.SERVICE,
                    predicate="depends_on",
                    predicate_cardinality=PredicateCardinality.MULTI_VALUED,
                    object_text="billing-worker",
                    object_entity="billing-worker",
                    object_entity_type=EntityType.SERVICE,
                    claim_text="invoice-cron depends on billing-worker in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-01T09:10:00Z",
                    extraction_conf=0.98,
                    dependencies=[
                        ExtractedDependency(
                            upstream_subject="billing-worker",
                            upstream_predicate="requires_sdk",
                            dep_type=DepType.DEPENDS_ON,
                            condition_expr=None,
                            strength=1.0,
                        )
                    ],
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E05",
        preset_id="P1",
        title="server-a runs Python 3.12-rc (staging)",
        expected_action="COEXIST",
        request=IngestRequest(
            text="CI/CD Deploy Hook [staging]: server-a runs Python 3.12-rc in staging environment.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-118",
            t_valid_from="2026-11-02T10:00:00Z",
            t_created="2026-11-02T10:00:00Z",
            context_scope={"env": "staging"},
            scenario_tag="demo_e05",
            structured_claims=[
                ExtractedClaim(
                    subject="server-a",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.12-rc",
                    object_entity="Python 3.12-rc",
                    object_entity_type=EntityType.RUNTIME,
                    claim_text="server-a runs Python 3.12-rc in staging.",
                    context_scope={"env": "staging"},
                    t_valid_from="2026-11-02T10:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E06",
        preset_id="P1",
        title="payments-api uses PostgreSQL 15 (eu-west-1)",
        expected_action="ASSERT",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod, eu-west-1]: payments-api uses PostgreSQL 15 database.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-125",
            t_valid_from="2026-11-03T11:00:00Z",
            t_created="2026-11-03T11:00:00Z",
            context_scope={"env": "prod", "region": "eu-west-1"},
            scenario_tag="demo_e06",
            structured_claims=[
                ExtractedClaim(
                    subject="payments-api",
                    subject_type=EntityType.SERVICE,
                    predicate="uses_database",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="PostgreSQL 15",
                    object_entity="PostgreSQL 15",
                    object_entity_type=EntityType.DATABASE,
                    claim_text="payments-api uses PostgreSQL 15 in prod eu-west-1.",
                    context_scope={"env": "prod", "region": "eu-west-1"},
                    t_valid_from="2026-11-03T11:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E07",
        preset_id="P1",
        title="payments-api uses PostgreSQL 16 (us-east-1)",
        expected_action="COEXIST",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod, us-east-1]: payments-api uses PostgreSQL 16 database.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-126",
            t_valid_from="2026-11-03T11:05:00Z",
            t_created="2026-11-03T11:05:00Z",
            context_scope={"env": "prod", "region": "us-east-1"},
            scenario_tag="demo_e07",
            structured_claims=[
                ExtractedClaim(
                    subject="payments-api",
                    subject_type=EntityType.SERVICE,
                    predicate="uses_database",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="PostgreSQL 16",
                    object_entity="PostgreSQL 16",
                    object_entity_type=EntityType.DATABASE,
                    claim_text="payments-api uses PostgreSQL 16 in prod us-east-1.",
                    context_scope={"env": "prod", "region": "us-east-1"},
                    t_valid_from="2026-11-03T11:05:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E08",
        preset_id="P1",
        title="payments-api rate limit is 500 req/s (prod)",
        expected_action="ASSERT",
        request=IngestRequest(
            text="Signed SRE Runbook [prod]: payments-api rate limit is configured to 500 req/s.",
            source_id="src_runbook",
            source_name="Signed SRE Runbook",
            source_tier=SourceTier.AUTHORITATIVE_DOC,
            doc_ref="RUNBOOK-PAY-01",
            t_valid_from="2026-11-05T14:00:00Z",
            t_created="2026-11-05T14:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e08",
            structured_claims=[
                ExtractedClaim(
                    subject="payments-api",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="500 req/s",
                    claim_text="payments-api rate limit is 500 req/s in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-05T14:00:00Z",
                    extraction_conf=0.96,
                )
            ],
        ),
    ),
    # -------------------------------------------------------------------------
    # P2: Safe Upgrade & Incident Anchor (E09 – E10)
    # -------------------------------------------------------------------------
    DemoEvent(
        event_id="E09",
        preset_id="P2",
        title="server-a upgraded to Python 3.11 (safe upgrade)",
        expected_action="REPLACE",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod]: server-a upgraded from Python 3.10 to Python 3.11.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-312",
            t_valid_from="2026-11-08T16:00:00Z",
            t_created="2026-11-08T16:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e09",
            structured_claims=[
                ExtractedClaim(
                    subject="server-a",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.11",
                    object_entity="Python 3.11",
                    object_entity_type=EntityType.RUNTIME,
                    claim_text="server-a runs Python 3.11 in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-08T16:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E10",
        preset_id="P2",
        title="Incident #402: billing-worker latency spike",
        expected_action="ASSERT",
        request=IngestRequest(
            text="PagerDuty Incident Feed [prod]: Incident #402 opened for billing-worker latency spike on Nov 10 02:15 UTC.",
            source_id="src_pagerduty",
            source_name="PagerDuty Incident Feed",
            source_tier=SourceTier.AUTHORITATIVE_DOC,
            doc_ref="PD-INC-402",
            t_valid_from="2026-11-10T02:15:00Z",
            t_created="2026-11-10T02:15:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e10",
            structured_claims=[
                ExtractedClaim(
                    subject="incident-402",
                    subject_type=EntityType.INCIDENT,
                    predicate="affected_service",
                    predicate_cardinality=PredicateCardinality.MULTI_VALUED,
                    object_text="billing-worker latency spike",
                    object_entity="billing-worker",
                    object_entity_type=EntityType.SERVICE,
                    claim_text="Incident #402 reported a billing-worker latency spike in prod on Nov 10.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-10T02:15:00Z",
                    extraction_conf=0.96,
                )
            ],
        ),
    ),
    # -------------------------------------------------------------------------
    # P3: Equal-Trust Contradiction (E11 – E12)
    # -------------------------------------------------------------------------
    DemoEvent(
        event_id="E11",
        preset_id="P3",
        title="Staff SRE A raises payments-api rate limit to 1200 req/s",
        expected_action="REPLACE",
        request=IngestRequest(
            text="Staff SRE A (Slack #ops) [prod]: Raised payments-api rate limit to 1200 req/s for peak traffic.",
            source_id="src_sre_a",
            source_name="Staff SRE A (Slack)",
            source_tier=SourceTier.HUMAN_EXPERT,
            doc_ref="Slack-#ops-1112a",
            t_valid_from="2026-11-12T10:00:00Z",
            t_created="2026-11-12T10:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e11",
            structured_claims=[
                ExtractedClaim(
                    subject="payments-api",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="1200 req/s",
                    claim_text="payments-api rate limit is 1200 req/s in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-12T10:00:00Z",
                    extraction_conf=0.95,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E12",
        preset_id="P3",
        title="Staff SRE B insists payments-api rate limit must stay 800 req/s (PCI cap)",
        expected_action="FLAG_CONFLICT",
        request=IngestRequest(
            text="Staff SRE B (Slack #ops) [prod]: payments-api rate limit must stay at 800 req/s due to PCI compliance cap.",
            source_id="src_sre_b",
            source_name="Staff SRE B (Slack)",
            source_tier=SourceTier.HUMAN_EXPERT,
            doc_ref="Slack-#ops-1112b",
            t_valid_from="2026-11-12T10:20:00Z",
            t_created="2026-11-12T10:20:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e12",
            structured_claims=[
                ExtractedClaim(
                    subject="payments-api",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="800 req/s (PCI cap)",
                    claim_text="payments-api rate limit is 800 req/s (PCI cap) in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-12T10:20:00Z",
                    extraction_conf=0.95,
                )
            ],
        ),
    ),
    # -------------------------------------------------------------------------
    # P4: Breaking Upgrade & 2-Hop Dependency Cascade (E13)
    # -------------------------------------------------------------------------
    DemoEvent(
        event_id="E13",
        preset_id="P4",
        title="server-a upgraded to Python 3.12 (triggers 2-hop cascade)",
        expected_action="REPLACE",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod]: server-a upgraded to Python 3.12 in production.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-640",
            t_valid_from="2026-11-15T09:00:00Z",
            t_created="2026-11-15T09:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e13",
            structured_claims=[
                ExtractedClaim(
                    subject="server-a",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.12",
                    object_entity="Python 3.12",
                    object_entity_type=EntityType.RUNTIME,
                    claim_text="server-a runs Python 3.12 in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-15T09:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    # -------------------------------------------------------------------------
    # P5: Low-Trust Rumor Quarantine (E14)
    # -------------------------------------------------------------------------
    DemoEvent(
        event_id="E14",
        preset_id="P5",
        title="Intern Slack rumor claims server-a rolled back to Python 3.10",
        expected_action="REJECT",
        request=IngestRequest(
            text="Intern Slack Rumor [prod]: Heard server-a was rolled back to Python 3.10 overnight.",
            source_id="src_intern_slack",
            source_name="Intern Slack Rumor",
            source_tier=SourceTier.UNVERIFIED_RUMOR,
            doc_ref="Slack-#random-1116",
            t_valid_from="2026-11-16T13:00:00Z",
            t_created="2026-11-16T13:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e14",
            structured_claims=[
                ExtractedClaim(
                    subject="server-a",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.10",
                    object_entity="Python 3.10",
                    object_entity_type=EntityType.RUNTIME,
                    claim_text="server-a runs Python 3.10 in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-16T13:00:00Z",
                    extraction_conf=0.90,
                )
            ],
        ),
    ),
    # -------------------------------------------------------------------------
    # P6: Auto-Reconciliation, Delayed Backfill & Conflict Resolution (E15 – E18)
    # -------------------------------------------------------------------------
    DemoEvent(
        event_id="E15",
        preset_id="P6",
        title="billing-worker migrated to py-modern-sdk (clears 2-hop cascade)",
        expected_action="REPLACE",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod]: billing-worker migrated to py-modern-sdk supporting Python 3.12.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-785",
            t_valid_from="2026-11-17T15:00:00Z",
            t_created="2026-11-17T15:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e15",
            structured_claims=[
                ExtractedClaim(
                    subject="billing-worker",
                    subject_type=EntityType.SERVICE,
                    predicate="requires_sdk",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="py-modern-sdk (Python 3.12)",
                    claim_text="billing-worker requires py-modern-sdk (Python 3.12) in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-17T15:00:00Z",
                    extraction_conf=0.98,
                    dependencies=[
                        ExtractedDependency(
                            upstream_subject="server-a",
                            upstream_predicate="uses_runtime",
                            dep_type=DepType.COMPATIBLE_WITH,
                            condition_expr="python >= 3.12",
                            strength=1.0,
                        )
                    ],
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E16",
        preset_id="P6",
        title="Delayed Audit Log: server-a ran Python 3.9 on Oct 28 (Backfill)",
        expected_action="HISTORICAL_BACKFILL",
        request=IngestRequest(
            text="Signed Audit Log [prod] (Delayed ingestion Nov 18): Historical log shows server-a ran Python 3.9 on Oct 28.",
            source_id="src_audit_log",
            source_name="Signed Audit Log",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="AUDIT-2026-1028",
            t_valid_from="2026-10-28T08:00:00Z",
            t_created="2026-11-18T11:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e16",
            structured_claims=[
                ExtractedClaim(
                    subject="server-a",
                    subject_type=EntityType.SERVER,
                    predicate="uses_runtime",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="Python 3.9",
                    object_entity="Python 3.9",
                    object_entity_type=EntityType.RUNTIME,
                    claim_text="server-a runs Python 3.9 in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-10-28T08:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E17",
        preset_id="P6",
        title="payments-api rate limit locked to 800 req/s via PR #881",
        expected_action="REPLACE",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod]: payments-api rate limit configuration locked to 800 req/s via PR #881.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="PR #881",
            t_valid_from="2026-11-19T10:00:00Z",
            t_created="2026-11-19T10:00:00Z",
            context_scope={"env": "prod"},
            scenario_tag="demo_e17",
            structured_claims=[
                ExtractedClaim(
                    subject="payments-api",
                    subject_type=EntityType.SERVICE,
                    predicate="rate_limit",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="800 req/s",
                    claim_text="payments-api rate limit is 800 req/s in prod.",
                    context_scope={"env": "prod"},
                    t_valid_from="2026-11-19T10:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
    DemoEvent(
        event_id="E18",
        preset_id="P6",
        title="payments-api upgraded to PostgreSQL 16 (eu-west-1 only)",
        expected_action="REPLACE",
        request=IngestRequest(
            text="CI/CD Deploy Hook [prod, eu-west-1]: payments-api upgraded to PostgreSQL 16 in eu-west-1.",
            source_id="src_cicd",
            source_name="CI/CD Deploy Hook",
            source_tier=SourceTier.VERIFIED_SYSTEM,
            doc_ref="CI-Run-902",
            t_valid_from="2026-11-20T09:00:00Z",
            t_created="2026-11-20T09:00:00Z",
            context_scope={"env": "prod", "region": "eu-west-1"},
            scenario_tag="demo_e18",
            structured_claims=[
                ExtractedClaim(
                    subject="payments-api",
                    subject_type=EntityType.SERVICE,
                    predicate="uses_database",
                    predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                    object_text="PostgreSQL 16",
                    object_entity="PostgreSQL 16",
                    object_entity_type=EntityType.DATABASE,
                    claim_text="payments-api uses PostgreSQL 16 in prod eu-west-1.",
                    context_scope={"env": "prod", "region": "eu-west-1"},
                    t_valid_from="2026-11-20T09:00:00Z",
                    extraction_conf=0.98,
                )
            ],
        ),
    ),
]

EVENTS_BY_ID: dict[str, DemoEvent] = {ev.event_id: ev for ev in SPECTOCLOUD_EVENTS}


# =============================================================================
# 6 One-Click UI Presets (P1 – P6)
# =============================================================================

DEMO_PRESETS: list[DemoPreset] = [
    DemoPreset(
        preset_id="P1",
        number=1,
        title="P1 · Baseline Infra & Context Coexistence",
        subtitle="Seeds server-a, billing-worker, invoice-cron, prod/staging & multi-region DBs (E01–E08).",
        badge="COEXIST + DEPS",
        event_ids=["E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08"],
    ),
    DemoPreset(
        preset_id="P2",
        number=2,
        title="P2 · Safe Upgrade & Incident Anchor",
        subtitle="Upgrades server-a to Python 3.11 (satisfies <=3.11 -> 0 cascades) + logs Incident #402 (E09–E10).",
        badge="SAFE REPLACE",
        event_ids=["E09", "E10"],
    ),
    DemoPreset(
        preset_id="P3",
        number=3,
        title="P3 · Equal-Trust Contradiction",
        subtitle="Staff SRE A (1200 req/s) vs Staff SRE B (800 req/s PCI cap) within 20 min -> FLAG_CONFLICT (E11–E12).",
        badge="CONFLICT",
        event_ids=["E11", "E12"],
    ),
    DemoPreset(
        preset_id="P4",
        number=4,
        title="P4 · Breaking Upgrade & 2-Hop Cascade",
        subtitle="Upgrades server-a to Python 3.12 -> violates <=3.11 -> cascades to billing-worker & invoice-cron (E13).",
        badge="2-HOP CASCADE",
        event_ids=["E13"],
    ),
    DemoPreset(
        preset_id="P5",
        number=5,
        title="P5 · Low-Trust Rumor Quarantine",
        subtitle="Intern Slack rumor claims rollback to Python 3.10 -> Hansson REJECT / QUARANTINED (E14).",
        badge="QUARANTINE",
        event_ids=["E14"],
    ),
    DemoPreset(
        preset_id="P6",
        number=6,
        title="P6 · Auto-Reconcile, Backfill & Resolution",
        subtitle="SDK fix clears cascade, delayed Oct 28 audit backfills cleanly, PR #881 resolves conflict (E15–E18).",
        badge="BACKFILL + FIX",
        event_ids=["E15", "E16", "E17", "E18"],
    ),
]

PRESETS_BY_ID: dict[str, DemoPreset] = {p.preset_id: p for p in DEMO_PRESETS}
PRESETS_BY_NUM: dict[str, DemoPreset] = {str(p.number): p for p in DEMO_PRESETS}


# =============================================================================
# 5 Signature Arena Queries (Q1 – Q5)
# =============================================================================

ARENA_QUERIES: list[ArenaQueryPreset] = [
    ArenaQueryPreset(
        query_id="Q1",
        title="Current State + Rumor Defense",
        badge="RUMOR FILTER",
        query="What Python version is server-a currently running in production?",
        as_of_event=None,
        context_scope={"env": "prod"},
        expected_highlight="Python 3.12 (CI/CD Deploy Hook); quarantines Intern Slack 3.10 rumor & filters superseded 3.10/3.11.",
        naive_rag_failure_mode="Retrieves Intern Slack rumor ('rolled back to Python 3.10') alongside 3.11 and 3.12.",
    ),
    ArenaQueryPreset(
        query_id="Q2",
        title="Bi-Temporal Time-Travel (Nov 10 Incident)",
        badge="TIME TRAVEL",
        query="What Python version was server-a running during Incident #402 on Nov 10?",
        as_of_event="2026-11-10T02:15:00Z",
        context_scope={"env": "prod"},
        expected_highlight="Python 3.11 (active from Nov 08 to Nov 15) — exact point-in-time reconstruction.",
        naive_rag_failure_mode="Ignores temporal bounds and answers Python 3.12 or 3.10 from newer/older chunks.",
    ),
    ArenaQueryPreset(
        query_id="Q3",
        title="Multi-Region & Environment Coexistence",
        badge="SCOPE AWARE",
        query="Which PostgreSQL version does payments-api use in eu-west-1 vs us-east-1, and what Python version is on server-a in staging?",
        as_of_event=None,
        context_scope=None,
        expected_highlight="Both eu-west-1 and us-east-1 are on PostgreSQL 16 (post-E18), while staging server-a runs Python 3.12-rc.",
        naive_rag_failure_mode="Confuses superseded eu-west-1 PostgreSQL 15 with us-east-1 or mixes staging and prod runtimes.",
    ),
    ArenaQueryPreset(
        query_id="Q4",
        title="Unresolved Conflict Detection (Nov 14)",
        badge="CONFLICT QA",
        query="What is the production rate limit for payments-api?",
        as_of_event="2026-11-14T12:00:00Z",
        context_scope={"env": "prod"},
        expected_highlight="Explicitly reports BOTH sides of the unresolved Staff SRE A (1200 req/s) vs Staff SRE B (800 req/s PCI cap) conflict.",
        naive_rag_failure_mode="Silently picks one conflicting rate limit or hallucinates an average without flagging the conflict.",
    ),
    ArenaQueryPreset(
        query_id="Q5",
        title="2-Hop Dependency Cascade (Nov 15)",
        badge="ATMS CASCADE",
        query="Is invoice-cron or billing-worker impacted by the Python 3.12 upgrade on server-a?",
        as_of_event="2026-11-15T12:00:00Z",
        context_scope={"env": "prod"},
        expected_highlight="Warns that BOTH billing-worker (hop 1: py-legacy-sdk requires Python <= 3.11) and invoice-cron (hop 2) are CASCADE_IMPACTED.",
        naive_rag_failure_mode="Has no dependency graph and misses the 2-hop impact on invoice-cron.",
    ),
]


def get_events_for_preset(preset_key: str) -> list[DemoEvent]:
    """Return ordered DemoEvents for preset_key ('P1'..'P6', '1'..'6', or 'all')."""
    key = preset_key.strip().upper()
    if key == "ALL":
        return list(SPECTOCLOUD_EVENTS)
    preset = PRESETS_BY_ID.get(key) or PRESETS_BY_NUM.get(key)
    if not preset:
        raise ValueError(f"Unknown demo preset: {preset_key!r}. Expected P1-P6, 1-6, or 'all'.")
    return [EVENTS_BY_ID[eid] for eid in preset.event_ids]


def get_events_up_to(event_id: Optional[str] = None) -> list[DemoEvent]:
    """Return ordered DemoEvents from E01 up to and including `event_id` (or all if None)."""
    if not event_id:
        return list(SPECTOCLOUD_EVENTS)
    target = event_id.strip().upper()
    selected: list[DemoEvent] = []
    for ev in SPECTOCLOUD_EVENTS:
        selected.append(ev)
        if ev.event_id.upper() == target:
            return selected
    raise ValueError(f"Unknown event_id: {event_id!r}. Expected E01-E18.")


def serialize_presets() -> list[dict[str, Any]]:
    """JSON-serializable summary of the 6 UI presets for frontend consumption."""
    return [
        {
            "preset_id": p.preset_id,
            "number": p.number,
            "title": p.title,
            "subtitle": p.subtitle,
            "badge": p.badge,
            "event_ids": p.event_ids,
            "event_count": len(p.event_ids),
        }
        for p in DEMO_PRESETS
    ]


def serialize_arena_queries() -> list[dict[str, Any]]:
    """JSON-serializable summary of the 5 Arena queries for frontend consumption."""
    return [
        {
            "query_id": q.query_id,
            "title": q.title,
            "badge": q.badge,
            "query": q.query,
            "as_of_event": q.as_of_event,
            "as_of_ingest": q.as_of_ingest,
            "context_scope": q.context_scope,
            "expected_highlight": q.expected_highlight,
            "naive_rag_failure_mode": q.naive_rag_failure_mode,
        }
        for q in ARENA_QUERIES
    ]

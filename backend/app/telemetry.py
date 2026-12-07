"""SpectoV AI Track TelemetryRecorder (SQLite metrics, latency p50/p95, token savings, RAM/MPS)."""

from __future__ import annotations

import platform
import uuid
from typing import Any, Optional

import numpy as np
import psutil
import torch

from app.config import revision_config, settings
from app.db import Database, utc_now_iso
from app.ml.embeddings import resolve_device
from app.models import TelemetryEventRecord


def get_memory_mb() -> tuple[float, float]:
    """Return truthful (rss_mb, mps_mb) for the current Python process."""
    rss_mb = 0.0
    try:
        rss_bytes = max(0, int(psutil.Process().memory_info().rss))
        rss_mb = round(rss_bytes / (1024.0 * 1024.0), 2)
    except Exception:
        rss_mb = 0.0
    mps_mb = 0.0
    try:
        if torch.backends.mps.is_available():
            mps_bytes = max(0, int(torch.mps.current_allocated_memory()))
            mps_mb = round(mps_bytes / (1024.0 * 1024.0), 2)
    except Exception:
        mps_mb = 0.0
    return rss_mb, mps_mb


class TelemetryRecorder:
    """Records per-stage latency, token usage, NLI token savings, and memory telemetry."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def record(
        self,
        stage: str,
        latency_ms: float,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        nli_pairs: int = 0,
        provider: str = "",
        model: str = "",
        scenario: str = "",
        metadata: Optional[dict[str, Any]] = None,
    ) -> TelemetryEventRecord:
        """Persist a single telemetry event into SQLite telemetry_events."""
        p_tok = max(0, int(prompt_tokens or 0))
        c_tok = max(0, int(completion_tokens or 0))
        pairs = max(0, int(nli_pairs or 0))
        tokens_saved = pairs * revision_config.llm_tokens_per_nli_pair_saved
        rss_mb, mps_mb = get_memory_mb()

        model_id = model
        if provider and model and not model.startswith(f"{provider}:"):
            model_id = f"{provider}:{model}"
        elif provider and not model:
            model_id = provider

        event = TelemetryEventRecord(
            event_id=f"tel_{uuid.uuid4().hex[:12]}",
            timestamp=utc_now_iso(),
            stage=stage,
            scenario_tag=scenario or None,
            model_id=model_id or None,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            thoughts_tokens=0,
            total_tokens=p_tok + c_tok,
            nli_pairs_evaluated=pairs,
            llm_conflict_tokens_saved=tokens_saved,
            latency_ms=round(float(latency_ms), 3),
            rss_mb=rss_mb,
            mps_mb=mps_mb,
        )
        self.db.insert_telemetry_event(event)
        return event

    def get_summary(
        self,
        llm_provider: Optional[str] = None,
        llm_model: Optional[str] = None,
    ) -> dict[str, Any]:
        """Compute p50/p95 latencies, token usage, savings %, RAM/MPS, manifest, and checklist."""
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM telemetry_events ORDER BY timestamp ASC"
            ).fetchall()

        by_stage: dict[str, list[dict[str, Any]]] = {}
        by_scenario: dict[str, dict[str, Any]] = {}

        total_prompt = 0
        total_completion = 0
        total_tokens = 0
        total_nli_pairs = 0
        total_saved = 0

        for r in rows:
            stage = r["stage"]
            item = dict(r)
            by_stage.setdefault(stage, []).append(item)

            total_prompt += int(r["prompt_tokens"] or 0)
            total_completion += int(r["completion_tokens"] or 0)
            total_tokens += int(r["total_tokens"] or 0)
            total_nli_pairs += int(r["nli_pairs_evaluated"] or 0)
            total_saved += int(r["llm_conflict_tokens_saved"] or 0)

            scen = r["scenario_tag"] or "untagged"
            s_bucket = by_scenario.setdefault(
                scen,
                {
                    "events": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "nli_pairs": 0,
                    "llm_conflict_tokens_saved": 0,
                    "total_latency_ms": 0.0,
                },
            )
            s_bucket["events"] += 1
            s_bucket["prompt_tokens"] += int(r["prompt_tokens"] or 0)
            s_bucket["completion_tokens"] += int(r["completion_tokens"] or 0)
            s_bucket["total_tokens"] += int(r["total_tokens"] or 0)
            s_bucket["nli_pairs"] += int(r["nli_pairs_evaluated"] or 0)
            s_bucket["llm_conflict_tokens_saved"] += int(r["llm_conflict_tokens_saved"] or 0)
            s_bucket["total_latency_ms"] = round(s_bucket["total_latency_ms"] + float(r["latency_ms"] or 0.0), 2)

        stage_metrics: dict[str, dict[str, Any]] = {}
        for stage, items in sorted(by_stage.items()):
            lats = np.array([float(x["latency_ms"]) for x in items], dtype=np.float64)
            stage_metrics[stage] = {
                "count": len(items),
                "p50_ms": round(float(np.percentile(lats, 50)), 2),
                "p95_ms": round(float(np.percentile(lats, 95)), 2),
                "avg_ms": round(float(np.mean(lats)), 2),
                "prompt_tokens": sum(int(x["prompt_tokens"] or 0) for x in items),
                "completion_tokens": sum(int(x["completion_tokens"] or 0) for x in items),
                "total_tokens": sum(int(x["total_tokens"] or 0) for x in items),
                "nli_pairs": sum(int(x["nli_pairs_evaluated"] or 0) for x in items),
                "llm_conflict_tokens_saved": sum(int(x["llm_conflict_tokens_saved"] or 0) for x in items),
            }

        denom = total_tokens + total_saved
        token_savings_pct = round((100.0 * total_saved / denom), 2) if denom > 0 else 0.0

        rss_mb, mps_mb = get_memory_mb()
        active_device = resolve_device(settings.ml_device)

        model_manifest = {
            "embedding_model": settings.embedding_model_name,
            "embedding_dim": settings.embedding_dim,
            "nli_model": settings.nli_model_name,
            "nli_device": active_device,
            "nli_dtype": "float32",
            "llm_provider": llm_provider or settings.resolved_llm_provider,
            "llm_model": llm_model or settings.active_llm_model,
            "vector_index": "FAISS IndexFlatIP (384-dim L2-normalized)",
            "lexical_index": "BM25Okapi + RRF (k=60)",
            "graph_engine": "SQLite WAL + NetworkX MultiDiGraph/DiGraph",
            "hardware": f"{platform.system()} {platform.machine()}",
        }

        checklist_markdown = self._build_checklist_markdown(
            stage_metrics=stage_metrics,
            total_prompt=total_prompt,
            total_completion=total_completion,
            total_tokens=total_tokens,
            total_nli_pairs=total_nli_pairs,
            total_saved=total_saved,
            token_savings_pct=token_savings_pct,
            rss_mb=rss_mb,
            mps_mb=mps_mb,
            manifest=model_manifest,
        )

        return {
            "event_count": len(rows),
            "stages": stage_metrics,
            "scenarios": by_scenario,
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "total_tokens": total_tokens,
            "total_nli_pairs": total_nli_pairs,
            "llm_conflict_tokens_saved": total_saved,
            "token_savings_pct": token_savings_pct,
            "rss_mb": rss_mb,
            "mps_mb": mps_mb,
            "model_manifest": model_manifest,
            "checklist_markdown": checklist_markdown,
        }

    @staticmethod
    def _build_checklist_markdown(
        stage_metrics: dict[str, dict[str, Any]],
        total_prompt: int,
        total_completion: int,
        total_tokens: int,
        total_nli_pairs: int,
        total_saved: int,
        token_savings_pct: float,
        rss_mb: float,
        mps_mb: float,
        manifest: dict[str, Any],
    ) -> str:
        lines = [
            "## SpectoV SNH'26 AI Track Mandatory Checklist — MemoryMesh (`SNH-AI-03`)",
            "",
            "### 1. Model & Retrieval Manifest",
            f"- **Embeddings:** `{manifest['embedding_model']}` ({manifest['embedding_dim']}-dim L2-normalized)",
            f"- **Local Conflict NLI:** `{manifest['nli_model']}` (`{manifest['nli_device']}`, `{manifest['nli_dtype']}`, **0 LLM tokens**)",
            f"- **LLM Extraction / QA:** `{manifest['llm_provider']}` / `{manifest['llm_model']}`",
            f"- **Hybrid Retrieval:** {manifest['vector_index']} + {manifest['lexical_index']}",
            f"- **Graph & Persistence:** {manifest['graph_engine']}",
            "",
            "### 2. Token Efficiency & Local NLI Savings",
            f"- **Total LLM Tokens Used:** `{total_tokens}` (prompt: `{total_prompt}`, completion: `{total_completion}`)",
            f"- **Bidirectional NLI Pairs Evaluated Locally:** `{total_nli_pairs}`",
            f"- **LLM Conflict Tokens Saved (@350 tok/pair):** `{total_saved}`",
            f"- **Conflict-Checking Token Savings:** **`{token_savings_pct}%`**",
            "",
            "### 3. Hardware & Memory Footprint",
            f"- **Host:** `{manifest['hardware']}` | **Active ML Device:** `{manifest['nli_device']}`",
            f"- **Process RSS RAM:** `{rss_mb} MB` | **MPS Allocated:** `{mps_mb} MB`",
            "",
            "### 4. Stage Latency Breakdown (p50 / p95)",
            "| Stage | Calls | p50 (ms) | p95 (ms) | Avg (ms) | Tokens | NLI Pairs |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        if stage_metrics:
            for stage, m in stage_metrics.items():
                lines.append(
                    f"| `{stage}` | {m['count']} | {m['p50_ms']} | {m['p95_ms']} | "
                    f"{m['avg_ms']} | {m['total_tokens']} | {m['nli_pairs']} |"
                )
        else:
            lines.append("| *(no telemetry recorded yet)* | 0 | 0.0 | 0.0 | 0.0 | 0 | 0 |")
        return "\n".join(lines)

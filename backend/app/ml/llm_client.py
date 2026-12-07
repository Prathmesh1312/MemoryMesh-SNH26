"""Provider-agnostic LLMClient supporting Ollama (local), Groq, and Gemini with deterministic fallbacks."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Optional

import httpx

from app.config import LLMProviderName, settings
from app.db import utc_now_iso
from app.engine.revision import parse_iso_utc
from app.models import (
    ClaimExtractionResult,
    DepType,
    EntityType,
    ExtractedClaim,
    ExtractedDependency,
    PredicateCardinality,
)

logger = logging.getLogger(__name__)

VALID_PROVIDERS: tuple[str, ...] = ("ollama", "groq", "gemini")

EXTRACTION_SYSTEM_PROMPT = """You are a precise structured knowledge extractor for an AI memory engine (MemoryMesh).
Extract atomic, canonical factual claims from the input text.
Return STRICT JSON matching this schema:
{
  "claims": [
    {
      "subject": "canonical-entity-name (e.g. server-a, payments-api, billing-worker)",
      "subject_type": "SERVICE | SERVER | RUNTIME | DATABASE | POLICY | INCIDENT | OTHER",
      "predicate": "normalized_snake_case (e.g. uses_runtime, uses_database, rate_limit, deployed_on, requires, depends_on, incident_status)",
      "predicate_cardinality": "SINGLE_VALUED | MULTI_VALUED",
      "object_text": "exact value or target (e.g. Python 3.12, PostgreSQL 16, 800 req/s)",
      "object_entity": "optional entity name if object is a graph node (else null)",
      "object_entity_type": "optional EntityType or null",
      "claim_text": "concise canonical declarative sentence suitable for NLI comparison",
      "context_scope": {"env": "prod|staging|dev", "region": "eu-west-1|us-east-1"},
      "t_valid_from": "optional ISO-8601 UTC timestamp if explicitly mentioned, else null",
      "extraction_conf": 0.95,
      "dependencies": [
        {
          "upstream_subject": "depended-upon entity",
          "upstream_predicate": "optional predicate e.g. uses_runtime",
          "dep_type": "REQUIRES | DEPENDS_ON | DEPLOYED_ON | DERIVED_FROM | COMPATIBLE_WITH",
          "condition_expr": "optional version constraint e.g. python <= 3.11",
          "strength": 1.0
        }
      ]
    }
  ]
}
Rules:
- Extract ONLY facts explicitly stated in the text.
- Use lowercase hyphenated names for infrastructure services/servers when possible (e.g., server-a, payments-api).
- Include context_scope keys only when mentioned or provided as defaults.
- Return valid JSON only, no markdown fences or commentary."""


def _strip_json_fences(raw: str) -> str:
    """Strip markdown code fences and isolate the outermost JSON object."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _coerce_entity_type(val: Any) -> EntityType:
    if isinstance(val, EntityType):
        return val
    s = str(val or "SERVICE").strip().upper()
    try:
        return EntityType(s)
    except ValueError:
        return EntityType.OTHER


def _coerce_dep_type(val: Any) -> DepType:
    if isinstance(val, DepType):
        return val
    s = str(val or "DEPENDS_ON").strip().upper()
    try:
        return DepType(s)
    except ValueError:
        return DepType.DEPENDS_ON


def _coerce_cardinality(val: Any) -> PredicateCardinality:
    if isinstance(val, PredicateCardinality):
        return val
    s = str(val or "SINGLE_VALUED").strip().upper()
    try:
        return PredicateCardinality(s)
    except ValueError:
        return PredicateCardinality.SINGLE_VALUED


def _detect_scope_from_text(text: str) -> dict[str, str]:
    """Heuristically extract env/region scope tokens from raw text."""
    low = text.lower()
    scope: dict[str, str] = {}
    if re.search(r"\bstaging\b", low):
        scope["env"] = "staging"
    elif re.search(r"\bprod(?:uction)?\b", low):
        scope["env"] = "prod"
    elif re.search(r"\bdev(?:elopment)?\b", low):
        scope["env"] = "dev"

    region_match = re.search(r"\b((?:eu|us|ap)-(?:west|east|north|south|central|southeast|northeast)-\d+)\b", low)
    if region_match:
        scope["region"] = region_match.group(1)
    return scope


def _fallback_extract_claims(
    text: str,
    default_valid_from: str,
    default_context: Optional[dict[str, str]] = None,
) -> list[ExtractedClaim]:
    """Deterministic regex-based fallback claim extractor so demos and tests never crash."""
    clean = " ".join((text or "").strip().split())
    if not clean:
        return []

    scope = dict(default_context or {})
    for k, v in _detect_scope_from_text(clean).items():
        scope.setdefault(k, v)

    # Strip conversational rumour prefixes for subject detection
    stripped = re.sub(
        r"^(?:heard|rumor|fyi|update|alert|notice|breaking|apparently|someone said)\s*[:,-]?\s*(?:that\s+)?",
        "",
        clean,
        flags=re.IGNORECASE,
    ).strip()

    # Pattern 1: "<subj> deployed on <obj>"
    m = re.search(
        r"\b([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})\s+(?:is\s+)?deployed\s+on\s+([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})",
        stripped,
        flags=re.IGNORECASE,
    )
    if m:
        subj, obj = m.group(1), m.group(2)
        return [
            ExtractedClaim(
                subject=subj,
                subject_type=EntityType.SERVICE,
                predicate="deployed_on",
                predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                object_text=obj,
                object_entity=obj,
                object_entity_type=EntityType.SERVER,
                claim_text=f"{subj} is deployed on {obj}.",
                context_scope=scope,
                t_valid_from=default_valid_from,
                extraction_conf=0.88,
                dependencies=[
                    ExtractedDependency(
                        upstream_subject=obj,
                        upstream_predicate="uses_runtime",
                        dep_type=DepType.DEPLOYED_ON,
                        strength=1.0,
                    )
                ],
            )
        ]

    # Pattern 2: "<subj> depends on <obj>"
    m = re.search(
        r"\b([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})\s+depends\s+on\s+([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})",
        stripped,
        flags=re.IGNORECASE,
    )
    if m:
        subj, obj = m.group(1), m.group(2)
        return [
            ExtractedClaim(
                subject=subj,
                subject_type=EntityType.SERVICE,
                predicate="depends_on",
                predicate_cardinality=PredicateCardinality.MULTI_VALUED,
                object_text=obj,
                object_entity=obj,
                object_entity_type=EntityType.SERVICE,
                claim_text=f"{subj} depends on {obj}.",
                context_scope=scope,
                t_valid_from=default_valid_from,
                extraction_conf=0.88,
                dependencies=[
                    ExtractedDependency(
                        upstream_subject=obj,
                        dep_type=DepType.DEPENDS_ON,
                        strength=1.0,
                    )
                ],
            )
        ]

    # Pattern 3: "<subj> requires <obj>" (optionally with parenthesized condition like "(Python <= 3.11)")
    m = re.search(
        r"\b([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})\s+requires\s+([^.;]+)",
        stripped,
        flags=re.IGNORECASE,
    )
    if m:
        subj, obj = m.group(1), m.group(2).strip()
        cond_match = re.search(r"\(([^)]*(?:<=|>=|<|>|==)\s*[\d.]+[^)]*)\)", obj)
        cond_expr = cond_match.group(1).strip() if cond_match else None
        return [
            ExtractedClaim(
                subject=subj,
                subject_type=EntityType.SERVICE,
                predicate="requires",
                predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                object_text=obj,
                claim_text=f"{subj} requires {obj}.",
                context_scope=scope,
                t_valid_from=default_valid_from,
                extraction_conf=0.88,
                dependencies=(
                    [
                        ExtractedDependency(
                            upstream_subject=subj,
                            dep_type=DepType.REQUIRES,
                            condition_expr=cond_expr,
                            strength=1.0,
                        )
                    ]
                    if cond_expr
                    else []
                ),
            )
        ]

    # Pattern 4: "<subj> rate limit (is|raised to|set to|must stay|locked to|config locked to) <val>"
    m = re.search(
        r"\b([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})\s+(?:config\s+)?rate[\s_-]?limit\s+"
        r"(?:is|was|raised\s+to|set\s+to|must\s+stay|locked\s+to|changed\s+to|updated\s+to)?\s*"
        r"(\d+\s*(?:req/s|rps|requests/sec|qps))",
        stripped,
        flags=re.IGNORECASE,
    )
    if m:
        subj, val = m.group(1), m.group(2).strip()
        return [
            ExtractedClaim(
                subject=subj,
                subject_type=EntityType.SERVICE,
                predicate="rate_limit",
                predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                object_text=val,
                claim_text=f"{subj} rate limit is {val}.",
                context_scope=scope,
                t_valid_from=default_valid_from,
                extraction_conf=0.90,
            )
        ]

    # Pattern 5: "<subj> (runs|ran|uses|upgraded to|rolled back to|migrated to) <runtime/db/sdk>"
    m = re.search(
        r"\b([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})\s+"
        r"(?:was\s+)?(runs|ran|uses|used|upgraded\s+to|was\s+upgraded\s+to|rolled\s+back\s+to|migrated\s+to)\s+"
        r"([A-Za-z][A-Za-z0-9._+\-/ ]{1,45}?)(?:\s+(?:on|in|via|overnight|for)\b|[.,;](?:\s|$)|$)",
        stripped,
        flags=re.IGNORECASE,
    )
    if m:
        subj, verb, obj = m.group(1), m.group(2).lower(), m.group(3).strip()
        obj_low = obj.lower()
        if any(db_kw in obj_low for db_kw in ("postgres", "mysql", "redis", "mongo", "sqlite", "mariadb", "dynamo")):
            predicate = "uses_database"
            subj_type = EntityType.SERVICE
        elif "sdk" in obj_low or "migrated" in verb:
            predicate = "requires"
            subj_type = EntityType.SERVICE
        else:
            predicate = "uses_runtime"
            subj_type = EntityType.SERVER if "server" in subj.lower() else EntityType.SERVICE
        return [
            ExtractedClaim(
                subject=subj,
                subject_type=subj_type,
                predicate=predicate,
                predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                object_text=obj,
                claim_text=f"{subj} uses {obj}.",
                context_scope=scope,
                t_valid_from=default_valid_from,
                extraction_conf=0.88,
            )
        ]

    # Pattern 6: Generic "<subj> is/has <obj>"
    m = re.search(
        r"\b([a-zA-Z0-9][a-zA-Z0-9._-]{1,40})\s+(?:is|are|has|was)\s+([^.;]{2,80})",
        stripped,
        flags=re.IGNORECASE,
    )
    if m:
        subj, obj = m.group(1), m.group(2).strip()
        return [
            ExtractedClaim(
                subject=subj,
                subject_type=EntityType.OTHER,
                predicate="has_attribute",
                predicate_cardinality=PredicateCardinality.SINGLE_VALUED,
                object_text=obj,
                claim_text=clean,
                context_scope=scope,
                t_valid_from=default_valid_from,
                extraction_conf=0.75,
            )
        ]

    # Final catch-all: preserve full sentence as a single claim
    first_token = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9._-]{1,40}", stripped)
    subj = first_token[0] if first_token else "system"
    return [
        ExtractedClaim(
            subject=subj,
            subject_type=EntityType.OTHER,
            predicate="stated_fact",
            predicate_cardinality=PredicateCardinality.MULTI_VALUED,
            object_text=clean[:160],
            claim_text=clean,
            context_scope=scope,
            t_valid_from=default_valid_from,
            extraction_conf=0.70,
        )
    ]


def _fallback_answer_query(query: str, context_block: str) -> str:
    """Grounded deterministic fallback QA response when no LLM provider is reachable."""
    lines = [ln.strip() for ln in (context_block or "").splitlines() if ln.strip()]
    if not lines:
        return f"No verified memory records were found to answer: {query}"

    active_lines: list[str] = []
    conflict_lines: list[str] = []
    cascade_lines: list[str] = []
    other_lines: list[str] = []

    section = "other"
    for ln in lines:
        upper = ln.upper()
        if "VERIFIED ACTIVE FACTS" in upper:
            section = "active"
            continue
        if "UNRESOLVED CONFLICTS" in upper:
            section = "conflict"
            continue
        if "CASCADE-IMPACTED" in upper or "CASCADE WARNINGS" in upper:
            section = "cascade"
            continue
        if "FILTERED OUT" in upper:
            section = "filtered"
            continue
        if ln.startswith("[") and ln.endswith("]"):
            continue

        if section == "active":
            active_lines.append(ln)
        elif section == "conflict":
            conflict_lines.append(ln)
        elif section == "cascade":
            cascade_lines.append(ln)
        elif section == "other":
            other_lines.append(ln)

    parts: list[str] = []
    if active_lines:
        parts.append("Based on verified active memory:\n" + "\n".join(active_lines[:6]))
    elif other_lines:
        parts.append("Based on retrieved context:\n" + "\n".join(other_lines[:5]))
    else:
        parts.append("No active facts matched the query.")

    if conflict_lines:
        parts.append("Unresolved conflicts detected (both sides reported):\n" + "\n".join(conflict_lines[:4]))
    if cascade_lines:
        parts.append("Cascade impact warnings:\n" + "\n".join(cascade_lines[:4]))

    return "\n\n".join(parts)


class LLMClient:
    """Runtime-switchable LLM client supporting 'ollama', 'groq', and 'gemini'."""

    def __init__(self, provider: Optional[str] = None) -> None:
        initial = (provider or settings.resolved_llm_provider).strip().lower()
        if initial not in VALID_PROVIDERS:
            initial = "ollama"
        self._provider: LLMProviderName = initial  # type: ignore[assignment]
        self._model_overrides: dict[str, str] = {}

    def _current_model(self, provider: Optional[str] = None) -> str:
        prov = provider or self._provider
        if prov in self._model_overrides:
            return self._model_overrides[prov]
        if prov == "groq":
            return settings.groq_model
        if prov == "gemini":
            return settings.gemini_model
        return settings.ollama_model

    def set_provider(self, provider: str, model: Optional[str] = None) -> dict[str, Any]:
        """Switch active LLM provider at runtime ('ollama', 'groq', or 'gemini')."""
        prov = (provider or "").strip().lower()
        if prov not in VALID_PROVIDERS:
            raise ValueError(f"Unsupported provider '{provider}'. Choose one of {VALID_PROVIDERS}.")
        self._provider = prov  # type: ignore[assignment]
        if model:
            self._model_overrides[prov] = model.strip()
        return self.get_active_provider()

    def get_active_provider(self) -> dict[str, Any]:
        """Return active provider, model, and availability flags for all supported providers."""
        return {
            "provider": self._provider,
            "model": self._current_model(),
            "available_providers": {
                "ollama": {
                    "configured": True,
                    "base_url": settings.ollama_base_url,
                    "model": self._current_model("ollama"),
                },
                "groq": {
                    "configured": bool(settings.groq_api_key and settings.groq_api_key.strip()),
                    "model": self._current_model("groq"),
                },
                "gemini": {
                    "configured": bool(settings.gemini_api_key and settings.gemini_api_key.strip()),
                    "model": self._current_model("gemini"),
                },
            },
        }

    # -------------------------------------------------------------------------
    # Provider Dispatch Helpers
    # -------------------------------------------------------------------------

    def _call_ollama(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
    ) -> tuple[str, int, int, str]:
        base = settings.ollama_base_url.rstrip("/")
        url = f"{base}/api/chat"
        models_to_try = [self._current_model("ollama")]
        if settings.ollama_fallback_model and settings.ollama_fallback_model not in models_to_try:
            models_to_try.append(settings.ollama_fallback_model)

        last_err: Optional[Exception] = None
        for model_name in models_to_try:
            payload: dict[str, Any] = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.0},
            }
            if json_mode:
                payload["format"] = "json"
            try:
                is_local = "localhost" in base or "127.0.0.1" in base
                with httpx.Client(timeout=settings.ollama_timeout_sec, trust_env=not is_local) as client:
                    resp = client.post(url, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                content = (data.get("message") or {}).get("content", "")
                prompt_toks = int(data.get("prompt_eval_count") or 0)
                comp_toks = int(data.get("eval_count") or 0)
                return content, prompt_toks, comp_toks, model_name
            except Exception as exc:
                last_err = exc
                logger.warning("Ollama call failed for model=%s: %s", model_name, exc)

        raise RuntimeError(f"Ollama request failed: {last_err}")

    def _call_groq(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
    ) -> tuple[str, int, int, str]:
        if not settings.groq_api_key or not settings.groq_api_key.strip():
            raise RuntimeError("GROQ_API_KEY is not configured")
        from groq import Groq

        model_name = self._current_model("groq")
        client = Groq(api_key=settings.groq_api_key)
        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.0,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = client.chat.completions.create(**kwargs)
        content = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        prompt_toks = int(getattr(usage, "prompt_tokens", 0) or 0)
        comp_toks = int(getattr(usage, "completion_tokens", 0) or 0)
        return content, prompt_toks, comp_toks, model_name

    def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
        response_schema: Any = None,
    ) -> tuple[str, int, int, str]:
        if not settings.gemini_api_key or not settings.gemini_api_key.strip():
            raise RuntimeError("GEMINI_API_KEY is not configured")
        from google import genai
        from google.genai import types

        model_name = self._current_model("gemini")
        client = genai.Client(api_key=settings.gemini_api_key)
        cfg_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": 0.0,
        }
        if json_mode:
            cfg_kwargs["response_mime_type"] = "application/json"
            if response_schema is not None:
                cfg_kwargs["response_schema"] = response_schema
        try:
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        except Exception:
            pass

        resp = client.models.generate_content(
            model=model_name,
            contents=user_prompt,
            config=types.GenerateContentConfig(**cfg_kwargs),
        )
        content = getattr(resp, "text", "") or ""
        usage = getattr(resp, "usage_metadata", None)
        prompt_toks = int(getattr(usage, "prompt_token_count", 0) or 0)
        comp_toks = int(getattr(usage, "candidates_token_count", 0) or 0)
        return content, prompt_toks, comp_toks, model_name

    def _resolve_call_provider(self, provider: Optional[str] = None) -> str:
        if provider:
            cand = provider.strip().lower()
            if cand in VALID_PROVIDERS:
                return cand
        return self._provider

    def _dispatch(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
        response_schema: Any = None,
        provider: Optional[str] = None,
    ) -> tuple[str, int, int, str]:
        active_prov = self._resolve_call_provider(provider)
        if active_prov == "groq":
            return self._call_groq(system_prompt, user_prompt, json_mode=json_mode)
        if active_prov == "gemini":
            return self._call_gemini(
                system_prompt,
                user_prompt,
                json_mode=json_mode,
                response_schema=response_schema,
            )
        return self._call_ollama(system_prompt, user_prompt, json_mode=json_mode)

    # -------------------------------------------------------------------------
    # Public Contract Methods
    # -------------------------------------------------------------------------

    def extract_claims(
        self,
        text: str,
        default_valid_from: Optional[str] = None,
        default_context: Optional[dict[str, str]] = None,
        provider: Optional[str] = None,
    ) -> tuple[list[ExtractedClaim], dict[str, Any]]:
        """Extract structured atomic claims from raw text, with deterministic fallback."""
        t0 = time.perf_counter()
        active_prov = self._resolve_call_provider(provider)
        safe_default_valid_from = default_valid_from or utc_now_iso()
        ctx_hint = json.dumps(default_context or {}, sort_keys=True)
        user_prompt = (
            f"Default valid_from timestamp: {safe_default_valid_from}\n"
            f"Default context_scope: {ctx_hint}\n"
            f"Input text:\n{text}"
        )

        prompt_toks = 0
        comp_toks = 0
        used_model = self._current_model(active_prov)
        fallback_used = False
        claims: list[ExtractedClaim] = []

        try:
            raw_content, prompt_toks, comp_toks, used_model = self._dispatch(
                system_prompt=EXTRACTION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                json_mode=True,
                response_schema=ClaimExtractionResult,
                provider=active_prov,
            )
            cleaned_json = _strip_json_fences(raw_content)
            parsed = json.loads(cleaned_json)
            raw_claims = parsed.get("claims", []) if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])

            for item in raw_claims:
                if not isinstance(item, dict):
                    continue
                subj = str(item.get("subject") or "").strip()
                pred = str(item.get("predicate") or "stated_fact").strip().lower().replace(" ", "_")
                obj_text = str(item.get("object_text") or "").strip()
                claim_text = str(item.get("claim_text") or f"{subj} {pred} {obj_text}").strip()
                if not subj or not obj_text:
                    continue

                raw_scope = item.get("context_scope")
                scope: dict[str, str] = {}
                if isinstance(default_context, dict):
                    scope.update({str(k): str(v) for k, v in default_context.items() if v is not None})
                if isinstance(raw_scope, dict):
                    scope.update({str(k): str(v) for k, v in raw_scope.items() if v is not None})

                deps: list[ExtractedDependency] = []
                for dep in item.get("dependencies") or []:
                    if isinstance(dep, dict) and dep.get("upstream_subject"):
                        deps.append(
                            ExtractedDependency(
                                upstream_subject=str(dep["upstream_subject"]).strip(),
                                upstream_predicate=dep.get("upstream_predicate"),
                                dep_type=_coerce_dep_type(dep.get("dep_type")),
                                condition_expr=dep.get("condition_expr"),
                                strength=float(dep.get("strength", 1.0)),
                            )
                        )

                raw_valid_from = item.get("t_valid_from")
                valid_from = safe_default_valid_from
                if isinstance(raw_valid_from, str) and raw_valid_from.strip():
                    try:
                        parse_iso_utc(raw_valid_from.strip())
                        valid_from = raw_valid_from.strip()
                    except (ValueError, TypeError):
                        valid_from = safe_default_valid_from

                claims.append(
                    ExtractedClaim(
                        subject=subj,
                        subject_type=_coerce_entity_type(item.get("subject_type")),
                        predicate=pred,
                        predicate_cardinality=_coerce_cardinality(item.get("predicate_cardinality")),
                        object_text=obj_text,
                        object_entity=item.get("object_entity") or None,
                        object_entity_type=(
                            _coerce_entity_type(item["object_entity_type"])
                            if item.get("object_entity_type")
                            else None
                        ),
                        claim_text=claim_text,
                        context_scope=scope,
                        t_valid_from=valid_from,
                        extraction_conf=min(1.0, max(0.0, float(item.get("extraction_conf", 0.95)))),
                        dependencies=deps,
                    )
                )

            if not claims:
                raise ValueError("LLM returned zero valid claims")
        except Exception as exc:
            logger.warning("LLM extract_claims failed (%s); using deterministic fallback parser", exc)
            fallback_used = True
            claims = _fallback_extract_claims(text, safe_default_valid_from, default_context)

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        usage = {
            "prompt_tokens": prompt_toks,
            "completion_tokens": comp_toks,
            "total_tokens": prompt_toks + comp_toks,
            "latency_ms": latency_ms,
            "model": f"{used_model}:fallback" if fallback_used else used_model,
            "provider": active_prov,
            "fallback_used": fallback_used,
        }
        return claims, usage

    def answer_query(
        self,
        query: str,
        context_block: str,
        system_prompt: str,
        provider: Optional[str] = None,
    ) -> tuple[str, dict[str, Any]]:
        """Generate a grounded QA answer given retrieved context, with deterministic fallback."""
        t0 = time.perf_counter()
        active_prov = self._resolve_call_provider(provider)
        user_prompt = f"Context:\n{context_block}\n\nQuestion:\n{query}"

        prompt_toks = 0
        comp_toks = 0
        used_model = self._current_model(active_prov)
        fallback_used = False

        try:
            answer, prompt_toks, comp_toks, used_model = self._dispatch(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                json_mode=False,
                provider=active_prov,
            )
            answer = answer.strip()
            if not answer:
                raise ValueError("Empty LLM response")
        except Exception as exc:
            logger.warning("LLM answer_query failed (%s); using grounded deterministic fallback", exc)
            fallback_used = True
            answer = _fallback_answer_query(query, context_block)

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        usage = {
            "prompt_tokens": prompt_toks,
            "completion_tokens": comp_toks,
            "total_tokens": prompt_toks + comp_toks,
            "latency_ms": latency_ms,
            "model": f"{used_model}:fallback" if fallback_used else used_model,
            "provider": active_prov,
            "fallback_used": fallback_used,
        }
        return answer, usage

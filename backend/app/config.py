"""Configuration settings and deterministic RevisionConfig for MemoryMesh."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProviderName = Literal["ollama", "groq", "gemini"]

# Unified 5-tier Beta trust priors (alpha + beta = 20.0; tau = alpha / (alpha + beta))
SOURCE_TIER_PRIORS: dict[str, tuple[float, float]] = {
    "VERIFIED_SYSTEM": (19.0, 1.0),     # tau = 0.950
    "AUTHORITATIVE_DOC": (17.5, 2.5),   # tau = 0.875
    "HUMAN_EXPERT": (16.0, 4.0),        # tau = 0.800
    "USER_CHAT": (12.0, 8.0),           # tau = 0.600
    "UNVERIFIED_RUMOR": (5.0, 15.0),    # tau = 0.250
}


@dataclass(frozen=True)
class RevisionConfig:
    """Deterministic thresholds for Hansson R0-R8 belief revision, Subjective Logic, and ATMS cascade."""

    # Bi-temporal window (1 hour)
    contemporaneous_window_sec: int = 3600

    # R2: REINFORCE thresholds
    entail_reinforce_min: float = 0.72
    contra_reinforce_max: float = 0.30

    # R3: MODIFY thresholds
    contra_modify_narrowing_min: float = 0.60
    entail_rev_modify_min: float = 0.75
    contra_modify_refine_max: float = 0.65

    # Core contradiction threshold & structural clash boost
    contra_threshold: float = 0.65
    structural_clash_contra_floor: float = 0.85

    # R4: REJECT (Hansson non-prioritized rejection of low-trust rumors)
    rumor_trust_max: float = 0.35
    rumor_authority_margin_max: float = -0.25

    # R6: REPLACE thresholds
    replace_newer_margin_min: float = -0.15
    replace_contemp_margin_min: float = 0.20

    # R7: FLAG_CONFLICT thresholds & mutual disbelief penalty
    conflict_contemp_margin_abs_max: float = 0.20
    conflict_newer_margin_min: float = -0.25
    conflict_newer_margin_max: float = -0.15
    conflict_mutual_disbelief: float = 1.5

    # Jøsang Subjective Logic parameters (W = 2.0, a = 0.5, k_unit = 4.0)
    sl_prior_weight: float = 2.0
    sl_base_rate: float = 0.5
    sl_unit_evidence: float = 4.0
    authority_opinion_weight: float = 0.65
    authority_source_weight: float = 0.35

    # ATMS Bounded-BFS Dependency Cascade
    cascade_max_depth: int = 4
    cascade_disbelief_base: float = 2.0
    cascade_decay: float = 0.8

    # Hybrid Candidate & QA Retrieval
    retrieval_top_k: int = 8
    retrieval_rrf_k: int = 60
    retrieval_cosine_floor: float = 0.62

    # 4-Stage Entity Canonicalizer
    canonicalizer_cosine_auto_merge: float = 0.86
    canonicalizer_cosine_gray_min: float = 0.75
    canonicalizer_rapidfuzz_min: float = 88.0

    # Telemetry token savings multiplier (vs LLM-only conflict checking)
    llm_tokens_per_nli_pair_saved: int = 350


# Locate repo root (.env may live in repo root or backend/)
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT / ".env"), str(_BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- LLM Providers (ollama | groq | gemini) ---
    llm_provider: Optional[str] = Field(
        default=None,
        description="Explicit LLM provider override: 'ollama', 'groq', or 'gemini'.",
    )

    # Local Ollama (default when no cloud API key is configured)
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="qwen2.5:7b")
    ollama_fallback_model: str = Field(default="llama3.2:1b")
    ollama_timeout_sec: float = Field(default=60.0)

    # Groq Cloud
    groq_api_key: Optional[str] = Field(default=None)
    groq_model: str = Field(default="llama-3.3-70b-versatile")

    # Google Gemini
    gemini_api_key: Optional[str] = Field(default=None)
    gemini_model: str = Field(default="gemini-2.5-flash")

    # --- Local ML Models ---
    ml_device: str = Field(default="auto", description="'auto', 'mps', or 'cpu'")
    nli_model_name: str = Field(default="MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli")
    nli_fallback_model_name: str = Field(default="cross-encoder/nli-deberta-v3-small")
    embedding_model_name: str = Field(default="BAAI/bge-small-en-v1.5")
    embedding_dim: int = Field(default=384)
    nli_batch_size: int = Field(default=16)

    # --- Storage ---
    db_path: str = Field(default=str(_BACKEND_DIR / "data" / "memorymesh.db"))

    # --- API Server ---
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @property
    def resolved_llm_provider(self) -> LLMProviderName:
        """Resolve active LLM provider.

        Priority:
        1. Explicit LLM_PROVIDER env var if valid ('ollama', 'groq', 'gemini').
        2. 'groq' if GROQ_API_KEY is set.
        3. 'gemini' if GEMINI_API_KEY is set.
        4. 'ollama' (100% local default when no cloud API key is set).
        """
        if self.llm_provider:
            val = self.llm_provider.strip().lower()
            if val in ("ollama", "groq", "gemini"):
                return val  # type: ignore[return-value]
        if self.groq_api_key and self.groq_api_key.strip():
            return "groq"
        if self.gemini_api_key and self.gemini_api_key.strip():
            return "gemini"
        return "ollama"

    @property
    def active_llm_model(self) -> str:
        """Return the configured model ID for the resolved LLM provider."""
        provider = self.resolved_llm_provider
        if provider == "groq":
            return self.groq_model
        if provider == "gemini":
            return self.gemini_model
        return self.ollama_model

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.db_path)
        if not p.is_absolute():
            p = _REPO_ROOT / p
        return p


settings = Settings()
revision_config = RevisionConfig()

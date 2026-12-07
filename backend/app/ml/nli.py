"""Local bidirectional DeBERTa-v3 NLI scorer (fp32 on MPS/CPU, dynamic id2label mapping)."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Optional

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import torch
import torch.nn.functional as F

from app.config import settings
from app.ml.embeddings import resolve_device

logger = logging.getLogger(__name__)


@dataclass
class NLIScore:
    """Bidirectional NLI probabilities between an existing claim and an incoming claim."""

    p_entail: float
    p_contra: float
    p_neutral: float
    fwd_entail: float
    fwd_contra: float
    rev_entail: float
    rev_contra: float
    latency_ms: float

    # Convenient aliases matching NLIScoreDetail field names
    @property
    def p_entail_fwd(self) -> float:
        return self.fwd_entail

    @property
    def p_contra_fwd(self) -> float:
        return self.fwd_contra

    @property
    def p_entail_rev(self) -> float:
        return self.rev_entail

    @property
    def p_contra_rev(self) -> float:
        return self.rev_contra


class NLIScorer:
    """Zero-LLM-token bidirectional NLI conflict detector using DeBERTa-v3-base-mnli-fever-anli."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        fallback_model_name: Optional[str] = None,
        device: Optional[str] = None,
        batch_size: Optional[int] = None,
        max_length: int = 256,
    ) -> None:
        self.model_name = model_name or settings.nli_model_name
        self.fallback_model_name = fallback_model_name or settings.nli_fallback_model_name
        self._device = resolve_device(device or settings.ml_device)
        self.batch_size = batch_size or settings.nli_batch_size
        self.max_length = max_length

        self._tokenizer = None
        self._model = None
        self._entail_idx: int = 0
        self._neutral_idx: int = 1
        self._contra_idx: int = 2

    @property
    def device(self) -> str:
        return self._device

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _resolve_label_indices(self) -> None:
        """Dynamically inspect model.config.id2label so label indices are never hardcoded."""
        id2label = getattr(self._model.config, "id2label", None)
        if not id2label:
            raise ValueError(f"Model {self.model_name} has no id2label mapping in config.")

        entail_idx: Optional[int] = None
        contra_idx: Optional[int] = None
        neutral_idx: Optional[int] = None

        for raw_idx, raw_label in id2label.items():
            idx = int(raw_idx)
            label = str(raw_label).strip().lower()
            if "entail" in label:
                entail_idx = idx
            elif "contra" in label:
                contra_idx = idx
            elif "neutral" in label:
                neutral_idx = idx

        if entail_idx is None or contra_idx is None or neutral_idx is None:
            raise ValueError(f"Unable to map NLI labels from id2label={id2label}")

        self._entail_idx = entail_idx
        self._contra_idx = contra_idx
        self._neutral_idx = neutral_idx
        logger.info(
            "NLI label mapping for %s: entail=%d, neutral=%d, contra=%d (id2label=%s)",
            self.model_name,
            self._entail_idx,
            self._neutral_idx,
            self._contra_idx,
            id2label,
        )

    def load(self) -> None:
        """Load tokenizer and sequence classification model in strict float32."""
        if self._model is not None:
            return
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        candidates = [self.model_name]
        if self.fallback_model_name and self.fallback_model_name != self.model_name:
            candidates.append(self.fallback_model_name)

        last_err: Optional[Exception] = None
        for name in candidates:
            try:
                logger.info("Loading NLI model %s on device=%s (float32)", name, self._device)
                tokenizer = AutoTokenizer.from_pretrained(name)
                model = AutoModelForSequenceClassification.from_pretrained(name, dtype=torch.float32)
                model.eval()
                try:
                    model.to(self._device)
                except Exception as move_err:
                    logger.warning("Failed to move %s to %s (%s); using CPU", name, self._device, move_err)
                    self._device = "cpu"
                    model.to("cpu")
                self._tokenizer = tokenizer
                self._model = model
                self.model_name = name
                self._resolve_label_indices()
                return
            except Exception as exc:
                logger.warning("Failed to load NLI model %s: %s", name, exc)
                last_err = exc

        raise RuntimeError(f"Could not load any NLI model: {last_err}")

    def _ensure_loaded(self) -> None:
        if self._model is None:
            self.load()

    def _forward_pairs(self, premise_hypothesis_pairs: list[tuple[str, str]]) -> list[tuple[float, float, float]]:
        """Run batched fp32 forward pass returning (p_entail, p_neutral, p_contra) per pair."""
        self._ensure_loaded()
        results: list[tuple[float, float, float]] = []

        for start in range(0, len(premise_hypothesis_pairs), self.batch_size):
            chunk = premise_hypothesis_pairs[start : start + self.batch_size]
            premises = [p for p, _ in chunk]
            hypotheses = [h for _, h in chunk]

            encoded = self._tokenizer(
                premises,
                hypotheses,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt",
            )

            try:
                inputs = {k: v.to(self._device) for k, v in encoded.items()}
                with torch.no_grad():
                    logits = self._model(**inputs).logits
                    probs = F.softmax(logits.float(), dim=-1)
                if torch.isnan(probs).any():
                    raise RuntimeError("NaN detected in NLI softmax output on MPS")
                probs_cpu = probs.cpu().tolist()
            except RuntimeError as exc:
                if self._device != "cpu":
                    logger.warning("MPS NLI forward error (%s); switching NLI scorer to CPU", exc)
                    self._device = "cpu"
                    self._model.to("cpu")
                    inputs = {k: v.to("cpu") for k, v in encoded.items()}
                    with torch.no_grad():
                        logits = self._model(**inputs).logits
                        probs_cpu = F.softmax(logits.float(), dim=-1).cpu().tolist()
                else:
                    raise

            for row in probs_cpu:
                results.append(
                    (
                        float(row[self._entail_idx]),
                        float(row[self._neutral_idx]),
                        float(row[self._contra_idx]),
                    )
                )

        return results

    def score_batch_bidirectional(self, pairs: list[tuple[str, str]]) -> list[NLIScore]:
        """Score a batch of (claim_old, claim_new) pairs bidirectionally in one batched pass."""
        if not pairs:
            return []

        self._ensure_loaded()
        t0 = time.perf_counter()
        flat_inputs: list[tuple[str, str]] = []
        for claim_old, claim_new in pairs:
            flat_inputs.append((claim_old, claim_new))  # forward: old -> new
            flat_inputs.append((claim_new, claim_old))  # reverse: new -> old

        probs = self._forward_pairs(flat_inputs)
        total_ms = (time.perf_counter() - t0) * 1000.0
        per_pair_ms = total_ms / len(pairs)

        scores: list[NLIScore] = []
        for i in range(len(pairs)):
            fwd_e, fwd_n, fwd_c = probs[2 * i]
            rev_e, rev_n, rev_c = probs[2 * i + 1]
            p_contra = max(fwd_c, rev_c)
            p_entail = min(fwd_e, rev_e)
            p_neutral = 0.5 * (fwd_n + rev_n)
            scores.append(
                NLIScore(
                    p_entail=round(p_entail, 6),
                    p_contra=round(p_contra, 6),
                    p_neutral=round(p_neutral, 6),
                    fwd_entail=round(fwd_e, 6),
                    fwd_contra=round(fwd_c, 6),
                    rev_entail=round(rev_e, 6),
                    rev_contra=round(rev_c, 6),
                    latency_ms=round(per_pair_ms, 3),
                )
            )
        return scores

    def score_bidirectional(self, claim_old: str, claim_new: str) -> NLIScore:
        """Score a single (claim_old, claim_new) pair bidirectionally."""
        return self.score_batch_bidirectional([(claim_old, claim_new)])[0]

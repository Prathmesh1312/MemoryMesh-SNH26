"""Local BGE-small-en-v1.5 embedding model with Apple Silicon MPS support."""

from __future__ import annotations

import logging
import os
from typing import Optional

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import numpy as np
import torch

from app.config import settings

logger = logging.getLogger(__name__)

# Official BGE v1.5 retrieval query instruction prefix
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def resolve_device(requested: str = "auto") -> str:
    """Resolve PyTorch device ('mps' on Apple Silicon if available, else 'cpu')."""
    req = (requested or "auto").strip().lower()
    if req == "cpu":
        return "cpu"
    if req == "mps":
        return "mps" if torch.backends.mps.is_available() else "cpu"
    return "mps" if torch.backends.mps.is_available() else "cpu"


class EmbeddingModel:
    """Wrapper around BAAI/bge-small-en-v1.5 producing L2-normalized 384-dim float32 vectors."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        device: Optional[str] = None,
    ) -> None:
        self.model_name = model_name or settings.embedding_model_name
        self.dim = settings.embedding_dim
        self._device = resolve_device(device or settings.ml_device)
        self._model = None

    @property
    def device(self) -> str:
        return self._device

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        """Load the SentenceTransformer model lazily (idempotent)."""
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model %s on device=%s", self.model_name, self._device)
        try:
            self._model = SentenceTransformer(self.model_name, device=self._device)
        except Exception as exc:
            if self._device != "cpu":
                logger.warning("Failed to load %s on %s (%s); falling back to CPU", self.model_name, self._device, exc)
                self._device = "cpu"
                self._model = SentenceTransformer(self.model_name, device="cpu")
            else:
                raise
        get_dim = getattr(self._model, "get_embedding_dimension", None) or getattr(
            self._model, "get_sentence_embedding_dimension", None
        )
        dim = get_dim() if callable(get_dim) else None
        if dim is not None:
            self.dim = int(dim)

    def _ensure_loaded(self) -> None:
        if self._model is None:
            self.load()

    @staticmethod
    def _l2_normalize(vecs: np.ndarray) -> np.ndarray:
        arr = np.asarray(vecs, dtype=np.float32)
        if arr.ndim == 1:
            norm = float(np.linalg.norm(arr))
            return arr / norm if norm > 1e-12 else arr
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms = np.where(norms > 1e-12, norms, 1.0)
        return (arr / norms).astype(np.float32)

    def encode_passages(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        """Encode a list of passages/claims into shape (N, 384) L2-normalized float32 vectors."""
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        self._ensure_loaded()
        try:
            vecs = self._model.encode(
                texts,
                batch_size=batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except RuntimeError as exc:
            if self._device != "cpu":
                logger.warning("MPS encode error (%s); falling back to CPU", exc)
                self._device = "cpu"
                self._model.to("cpu")
                vecs = self._model.encode(
                    texts,
                    batch_size=batch_size,
                    normalize_embeddings=True,
                    convert_to_numpy=True,
                    show_progress_bar=False,
                )
            else:
                raise
        arr = np.asarray(vecs, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        return self._l2_normalize(arr)

    def encode_query(self, text: str) -> np.ndarray:
        """Encode a search query with BGE query instruction prefix into 1D (384,) float32 vector."""
        prefixed = f"{BGE_QUERY_PREFIX}{text.strip()}"
        return self.encode_passages([prefixed])[0]

    def encode_one(self, text: str) -> np.ndarray:
        """Encode a single passage/entity/claim into a 1D (384,) float32 L2-normalized vector."""
        return self.encode_passages([text.strip()])[0]

    @staticmethod
    def to_bytes(vec: np.ndarray) -> bytes:
        """Serialize a 1D float32 numpy vector to raw bytes."""
        return np.asarray(vec, dtype=np.float32).reshape(-1).tobytes()

    @staticmethod
    def from_bytes(blob: bytes) -> np.ndarray:
        """Deserialize raw bytes back to a 1D float32 numpy vector."""
        return np.frombuffer(blob, dtype=np.float32).copy()

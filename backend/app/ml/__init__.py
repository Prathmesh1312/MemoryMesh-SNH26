"""Local ML/NLP stack for MemoryMesh (BGE embeddings, DeBERTa NLI, Entity Canonicalizer, LLM Client)."""

from app.ml.canonicalizer import EntityCanonicalizer
from app.ml.embeddings import EmbeddingModel
from app.ml.llm_client import LLMClient
from app.ml.nli import NLIScore, NLIScorer

__all__ = [
    "EmbeddingModel",
    "NLIScore",
    "NLIScorer",
    "EntityCanonicalizer",
    "LLMClient",
]

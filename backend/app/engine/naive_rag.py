"""Apples-to-apples flat FAISS Naive RAG baseline (same BGE-small embeddings, same LLM, no revision)."""

from __future__ import annotations

import os
import time
import uuid
from typing import Any, Optional

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import faiss
import numpy as np

from app.ml.embeddings import EmbeddingModel
from app.ml.llm_client import LLMClient

NAIVE_RAG_SYSTEM_PROMPT = (
    "You are a helpful assistant answering questions based ONLY on the retrieved text chunks below. "
    "Be concise and directly answer the user's question from the provided chunks."
)


class NaiveRAGBaseline:
    """Append-only vector RAG baseline using BAAI/bge-small-en-v1.5 and FAISS IndexFlatIP."""

    def __init__(self, embedder: EmbeddingModel, llm: LLMClient) -> None:
        self.embedder = embedder
        self.llm = llm
        self._dim = embedder.dim
        self._index = faiss.IndexFlatIP(self._dim)
        self._chunks: list[dict[str, Any]] = []

    def reset(self) -> None:
        """Clear all stored chunks and reset the flat FAISS index."""
        self._index = faiss.IndexFlatIP(self._dim)
        self._chunks = []

    def ingest_chunk(self, text: str, metadata: Optional[dict[str, Any]] = None) -> str:
        """Embed and append a raw text chunk into the flat FAISS store (append-only, no revision)."""
        chunk_id = f"chk_{uuid.uuid4().hex[:10]}"
        vec = self.embedder.encode_one(text)
        arr = np.asarray(vec, dtype=np.float32).reshape(1, -1)
        norm = float(np.linalg.norm(arr))
        if norm > 1e-12:
            arr = arr / norm
        self._index.add(arr)
        self._chunks.append(
            {
                "chunk_id": chunk_id,
                "text": text,
                "metadata": dict(metadata or {}),
            }
        )
        return chunk_id

    def query(
        self,
        question: str,
        top_k: int = 5,
        llm_provider: Optional[str] = None,
    ) -> dict[str, Any]:
        """Retrieve top-k chunks by flat cosine similarity and generate an answer via LLMClient."""
        t0 = time.perf_counter()

        retrieved_chunks: list[dict[str, Any]] = []
        if self._chunks:
            q_vec = self.embedder.encode_query(question)
            q_arr = np.asarray(q_vec, dtype=np.float32).reshape(1, -1)
            norm = float(np.linalg.norm(q_arr))
            if norm > 1e-12:
                q_arr = q_arr / norm

            k = min(max(1, int(top_k)), len(self._chunks))
            sims, idxs = self._index.search(q_arr, k)
            for sim, idx in zip(sims[0].tolist(), idxs[0].tolist()):
                if idx < 0 or idx >= len(self._chunks):
                    continue
                chunk = self._chunks[idx]
                meta = chunk.get("metadata") or {}
                retrieved_chunks.append(
                    {
                        "chunk_id": chunk["chunk_id"],
                        "text": chunk["text"],
                        "score": round(float(sim), 6),
                        "source_name": meta.get("source_name") or meta.get("source"),
                        "timestamp": meta.get("timestamp") or meta.get("t_valid_from"),
                        "metadata": meta,
                    }
                )

        context_lines: list[str] = []
        for i, ch in enumerate(retrieved_chunks, start=1):
            src = f" [Source: {ch['source_name']}]" if ch.get("source_name") else ""
            ts = f" [Time: {ch['timestamp']}]" if ch.get("timestamp") else ""
            context_lines.append(f"{i}.{src}{ts} {ch['text']}")
        context_block = "\n".join(context_lines) if context_lines else "(No chunks retrieved)"

        answer, usage = self.llm.answer_query(
            query=question,
            context_block=context_block,
            system_prompt=NAIVE_RAG_SYSTEM_PROMPT,
            provider=llm_provider,
        )

        total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "answer": answer,
            "retrieved_chunks": retrieved_chunks,
            "latency_ms": total_latency_ms,
            "prompt_tokens": int(usage.get("prompt_tokens", 0)),
            "completion_tokens": int(usage.get("completion_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
            "model": usage.get("model"),
            "provider": usage.get("provider"),
        }

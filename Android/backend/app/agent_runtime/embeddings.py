"""
轻量级语义检索层 —— 基于 TF-IDF 的两阶段检索。

阶段 1: TF-IDF 粗排（字符级 n-gram，捕捉中文语义）
阶段 2: 现有 token-overlap + metadata 精排（ScenicRetriever._score）

使用 sklearn TfidfVectorizer，无需额外依赖。
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def _char_ngrams(text: str, n_min: int = 1, n_max: int = 4) -> str:
    """Extract character n-grams joined by spaces for TF-IDF vectorizer.

    Chinese text benefits from char n-grams because characters carry semantic
    meaning (for example, a four-character place phrase yields unigrams and bigrams).
    """
    # Keep only Chinese chars, alphanumeric, and whitespace
    cleaned = re.sub(r"[^一-鿿 a-zA-Z0-9]", " ", (text or "").lower())
    # Normalize whitespace
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""

    tokens: list[str] = []
    for word in cleaned.split():
        word = word.strip()
        if not word:
            continue
        # Alphanumeric: keep as-is
        if re.fullmatch(r"[a-zA-Z0-9]+", word):
            tokens.append(word)
            continue
        # Chinese: generate char n-grams of range [n_min, n_max]
        for n in range(n_min, min(n_max + 1, len(word) + 1)):
            for i in range(len(word) - n + 1):
                tokens.append(word[i : i + n])

    return " ".join(tokens)


class TfidfRetriever:
    """Lightweight two-stage retriever using TF-IDF for coarse ranking.

    Stage 1: TF-IDF cosine similarity → top-N candidates
    Stage 2: Delegate to existing ScenicRetriever._score() for fine ranking
    """

    def __init__(self, chunks: list[dict], n_min: int = 1, n_max: int = 3):
        """
        Args:
            chunks: List of chunk dicts with 'text' key.
            n_min: Minimum char n-gram size for Chinese.
            n_max: Maximum char n-gram size for Chinese.
        """
        self._n_min = n_min
        self._n_max = n_max
        self._chunks = chunks
        self._doc_texts: list[str] = []
        self._vectors: np.ndarray | None = None
        self._vectorizer: TfidfVectorizer | None = None
        self._build_index()

    def _build_index(self) -> None:
        """Build TF-IDF index from all chunk texts."""
        self._doc_texts = [
            _char_ngrams(c.get("text", ""), self._n_min, self._n_max)
            for c in self._chunks
        ]
        self._vectorizer = TfidfVectorizer(
            analyzer="word",
            token_pattern=r"(?u)\S+",
            max_features=2048,
            sublinear_tf=True,  # 1 + log(tf) — dampens term frequency
        )
        self._vectors = self._vectorizer.fit_transform(self._doc_texts)

    def coarse_retrieve(self, query: str, top_k: int = 30) -> list[int]:
        """Return indices of top-k candidate chunks by TF-IDF cosine similarity.

        Args:
            query: Raw user query string.
            top_k: Number of candidates to return.

        Returns:
            List of chunk indices sorted by TF-IDF similarity (best first).
        """
        if self._vectors is None or self._vectorizer is None:
            return list(range(min(top_k, len(self._chunks))))

        query_ngrams = _char_ngrams(query, self._n_min, self._n_max)
        if not query_ngrams.strip():
            return list(range(min(top_k, len(self._chunks))))

        query_vec = self._vectorizer.transform([query_ngrams])
        scores = cosine_similarity(query_vec, self._vectors)[0]
        # Get top-k indices
        if top_k >= len(scores):
            return list(np.argsort(-scores))
        indices = np.argpartition(-scores, top_k)[:top_k]
        return list(indices[np.argsort(-scores[indices])])

    @property
    def chunk_count(self) -> int:
        return len(self._chunks)

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self._vectors is not None,
            "chunks": len(self._chunks),
            "features": self._vectorizer.max_features if self._vectorizer else 0,
            "n_min": self._n_min,
            "n_max": self._n_max,
        }


class BgeSemanticRetriever:
    """Local BGE embedding retriever with a no-network startup path.

    The model must already exist on disk. Missing dependencies or missing model
    files disable this retriever cleanly so the agent can fall back to TF-IDF.
    """

    def __init__(
        self,
        chunks: list[dict],
        model_path: str | Path,
        batch_size: int = 32,
        cache_path: str | Path = "",
    ):
        self._chunks = chunks
        self._model_path = Path(model_path)
        self._cache_path = Path(cache_path) if cache_path else None
        self._batch_size = max(1, int(batch_size or 32))
        self._model: Any = None
        self._vectors: np.ndarray | None = None
        self._error = ""
        self._cache_hit = False
        self._build_index()

    @property
    def enabled(self) -> bool:
        return self._model is not None and self._vectors is not None

    def _build_index(self) -> None:
        if not self._chunks:
            self._error = "empty_index"
            return
        if not self._model_path.exists():
            self._error = f"model_not_found:{self._model_path}"
            return
        try:
            from sentence_transformers import SentenceTransformer
        except Exception as exc:  # pragma: no cover - optional dependency
            self._error = f"sentence_transformers_unavailable:{type(exc).__name__}"
            return
        try:
            self._model = SentenceTransformer(str(self._model_path), device="cpu")
            doc_texts = [self._doc_text(chunk) for chunk in self._chunks]
            cache_key = self._cache_key(doc_texts)
            cached_vectors = self._load_cached_vectors(cache_key)
            if cached_vectors is not None:
                self._vectors = cached_vectors
                self._cache_hit = True
                return
            vectors = self._model.encode(
                doc_texts,
                batch_size=self._batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            self._vectors = np.asarray(vectors, dtype=np.float32)
            self._save_cached_vectors(cache_key)
        except Exception as exc:  # pragma: no cover - model/runtime dependent
            self._model = None
            self._vectors = None
            self._error = f"index_failed:{type(exc).__name__}"

    def coarse_retrieve(self, query: str, top_k: int = 30) -> list[int]:
        return [index for index, _score in self.coarse_retrieve_with_scores(query, top_k=top_k)]

    def coarse_retrieve_with_scores(self, query: str, top_k: int = 30) -> list[tuple[int, float]]:
        if not self.enabled or self._vectors is None:
            return [(index, 0.0) for index in range(min(top_k, len(self._chunks)))]
        query = str(query or "").strip()
        if not query:
            return [(index, 0.0) for index in range(min(top_k, len(self._chunks)))]
        try:
            vector = self._model.encode(
                [query],
                batch_size=1,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            query_vec = np.asarray(vector, dtype=np.float32)[0]
            scores = self._vectors @ query_vec
            if top_k >= len(scores):
                indices = list(np.argsort(-scores))
                return [(int(index), float(scores[index])) for index in indices]
            indices = np.argpartition(-scores, top_k)[:top_k]
            sorted_indices = indices[np.argsort(-scores[indices])]
            return [(int(index), float(scores[index])) for index in sorted_indices]
        except Exception as exc:
            self._error = f"query_failed:{type(exc).__name__}"
            return [(index, 0.0) for index in range(min(top_k, len(self._chunks)))]

    @staticmethod
    def _doc_text(chunk: dict[str, Any]) -> str:
        metadata = chunk.get("metadata") or {}
        parts = [
            metadata.get("attraction_name"),
            metadata.get("attraction_type"),
            metadata.get("province"),
            metadata.get("city"),
            metadata.get("district"),
            metadata.get("summary"),
            chunk.get("text"),
        ]
        return "\n".join(str(part).strip() for part in parts if str(part or "").strip())

    @staticmethod
    def _cache_key(doc_texts: list[str]) -> str:
        digest = hashlib.sha256()
        for text in doc_texts:
            encoded = text.encode("utf-8", errors="ignore")
            digest.update(len(encoded).to_bytes(8, "little"))
            digest.update(encoded)
        return digest.hexdigest()

    def _load_cached_vectors(self, cache_key: str) -> np.ndarray | None:
        if self._cache_path is None or not self._cache_path.exists():
            return None
        try:
            data = np.load(self._cache_path, allow_pickle=False)
            if str(data["cache_key"]) != cache_key:
                return None
            vectors = np.asarray(data["vectors"], dtype=np.float32)
            if vectors.shape[0] != len(self._chunks):
                return None
            return vectors
        except Exception:
            return None

    def _save_cached_vectors(self, cache_key: str) -> None:
        if self._cache_path is None or self._vectors is None:
            return
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(self._cache_path, vectors=self._vectors, cache_key=cache_key)
        except Exception:
            return

    def status(self) -> dict[str, Any]:
        dim = 0
        if self._vectors is not None and len(self._vectors.shape) == 2:
            dim = int(self._vectors.shape[1])
        return {
            "enabled": self.enabled,
            "provider": "bge",
            "model_path": str(self._model_path),
            "chunks": len(self._chunks),
            "dim": dim,
            "batch_size": self._batch_size,
            "cache_path": str(self._cache_path) if self._cache_path is not None else "",
            "cache_hit": self._cache_hit,
            "error": self._error,
        }

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import List

from langchain_core.embeddings import Embeddings

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


@dataclass
class ResilientEmbeddings(Embeddings):
    """Deterministic, low-resource embeddings for local RAG storage and retrieval."""

    n_features: int = 384

    def _tokenize(self, text: str) -> List[str]:
        return _TOKEN_RE.findall((text or "").lower())

    def _vectorize(self, text: str) -> List[float]:
        vector = [0.0] * self.n_features
        tokens = self._tokenize(text)
        if not tokens:
            return vector

        for index, token in enumerate(tokens):
            bucket = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % self.n_features
            vector[bucket] += 1.0
            if index + 1 < len(tokens):
                bigram = f"{token} {tokens[index + 1]}"
                bucket = int(hashlib.md5(bigram.encode("utf-8")).hexdigest(), 16) % self.n_features
                vector[bucket] += 0.5

        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._vectorize(text) for text in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._vectorize(text)


def get_embeddings() -> Embeddings:
    return ResilientEmbeddings()

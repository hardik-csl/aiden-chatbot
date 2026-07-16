from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Iterable

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


@dataclass(slots=True)
class SimpleHashingEmbeddings:
    """Pure-Python, deterministic embedding backend.

    This avoids external model downloads and native thread-pool behavior that
    can fail in the Odoo subprocess during knowledge base ingestion.
    """

    n_features: int = 384

    def _tokenize(self, text: str) -> list[str]:
        tokens = [match.group(0).lower() for match in _TOKEN_RE.finditer(text or "")]
        if len(tokens) < 2:
            return tokens
        bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
        return tokens + bigrams

    def _hash_index(self, token: str) -> int:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        return int.from_bytes(digest, "big") % self.n_features

    def _encode_one(self, text: str) -> list[float]:
        vector = [0.0] * self.n_features
        for token in self._tokenize(text):
            vector[self._hash_index(token)] += 1.0

        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode_one(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode_one(text)

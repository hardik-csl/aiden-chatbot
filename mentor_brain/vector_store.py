from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


@dataclass(slots=True)
class StoredDocument:
    page_content: str
    metadata: dict[str, Any]


class LocalVectorStore:
    """JSON-backed vector store with cosine similarity.

    This replaces the Chroma dependency path for local ingestion/retrieval
    while keeping the project fully offline and deterministic.
    """

    def __init__(self, records: list[dict[str, Any]], embeddings):
        self._records = records
        self._embeddings = embeddings

    @classmethod
    def from_documents(cls, documents: Iterable[Any], embedding, persist_directory: str) -> "LocalVectorStore":
        records: list[dict[str, Any]] = []
        for doc in documents:
            content = getattr(doc, "page_content", "") or ""
            metadata = dict(getattr(doc, "metadata", {}) or {})
            records.append({
                "page_content": content,
                "metadata": metadata,
                "embedding": embedding.embed_query(content),
            })

        store = cls(records, embedding)
        store.persist(persist_directory)
        return store

    @classmethod
    def load(cls, persist_directory: str, embedding) -> "LocalVectorStore":
        index_path = Path(persist_directory) / "index.json"
        if not index_path.exists():
            return cls([], embedding)

        with index_path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)

        return cls(payload.get("records", []), embedding)

    def persist(self, persist_directory: str) -> None:
        path = Path(persist_directory)
        path.mkdir(parents=True, exist_ok=True)
        index_path = path / "index.json"
        tmp_path = path / "index.json.tmp"
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump({"records": self._records}, fh, ensure_ascii=False)
        os.replace(tmp_path, index_path)

    def _matches_filter(self, metadata: dict[str, Any], filter_dict: dict[str, Any] | None) -> bool:
        if not filter_dict:
            return True

        if "$and" in filter_dict:
            return all(self._matches_filter(metadata, clause) for clause in filter_dict["$and"])

        for key, condition in filter_dict.items():
            value = metadata.get(key)
            if isinstance(condition, dict):
                if "$in" in condition and value not in condition["$in"]:
                    return False
                if "$eq" in condition and value != condition["$eq"]:
                    return False
            else:
                if value != condition:
                    return False
        return True

    @staticmethod
    def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
        dot = sum(a * b for a, b in zip(vec_a, vec_b))
        norm_a = math.sqrt(sum(a * a for a in vec_a))
        norm_b = math.sqrt(sum(b * b for b in vec_b))
        if not norm_a or not norm_b:
            return 0.0
        return dot / (norm_a * norm_b)

    def similarity_search_with_score(self, query: str, k: int = 4, filter: dict[str, Any] | None = None):
        query_vec = self._embeddings.embed_query(query)
        scored = []
        for record in self._records:
            if not self._matches_filter(record.get("metadata", {}), filter):
                continue
            similarity = self._cosine_similarity(query_vec, record["embedding"])
            scored.append((StoredDocument(record["page_content"], record.get("metadata", {})), 1 - similarity))
        scored.sort(key=lambda item: item[1])
        return scored[:k]

    def similarity_search(self, query: str, k: int = 4, filter: dict[str, Any] | None = None):
        return [doc for doc, _score in self.similarity_search_with_score(query, k=k, filter=filter)]

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable, List, Sequence

from langchain_core.documents import Document


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


class LocalVectorStore:
    def __init__(self, persist_directory: str, embedding_function):
        self.persist_directory = Path(persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.embedding_function = embedding_function
        self.index_path = self.persist_directory / "index.json"
        self._records = self._load_records()

    def _load_records(self):
        if not self.index_path.exists():
            return []
        try:
            with self.index_path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except Exception:
            return []

    def _save_records(self):
        with self.index_path.open("w", encoding="utf-8") as handle:
            json.dump(self._records, handle, ensure_ascii=False)

    @classmethod
    def from_documents(cls, documents: Sequence[Document], embedding, persist_directory: str):
        store = cls(persist_directory=persist_directory, embedding_function=embedding)
        store._records = []
        if documents:
            texts = [doc.page_content for doc in documents]
            embeddings = embedding.embed_documents(texts)
            for index, (doc, vector) in enumerate(zip(documents, embeddings)):
                store._records.append(
                    {
                        "id": str(index),
                        "content": doc.page_content,
                        "metadata": doc.metadata or {},
                        "embedding": vector,
                    }
                )
        store._save_records()
        return store

    def _matches_filter(self, metadata: dict, where: dict | None) -> bool:
        if not where:
            return True

        for key, condition in where.items():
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

    def _search(self, query: str, k: int, where: dict | None = None, min_score: float = 0.0):
        query_embedding = self.embedding_function.embed_query(query)
        scored = []
        for record in self._records:
            if not self._matches_filter(record.get("metadata", {}), where):
                continue
            score = _cosine_similarity(query_embedding, record.get("embedding", []))
            if score < min_score:
                continue
            scored.append((score, record))
        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[:k]

    def similarity_search(self, query: str, k: int = 4, filter: dict | None = None, min_score: float = 0.0) -> List[Document]:
        return [
            Document(page_content=record["content"], metadata=record.get("metadata", {}))
            for _, record in self._search(query, k, where=filter, min_score=min_score)
        ]

    def similarity_search_with_score(self, query: str, k: int = 4, filter: dict | None = None, min_score: float = 0.0):
        return [
            (Document(page_content=record["content"], metadata=record.get("metadata", {})), score)
            for score, record in self._search(query, k, where=filter, min_score=min_score)
        ]

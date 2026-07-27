from __future__ import annotations

import logging
import math
import re
from collections import defaultdict
from typing import Sequence

from langchain_core.documents import Document

from .category_inference import infer_category
from .retrieval_config import RetrievalConfig
from .vector_store import LocalVectorStore

logger = logging.getLogger(__name__)

_CITATION_MARKER_RE = re.compile(r"\[cite(?::[^\]]*)?\]")
_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def _tokenize(text: str) -> list[str]:
    normalized = _normalize_text(text)
    tokens = re.findall(r"[a-z0-9]+", normalized)
    return tokens


def _text_to_vector(text: str, dim: int = 256) -> list[float]:
    tokens = _tokenize(text)
    if not tokens:
        return [0.0] * dim
    vec = [0.0] * dim
    for i, token in enumerate(tokens):
        bucket = hash(token) % dim
        vec[bucket] += 1.0
        if i + 1 < len(tokens):
            bigram = f"{token} {tokens[i + 1]}"
            bucket = hash(bigram) % dim
            vec[bucket] += 0.5
    norm = math.sqrt(sum(v * v for v in vec))
    if norm:
        vec = [v / norm for v in vec]
    return vec


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    return dot  # vectors are already normalized


def _strip_internal_citations(text: str) -> str:
    text = _CITATION_MARKER_RE.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


def _deduplicate_documents(
    docs: Sequence[Document],
    threshold: float = 0.92,
    max_per_source: int = 2,
) -> list[Document]:
    final: list[Document] = []
    source_counts: dict[str, int] = {}
    accepted_vectors: list[list[float]] = []

    for doc in docs:
        normalized = _normalize_text(doc.page_content)
        content_hash = hash(normalized) & 0xFFFFFFFFFFFFFFFF

        is_duplicate = False
        for idx, accepted_doc in enumerate(final):
            accepted_norm = _normalize_text(accepted_doc.page_content)
            accepted_hash = hash(accepted_norm) & 0xFFFFFFFFFFFFFFFF

            if content_hash == accepted_hash:
                is_duplicate = True
                break

            if threshold < 1.0:
                similarity = _cosine_similarity(
                    _text_to_vector(doc.page_content),
                    accepted_vectors[idx],
                )
                if similarity >= threshold:
                    is_duplicate = True
                    break

        if is_duplicate:
            continue

        accepted_vectors.append(_text_to_vector(doc.page_content))

        source = doc.metadata.get("source") or doc.metadata.get("source_file") or "unknown"
        source_counts[source] = source_counts.get(source, 0) + 1
        if source_counts[source] > max_per_source:
            logger.debug("Skipping chunk from %s: max_per_source exceeded", source)
            continue

        final.append(doc)

    return final


def _format_context_with_sources(
    docs: Sequence[Document],
    *,
    config: RetrievalConfig | None = None,
) -> tuple[str, list[str]]:
    if config is None:
        config = RetrievalConfig()

    cleaned_docs = [
        Document(page_content=_strip_internal_citations(doc.page_content), metadata=doc.metadata)
        for doc in docs
    ]

    if not config.enable_citations:
        parts = [doc.page_content for doc in cleaned_docs if doc.page_content]
        return "\n\n".join(parts), []

    grouped: dict[str, tuple[set[str], list[str]]] = defaultdict(lambda: (set(), []))
    order: list[str] = []

    for doc in cleaned_docs:
        source = doc.metadata.get("source") or doc.metadata.get("source_file") or "unknown"
        page_number = doc.metadata.get("page_number")

        if source not in grouped:
            order.append(source)
            grouped[source] = (set(), [])
        if page_number:
            grouped[source][0].add(str(page_number))

        if doc.page_content:
            grouped[source][1].append(doc.page_content)

    parts: list[str] = []
    sources: list[str] = []
    for source in order:
        page_numbers, chunks = grouped[source]
        sources.append(source)
        if len(page_numbers) == 1:
            page_info = f" (Page {next(iter(page_numbers))})"
        elif len(page_numbers) > 1:
            page_info = f" (Pages {', '.join(sorted(page_numbers, key=int))})"
        else:
            page_info = ""
        header = f"Source: {source}{page_info}" if page_info else f"Source: {source}"
        parts.append(header)
        parts.extend(chunks)

    context = "\n\n".join(parts)
    return context, sources


def get_category_filtered_context(
    query: str,
    state: dict,
    *,
    vector_db: LocalVectorStore,
    sales_vector_db: LocalVectorStore,
    config: RetrievalConfig | None = None,
) -> tuple[str, list[str]]:
    if config is None:
        config = RetrievalConfig()

    category = "general"
    if config.enable_category_filter:
        category = infer_category(query, config)

    min_score = config.similarity_threshold
    hr_docs = vector_db.similarity_search(
        query,
        k=config.hr_top_k,
        filter={"category": category} if category != "general" else None,
        min_score=min_score,
    )

    if len(hr_docs) < max(1, config.hr_top_k // 2):
        hr_docs = vector_db.similarity_search(
            query,
            k=config.hr_top_k,
            min_score=config.global_fallback_min_score,
        )

    track = state.get("department_track", "unassigned")
    sales_docs: list[Document] = []
    if "sales" in track.lower():
        dept_db_map = {
            "sales_odoo": sales_vector_db,
            "sales_sfdc": sales_vector_db,
        }
        dept_db = dept_db_map.get(track)
        if dept_db:
            track_clean = track.replace("sales_", "")
            sales_docs = dept_db.similarity_search(
                query,
                k=config.sales_top_k,
                filter={
                    "$and": [
                        {"track": {"$in": [track_clean, "general"]}},
                    ]
                },
                min_score=min_score,
            )

    combined = list(hr_docs) + sales_docs
    deduped = _deduplicate_documents(
        combined,
        threshold=config.dedup_near_threshold,
        max_per_source=config.max_chunks_per_source,
    )

    top = deduped[: config.smart_pool_top_k]
    context, sources = _format_context_with_sources(top, config=config)
    return context, sources


def get_rag_context_with_sources(
    query: str,
    vector_db: LocalVectorStore,
    config: RetrievalConfig | None = None,
) -> tuple[str, list[str]]:
    if config is None:
        config = RetrievalConfig()

    docs = vector_db.similarity_search(
        query,
        k=config.hr_top_k,
        min_score=config.similarity_threshold,
    )
    deduped = _deduplicate_documents(
        docs,
        threshold=config.dedup_near_threshold,
        max_per_source=config.max_chunks_per_source,
    )
    return _format_context_with_sources(deduped, config=config)


def get_sales_context_with_sources(
    query: str,
    track: str,
    doc_type: str = "teaching",
    sales_vector_db: LocalVectorStore | None = None,
    config: RetrievalConfig | None = None,
) -> tuple[str, list[str]]:
    if config is None:
        config = RetrievalConfig()

    if sales_vector_db is None:
        return "", []

    track_clean = track.replace("sales_", "")
    filter_dict = {
        "$and": [
            {"track": {"$in": [track_clean, "general"]}},
            {"type": {"$eq": doc_type}},
        ]
    }
    docs = sales_vector_db.similarity_search(
        query,
        k=config.sales_top_k,
        filter=filter_dict,
        min_score=config.similarity_threshold,
    )
    deduped = _deduplicate_documents(
        docs,
        threshold=config.dedup_near_threshold,
        max_per_source=config.max_chunks_per_source,
    )
    return _format_context_with_sources(deduped, config=config)

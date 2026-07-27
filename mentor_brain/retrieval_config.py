from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalConfig:
    hr_top_k: int = 4
    sales_top_k: int = 10
    smart_pool_top_k: int = 3
    similarity_threshold: float = 0.25
    enable_category_filter: bool = True
    category_inference_model: str = "default"
    category_confidence_threshold: float = 0.5
    enable_citations: bool = True
    dedup_near_threshold: float = 0.92
    max_chunks_per_source: int = 2

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalConfig:
    hr_top_k: int = 8
    sales_top_k: int = 10
    smart_pool_top_k: int = 5
    similarity_threshold: float = 0.25
    global_fallback_min_score: float = 0.05
    enable_category_filter: bool = True
    category_inference_model: str = "default"
    category_confidence_threshold: float = 0.5
    enable_citations: bool = True
    dedup_near_threshold: float = 0.92
    max_chunks_per_source: int = 2

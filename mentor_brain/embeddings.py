from __future__ import annotations

from langchain_core.embeddings import Embeddings
from langchain_huggingface import HuggingFaceEmbeddings


def get_embeddings() -> Embeddings:
    return HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

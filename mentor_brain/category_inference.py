from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage

try:
    from ..config import load_project_env
except ImportError:  # pragma: no cover
    from config import load_project_env  # type: ignore[no-redef]

from .retrieval_config import RetrievalConfig

try:
    from ..services.llm_service import generate_response
except ImportError:  # pragma: no cover
    from services.llm_service import generate_response  # type: ignore[no-redef]

logger = logging.getLogger(__name__)

_CATEGORIES = [
    "company",
    "hr",
    "onboarding",
    "sales",
    "technical",
    "general",
]

_CATEGORY_SYNONYMS = {
    "company": ["company", "about csl", "contact", "location", "office", "who we are", "mission", "vision", "leadership", "ceo", "culture", "values"],
    "hr": ["hr", "human resources", "policy", "leave", "attendance", "conduct", "posh", "discrimination", "assets", "equipment", "code of conduct", "employment", "harassment", "icc"],
    "onboarding": ["onboarding", "portal", "login", "setup", "profile", "cslforce", "password", "access", "first day", "daily tasks", "timesheet", "checkin", "check-in"],
    "sales": ["sales", "odoo", "salesforce", "crm", "deal", "pipeline", "customer", "industry", "service", "product"],
    "technical": ["technical", "case study", "success story", "implementation", "architecture", "project", "integration"],
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def infer_category(query: str, config: RetrievalConfig | None = None) -> str:
    if config is None:
        config = RetrievalConfig()

    normalized = _normalize(query)

    for category, keywords in _CATEGORY_SYNONYMS.items():
        if any(keyword in normalized for keyword in keywords):
            logger.debug("Category inferred by keyword heuristic: %s", category)
            return category

    if config.category_inference_model == "default":
        logger.debug("Category inference: no keyword match, falling back to general")
        return "general"

    try:
        category = _llm_infer_category(query, config)
        logger.debug("Category inferred by LLM: %s", category)
        return category
    except Exception as exc:
        logger.warning("LLM category inference failed: %s", exc)
        return "general"


@lru_cache(maxsize=256)
def _llm_infer_category(query: str, config: RetrievalConfig) -> str:
    system_prompt = (
        "You are a precise document classifier for an internal company knowledge base.\n"
        "Classify the user's question into exactly one of these categories:\n"
        "- company: corporate identity, contact info, locations, leadership, mission/values\n"
        "- hr: employment policies, leave, attendance, code of conduct, POSH, assets\n"
        "- onboarding: portal setup, daily tasks, timesheets, first-day procedures\n"
        "- sales: sales processes, CRM, products, services, customer industries\n"
        "- technical: case studies, success stories, implementation architecture\n"
        "- general: anything else\n\n"
        "Output ONLY the category name, nothing else."
    )
    response = generate_response([
        SystemMessage(content=system_prompt),
        HumanMessage(content=query),
    ])
    predicted = _normalize(response.content)
    for category in _CATEGORIES:
        if category in predicted:
            return category
    return "general"

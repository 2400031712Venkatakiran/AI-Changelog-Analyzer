"""LangGraph node for deterministic context preparation."""

import logging

from app.agents.state import InvestigationState
from app.services.context_engineering import ContextEngineeringService
from app.core.observability import timed_metric

logger = logging.getLogger(__name__)


def prepare_repository_context(
    state: InvestigationState,
    context_service: ContextEngineeringService,
) -> dict:
    try:
        with timed_metric("context_preparation_ms"):
            context = context_service.prepare(
                owner=state["owner"],
                repo=state["repo"],
                commits=state.get("commits", []),
                commit_details=state.get("commit_details", []),
            )
        metadata = context["context_metadata"]
        return {
            "assembled_context": context,
            "context_metadata": metadata,
            "current_status": "retrieved",
        }
    except Exception as exc:
        logger.exception("Context preparation failed for %s/%s", state["owner"], state["repo"])
        return {
            "current_status": "failed",
            "error_type": "ContextPreparationError",
            "error_message": "Repository context preparation failed",
            "error_status_code": 500,
            "errors": ["Context preparation failed"],
        }

"""Conditional graph routing decisions."""

from typing import Literal

from app.agents.state import InvestigationState


def route_after_repository_retrieval(
    state: InvestigationState,
) -> Literal["handle_error", "generate_report", "prepare_repository_context"]:
    if state.get("current_status") == "failed":
        return "handle_error"
    if not state.get("commits"):
        return "generate_report"
    return "prepare_repository_context"


def route_after_context_preparation(
    state: InvestigationState,
) -> Literal["handle_error", "generate_report", "analyze_commits"]:
    if state.get("current_status") == "failed":
        return "handle_error"
    metadata = state.get("context_metadata", {})
    if not metadata.get("useful_context", True):
        return "generate_report"
    return "analyze_commits"

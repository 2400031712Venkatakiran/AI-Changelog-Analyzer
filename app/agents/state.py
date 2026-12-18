"""Shared state schema for the repository investigation graph."""

from typing import Any, Literal
from typing_extensions import TypedDict

from app.models.changelog import ChangelogResult, ProcessedCommit
from app.models.investigation import InvestigationReport, PotentialBreakingChange


class InvestigationState(TypedDict, total=False):
    owner: str
    repo: str
    limit: int
    thread_id: str
    commits: list[ProcessedCommit]
    commit_details: list[dict[str, Any]]
    assembled_context: dict[str, Any]
    context_metadata: dict[str, Any]
    changelog: ChangelogResult | None
    potential_breaking_changes: list[PotentialBreakingChange]
    report: InvestigationReport | None
    errors: list[str]
    current_status: Literal["pending", "retrieved", "analyzed", "empty", "completed", "failed"]
    error_type: str
    error_message: str
    error_status_code: int

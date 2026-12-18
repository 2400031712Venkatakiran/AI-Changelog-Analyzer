"""Structured output models for repository investigations."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.changelog import ChangelogResult


class ChangeCategories(BaseModel):
    """Change categories grounded in model analysis and changed paths."""

    features: list[str] = Field(default_factory=list)
    bug_fixes: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    refactoring: list[str] = Field(default_factory=list)
    documentation: list[str] = Field(default_factory=list)
    dependency_changes: list[str] = Field(default_factory=list)


class PotentialBreakingChange(BaseModel):
    """A breaking-change concern reported by analysis, pending human verification."""

    description: str
    source: Literal["commit_diff", "gemini_analysis"]
    evidence: list[str] = Field(default_factory=list)
    classification: Literal["confirmed", "potential", "insufficient"] = "potential"
    evidence_status: Literal["confirmed", "potential", "insufficient"] = "potential"


class InvestigationReport(BaseModel):
    """Final report produced by the LangGraph investigation workflow."""

    owner: str
    repo: str
    thread_id: str
    status: Literal["completed", "empty"]
    commit_count: int
    commit_summaries: list[str] = Field(default_factory=list)
    changelog: ChangelogResult | None = None
    change_categories: ChangeCategories = Field(default_factory=ChangeCategories)
    potential_breaking_changes: list[PotentialBreakingChange] = Field(default_factory=list)
    affected_files: list[str] = Field(default_factory=list)
    risks_and_limitations: list[str] = Field(default_factory=list)
    context_metadata: dict[str, Any] = Field(default_factory=dict)

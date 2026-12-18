"""Separate model-reported breaking-change concerns from observed repository data."""

from app.agents.state import InvestigationState
from app.agents.nodes.analysis_helpers import potential_breaking_diff_signals
from app.models.investigation import PotentialBreakingChange


def identify_potential_breaking_changes(state: InvestigationState) -> dict:
    changelog = state.get("changelog")
    potential_changes = [
        PotentialBreakingChange(
            description=description,
            source="gemini_analysis",
        )
        for description in (changelog.breaking_changes if changelog else [])
    ]
    for description, evidence in potential_breaking_diff_signals(state.get("commits", [])):
        potential_changes.append(
            PotentialBreakingChange(
                description=description,
                source="commit_diff",
                evidence=evidence,
            )
        )
    return {"potential_breaking_changes": potential_changes}

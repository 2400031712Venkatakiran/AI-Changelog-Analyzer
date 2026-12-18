"""Generate the existing structured changelog from retrieved commits."""

from app.agents.state import InvestigationState
from app.services.changelog_service import ChangelogService


def analyze_commits(
    state: InvestigationState,
    changelog_service: ChangelogService,
) -> dict:
    context = state.get("assembled_context")
    if context is not None:
        changelog = changelog_service.analyze_commits(state["commits"], context=context)
    else:
        changelog = changelog_service.analyze_commits(state["commits"])
    return {"changelog": changelog, "current_status": "analyzed"}

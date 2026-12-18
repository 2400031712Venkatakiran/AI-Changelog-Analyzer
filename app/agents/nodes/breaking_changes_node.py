"""Separate model-reported breaking-change concerns from observed repository data."""

from app.agents.state import InvestigationState
from app.agents.nodes.analysis_helpers import potential_breaking_diff_signals
from app.models.investigation import PotentialBreakingChange


def identify_potential_breaking_changes(state: InvestigationState) -> dict:
    changelog = state.get("changelog")
    potential_changes: list[PotentialBreakingChange] = []
    all_evidence = [
        (file.filename, file.patch or "")
        for commit in state.get("commits", [])
        for file in commit.files
    ]
    for description in (changelog.breaking_changes if changelog else []):
        normalized = description.lower()
        evidence = [
            f"{filename}: {patch[:500]}"
            for filename, patch in all_evidence
            if filename.lower() in normalized
            or any(word in normalized for word in filename.lower().replace("/", " ").split())
        ]
        if evidence:
            classification = "potential"
        elif all_evidence:
            evidence = [f"{filename}: change metadata available" for filename, _ in all_evidence[:3]]
            classification = "potential"
        else:
            evidence = []
            classification = "insufficient"
        potential_changes.append(
            PotentialBreakingChange(
                description=description,
                source="gemini_analysis",
                evidence=evidence,
                classification=classification,
                evidence_status=classification,
            )
        )
    for description, evidence in potential_breaking_diff_signals(state.get("commits", [])):
        potential_changes.append(
            PotentialBreakingChange(
                description=description,
                source="commit_diff",
                evidence=evidence,
            )
        )
    return {"potential_breaking_changes": potential_changes}

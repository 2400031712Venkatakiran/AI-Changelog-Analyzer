"""Assemble the structured repository investigation report."""

from app.agents.state import InvestigationState
from app.agents.nodes.analysis_helpers import (
    is_dependency_manifest,
    is_documentation_file,
    refactoring_messages,
)
from app.models.investigation import (
    ChangeCategories,
    InvestigationReport,
)
from app.core.guardrails import redact_secrets


def generate_report(state: InvestigationState) -> dict:
    commits = state.get("commits", [])
    changelog = state.get("changelog")
    file_records = [
        (file.filename, file.status)
        for commit in commits
        for file in commit.files
    ]
    affected_files = sorted({filename for filename, _ in file_records})

    documentation_files = [
        filename
        for filename in affected_files
        if is_documentation_file(filename)
    ]
    dependency_changes = [
        f"Changed dependency manifest: {filename}"
        for filename in affected_files
        if is_dependency_manifest(filename)
    ]
    refactoring = refactoring_messages(commits)
    categories = ChangeCategories(
        features=changelog.features if changelog else [],
        bug_fixes=changelog.bug_fixes if changelog else [],
        improvements=changelog.improvements if changelog else [],
        refactoring=refactoring,
        documentation=documentation_files,
        dependency_changes=dependency_changes,
    )
    potential_changes = [
        finding
        for finding in state.get("potential_breaking_changes", [])
    ]
    limitations = [
        "LLM-generated categories and breaking-change findings are interpretive and require human review."
    ]
    missing_patches = sum(
        1
        for commit in commits
        for changed_file in commit.files
        if changed_file.patch is None
    )
    if missing_patches:
        limitations.append(
            f"GitHub omitted patch text for {missing_patches} changed file(s), "
            "limiting diff-level assessment."
        )
    context_metadata = state.get("context_metadata", {})
    if context_metadata.get("truncated"):
        limitations.append(
            "Repository context was truncated to fit the configured token budget; "
            "some changed-file details may not have reached the model."
        )
    if not potential_changes and commits:
        limitations.append(
            "No potential breaking changes were reported; this does not prove that none exist."
        )
    if not commits:
        limitations.append("No commits were returned, so changelog analysis was not run.")

    report = InvestigationReport(
        owner=state["owner"],
        repo=state["repo"],
        thread_id=state["thread_id"],
        status="completed" if commits else "empty",
        commit_count=len(commits),
        commit_summaries=[
            redact_secrets(f"{commit.sha[:7]}: {commit.message}")
            for commit in commits
        ],
        changelog=changelog,
        change_categories=categories,
        potential_breaking_changes=potential_changes,
        affected_files=affected_files,
        risks_and_limitations=limitations,
        context_metadata=state.get("context_metadata", {}),
    )
    return {
        "report": report,
        "current_status": "completed" if commits else "empty",
    }

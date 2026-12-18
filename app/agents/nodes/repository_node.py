"""Retrieve repository commits and their changed-file details."""

from app.agents.state import InvestigationState
from app.integrations.github.github_service import GitHubService


def retrieve_repository_data(
    state: InvestigationState,
    github_service: GitHubService,
) -> dict:
    raw_commits = github_service.list_commits(
        state["owner"],
        state["repo"],
        limit=state["limit"],
    )
    if not raw_commits:
        return {
            "commits": [],
            "commit_details": [],
            "current_status": "empty",
        }

    commits = github_service.to_processed_commits(raw_commits)
    details_by_sha: list[dict] = []

    for commit in commits:
        details = github_service.get_commit_details(
            state["owner"],
            state["repo"],
            commit.sha,
        )
        details_by_sha.append(details)
        commit.files = github_service.extract_changed_files(details)

    return {
        "commits": commits,
        "commit_details": details_by_sha,
        "current_status": "retrieved" if commits else "empty",
    }

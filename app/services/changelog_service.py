"""Orchestrates GitHub retrieval, prompt construction, and Gemini analysis."""

from __future__ import annotations

from app.integrations.github.github_service import GitHubService
from app.integrations.llm.llm_service import LLMService
from app.integrations.llm.prompt_service import changelog_prompt
from app.models.changelog import ChangelogResult


class ChangelogService:
    """Existing changelog pipeline, extracted from the original FastAPI handler."""

    def __init__(
        self,
        github_service: GitHubService | None = None,
        llm_service: LLMService | None = None,
    ) -> None:
        self._github = github_service or GitHubService()
        self._llm = llm_service or LLMService()

    def generate(self, owner: str, repo: str, limit: int | None = None) -> ChangelogResult:
        commits = self._github.list_commits(owner, repo, limit=limit)
        processed = self._github.get_processed_commits(owner, repo, commits)
        prompt = changelog_prompt(processed)
        return self._llm.analyze_changelog(prompt)

"""Orchestrates GitHub retrieval, prompt construction, and Gemini analysis."""

from __future__ import annotations

from typing import Any

from app.integrations.github.github_service import GitHubService
from app.integrations.llm.llm_service import LLMService
from app.integrations.llm.prompt_service import changelog_prompt
from app.models.changelog import ChangelogResult, ProcessedCommit
from app.services.context_engineering import ContextEngineeringService
from app.core.guardrails import evidence_text_for_commits


class ChangelogService:
    """Existing changelog pipeline, extracted from the original FastAPI handler."""

    def __init__(
        self,
        github_service: GitHubService | None = None,
        llm_service: LLMService | None = None,
        context_service: ContextEngineeringService | None = None,
    ) -> None:
        self._github = github_service or GitHubService()
        self._llm = llm_service or LLMService()
        self._context = context_service or ContextEngineeringService()

    def generate(self, owner: str, repo: str, limit: int | None = None) -> ChangelogResult:
        commits = self._github.list_commits(owner, repo, limit=limit)
        processed = self._github.get_processed_commits(owner, repo, commits)
        return self.analyze_commits(processed)

    def generate_context_aware(
        self,
        owner: str,
        repo: str,
        limit: int | None = None,
    ) -> tuple[ChangelogResult, dict[str, Any]]:
        """Generate a changelog using filtered, bounded repository context."""

        commits = self._github.list_commits(owner, repo, limit=limit)
        processed = self._github.get_processed_commits(owner, repo, commits)
        context = self._context.prepare(owner, repo, processed)
        result = self.analyze_commits(processed, context=context)
        return result, context["context_metadata"]

    def analyze_commits(
        self,
        commits: list[ProcessedCommit],
        context: dict[str, Any] | None = None,
    ) -> ChangelogResult:
        """Analyze already retrieved commits without repeating GitHub requests."""

        prompt = changelog_prompt(context if context is not None else commits)
        evidence_text = evidence_text_for_commits(commits)
        return self._llm.analyze_changelog(prompt, evidence_text=evidence_text)

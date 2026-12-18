"""Reusable MCP prompt templates for Changelog Analyzer."""

from __future__ import annotations

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field


def register_changelog_prompts(server: FastMCP) -> None:
    @server.prompt(
        name="analyze_repository_changes",
        description="Instruct an MCP client to investigate and summarize repository changes.",
    )
    def analyze_repository_changes(
        owner: str,
        repo: str,
        limit: Annotated[int, Field(ge=1, le=100)] = 10,
    ) -> str:
        return (
            f"Investigate the latest {limit} commits in GitHub repository "
            f"{owner}/{repo}. Use the generate_changelog MCP tool. Report the "
            "validated summary, overall summary, features, bug fixes, improvements, "
            "and breaking changes. Do not claim analysis occurred unless the tool returns it."
        )

    @server.prompt(
        name="summarize_commit",
        description="Instruct an MCP client to explain one specific GitHub commit.",
    )
    def summarize_commit(owner: str, repo: str, commit_sha: str) -> str:
        return (
            f"Retrieve commit {commit_sha} from GitHub repository {owner}/{repo} "
            "using the get_commit_details MCP tool. Explain the commit's purpose "
            "and summarize its changed files. Base the explanation only on tool output "
            "and do not infer changes that are not returned."
        )

    @server.prompt(
        name="review_potential_breaking_changes",
        description="Instruct an MCP client to inspect repository changes for breaking changes.",
    )
    def review_potential_breaking_changes(
        owner: str,
        repo: str,
        limit: Annotated[int, Field(ge=1, le=100)] = 10,
    ) -> str:
        return (
            f"Review up to {limit} recent commits in GitHub repository {owner}/{repo}. "
            "Use get_repository_commits and get_commit_details to inspect the changes. "
            "Identify only evidence-supported potential breaking changes, note uncertainties, "
            "and do not claim no breaking changes exist unless the available tool output supports it."
        )

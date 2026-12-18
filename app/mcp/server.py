"""Standalone MCP server entry point using stdio transport."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from app.integrations.github.github_service import GitHubService
from app.mcp.prompts.changelog_prompts import register_changelog_prompts
from app.mcp.resources.changelog_resources import register_changelog_resources
from app.mcp.tools.changelog_tools import register_changelog_tools
from app.services.changelog_service import ChangelogService


def create_mcp_server(
    github_service: GitHubService | None = None,
    changelog_service: ChangelogService | None = None,
) -> FastMCP:
    """Create and configure the MCP server with existing application services."""

    github_service = github_service or GitHubService()
    changelog_service = changelog_service or ChangelogService(github_service=github_service)

    server = FastMCP(
        name="Changelog Analyzer",
        instructions=(
            "Use the GitHub and changelog tools to inspect repositories "
            "and generate validated changelogs."
        ),
    )
    register_changelog_tools(server, github_service, changelog_service)
    register_changelog_resources(server)
    register_changelog_prompts(server)
    return server


mcp = create_mcp_server()


if __name__ == "__main__":
    mcp.run(transport="stdio")

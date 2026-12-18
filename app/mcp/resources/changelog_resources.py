"""Read-only MCP resources for Changelog Analyzer."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from app.models.changelog import ChangelogResult


def register_changelog_resources(server: FastMCP) -> None:
    @server.resource(
        uri="changelog://about",
        name="Changelog Analyzer About",
        description="Application description and supported capabilities.",
        mime_type="text/markdown",
    )
    def about() -> str:
        return (
            "# Changelog Analyzer\n\n"
            "Retrieves GitHub commit history and changed-file details, builds a "
            "changelog prompt, asks Google's Gemini model to analyze the changes, "
            "and validates the response as a structured ChangelogResult.\n\n"
            "Supported operations:\n"
            "- Retrieve repository commits\n"
            "- Retrieve commit details and changed files\n"
            "- Generate a validated changelog\n"
        )

    @server.resource(
        uri="changelog://workflow",
        name="Changelog Analyzer Workflow",
        description="Description of the application's real processing workflow.",
        mime_type="text/markdown",
    )
    def workflow() -> str:
        return (
            "# Changelog Analyzer Workflow\n\n"
            "1. GitHubService retrieves commits for an owner/repository pair.\n"
            "2. GitHubService retrieves commit details and changed-file information.\n"
            "3. PromptService constructs the changelog analysis prompt.\n"
            "4. LLMService sends the prompt to Gemini.\n"
            "5. OutputParser extracts JSON and validates it as ChangelogResult.\n"
            "6. FastAPI or MCP exposes the validated result.\n"
        )

    @server.resource(
        uri="changelog://output-schema",
        name="Changelog Output Schema",
        description="The existing Pydantic ChangelogResult JSON schema.",
        mime_type="application/json",
    )
    def output_schema() -> dict:
        return ChangelogResult.model_json_schema()

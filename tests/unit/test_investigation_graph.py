"""Tests for LangGraph repository investigation orchestration."""

from unittest.mock import MagicMock

from app.agents.graph import create_investigation_graph
from app.core.exceptions import ChangelogParseError, GitHubRateLimitError, LLMError
from app.models.changelog import ChangedFile, ChangelogResult, ProcessedCommit


def _commit() -> ProcessedCommit:
    return ProcessedCommit(
        sha="abc123456789",
        message="Refactor auth and update dependencies",
        author="Ada Lovelace",
        date="2025-01-01T00:00:00Z",
        files=[
            ChangedFile(
                filename="requirements.txt",
                status="modified",
                additions=1,
                deletions=0,
                patch=None,
            ),
            ChangedFile(
                filename="docs/guide.md",
                status="modified",
                additions=2,
                deletions=0,
                patch="@@",
            ),
        ],
    )


def _run(graph, thread_id="investigation:test"):
    return graph.invoke(
        {
            "owner": "octocat",
            "repo": "hello-world",
            "limit": 5,
            "thread_id": thread_id,
            "current_status": "pending",
        },
        config={"configurable": {"thread_id": thread_id}},
    )


def test_investigation_graph_generates_report_from_existing_services():
    github = MagicMock()
    github.list_commits.return_value = [{"sha": "abc123456789"}]
    github.to_processed_commits.return_value = [_commit()]
    github.get_commit_details.return_value = {"files": []}
    github.extract_changed_files.return_value = _commit().files
    changelog = MagicMock()
    changelog.analyze_commits.return_value = ChangelogResult(
        summary="Auth refactored",
        overall_summary="Authentication code was reorganized.",
        features=[],
        bug_fixes=[],
        improvements=["Refactored authentication"],
        breaking_changes=["The login call may have changed."],
    )
    graph = create_investigation_graph(github, changelog)

    result = _run(graph)

    assert result["current_status"] == "completed"
    assert result["report"].potential_breaking_changes[0].classification == "potential"
    assert "requirements.txt" in result["report"].change_categories.dependency_changes[0]
    assert result["report"].change_categories.documentation == ["docs/guide.md"]
    github.list_commits.assert_called_once_with("octocat", "hello-world", limit=5)
    changelog.analyze_commits.assert_called_once()


def test_investigation_graph_routes_empty_repository_to_empty_report():
    github = MagicMock()
    github.list_commits.return_value = []
    changelog = MagicMock()
    graph = create_investigation_graph(github, changelog)

    result = _run(graph)

    assert result["current_status"] == "empty"
    assert result["report"].commit_count == 0
    assert result["report"].changelog is None
    changelog.analyze_commits.assert_not_called()


def test_repository_failure_is_routed_to_error_node():
    github = MagicMock()
    github.list_commits.side_effect = GitHubRateLimitError("rate limit")
    graph = create_investigation_graph(github, MagicMock())

    result = _run(graph)

    assert result["current_status"] == "failed"
    assert result["error_status_code"] == 429
    assert result.get("report") is None


def test_analysis_failure_is_not_reported_as_success():
    github = MagicMock()
    github.list_commits.return_value = [{"sha": "abc123456789"}]
    github.to_processed_commits.return_value = [_commit()]
    github.get_commit_details.return_value = {"files": []}
    github.extract_changed_files.return_value = _commit().files
    changelog = MagicMock()
    changelog.analyze_commits.side_effect = LLMError("Gemini failed")
    graph = create_investigation_graph(github, changelog)

    result = _run(graph)

    assert result["current_status"] == "failed"
    assert result["error_status_code"] == 502
    assert result.get("report") is None


def test_checkpoints_are_isolated_by_thread_id():
    github = MagicMock()
    github.list_commits.return_value = []
    graph = create_investigation_graph(github, MagicMock())
    first = _run(graph, "investigation:first")
    second = _run(graph, "investigation:second")

    first_state = graph.get_state(
        {"configurable": {"thread_id": "investigation:first"}}
    )
    second_state = graph.get_state(
        {"configurable": {"thread_id": "investigation:second"}}
    )

    assert first["report"].thread_id != second["report"].thread_id
    assert first_state.values["thread_id"] == "investigation:first"
    assert second_state.values["thread_id"] == "investigation:second"


def test_context_preparation_failure_is_not_reported_as_success():
    github = MagicMock()
    github.list_commits.return_value = [{"sha": "abc123456789"}]
    github.to_processed_commits.return_value = [_commit()]
    github.get_commit_details.return_value = {"files": []}
    github.extract_changed_files.return_value = _commit().files
    context = MagicMock()
    context.prepare.side_effect = RuntimeError("context failure")
    graph = create_investigation_graph(github, MagicMock(), context_service=context)

    result = _run(graph)

    assert result["current_status"] == "failed"
    assert result["error_status_code"] == 500
    assert result.get("report") is None


def test_missing_useful_context_routes_to_empty_report():
    github = MagicMock()
    github.list_commits.return_value = [{"sha": "abc123456789"}]
    github.to_processed_commits.return_value = [_commit()]
    github.get_commit_details.return_value = {"files": []}
    github.extract_changed_files.return_value = _commit().files
    context = MagicMock()
    context.prepare.return_value = {
        "context_metadata": {
            "useful_context": False,
            "estimated_token_count": 1,
        }
    }
    graph = create_investigation_graph(github, MagicMock(), context_service=context)

    result = _run(graph)

    assert result["current_status"] == "completed"
    assert result["report"].changelog is None


def test_invalid_llm_output_is_routed_to_parse_error():
    github = MagicMock()
    github.list_commits.return_value = [{"sha": "abc123456789"}]
    github.to_processed_commits.return_value = [_commit()]
    github.get_commit_details.return_value = {"files": []}
    github.extract_changed_files.return_value = _commit().files
    changelog = MagicMock()
    changelog.analyze_commits.side_effect = ChangelogParseError("invalid schema")
    graph = create_investigation_graph(github, changelog)

    result = _run(graph)

    assert result["current_status"] == "failed"
    assert result["error_status_code"] == 502

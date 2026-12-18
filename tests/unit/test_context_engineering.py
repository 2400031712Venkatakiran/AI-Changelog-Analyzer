"""Focused tests for deterministic context engineering."""

from app.config import Settings
from app.models.changelog import ChangedFile, ProcessedCommit
from app.services.context_engineering import ContextEngineeringService


def _commit(files: list[ChangedFile], message: str = "Update API schema") -> ProcessedCommit:
    return ProcessedCommit(
        sha="abc123456789",
        message=message,
        author="Ada",
        date="2025-01-01T00:00:00Z",
        files=files,
    )


def test_collect_filter_prioritize_and_assemble_context():
    commits = [_commit([
        ChangedFile(filename="src/api.py", status="modified", additions=20, deletions=3, patch="@@ -1 +1 @@\n-def old():"),
        ChangedFile(filename="package-lock.json", status="modified", additions=100, deletions=100, patch="{}"),
        ChangedFile(filename="dist/bundle.js", status="added", additions=500, deletions=0, patch="generated"),
        ChangedFile(filename="assets/logo.png", status="added", additions=0, deletions=0, patch=None),
    ])]
    service = ContextEngineeringService(Settings(_env_file=None))

    context = service.prepare("octocat", "hello-world", commits)

    metadata = context["context_metadata"]
    assert metadata["total_commits_retrieved"] == 1
    assert metadata["total_files_changed"] == 4
    assert metadata["files_selected"] == 1
    assert metadata["files_filtered"] == 3
    assert context["repository"] == {"owner": "octocat", "repo": "hello-world"}
    assert context["important_changed_files"][0]["filename"] == "src/api.py"
    assert context["relevant_code_diffs"][0]["filename"] == "src/api.py"
    assert any("lock file" in item["reason"] for item in metadata["filtered_files"])


def test_missing_diffs_and_empty_commits_are_safe():
    service = ContextEngineeringService(Settings(_env_file=None))

    empty = service.prepare("octocat", "empty", [])
    missing = service.prepare(
        "octocat",
        "missing",
        [_commit([
            ChangedFile(filename="README.md", status="modified", additions=1, deletions=0, patch=None),
        ], message="")],
    )

    assert empty["context_metadata"]["useful_context"] is False
    assert empty["context_metadata"]["estimated_token_count"] >= 1
    assert missing["context_metadata"]["files_selected"] == 1
    assert missing["context_metadata"]["total_files_changed"] == 1
    assert missing["relevant_code_diffs"] == []


def test_priority_favors_api_config_dependency_and_status():
    service = ContextEngineeringService(Settings(_env_file=None))
    api_score, api_reasons = service._file_priority("src/routes/api.ts", "removed")
    docs_score, _ = service._file_priority("docs/guide.md", "modified")

    assert api_score > docs_score
    assert any("API" in reason or "api" in reason for reason in api_reasons)


def test_token_budget_and_diff_limit_enforce_truncation():
    settings = Settings(
        context_token_budget=256,
        context_max_diff_chars=50,
        _env_file=None,
    )
    service = ContextEngineeringService(settings)
    commits = [
        _commit([
            ChangedFile(
                filename=f"src/file_{index}.py",
                status="modified",
                additions=100,
                deletions=100,
                patch=("x" * 500),
            )
            for index in range(20)
        ])
    ]

    context = service.prepare("octocat", "hello-world", commits)
    metadata = context["context_metadata"]

    assert metadata["estimated_token_count"] <= metadata["token_budget"] + 10
    assert metadata["truncated"] is True
    assert len(context["relevant_code_diffs"][0]["patch"]) <= 50 + len("\n...[diff truncated safely]")

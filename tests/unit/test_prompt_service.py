"""Prompt construction includes commit data and the JSON schema."""

from app.integrations.llm.prompt_service import changelog_prompt
from app.models.changelog import ChangedFile, ProcessedCommit


def test_prompt_includes_commit_message_and_schema():
    commits = [
        ProcessedCommit(
            sha="abc123",
            message="Add login form",
            author="Ada",
            date="2024-01-01T00:00:00Z",
            files=[
                ChangedFile(
                    filename="auth.py",
                    status="modified",
                    additions=1,
                    deletions=0,
                    patch="+login",
                )
            ],
        )
    ]
    prompt = changelog_prompt(commits)
    assert "Add login form" in prompt
    assert "auth.py" in prompt
    assert "breaking_changes" in prompt
    assert "Return only valid JSON" in prompt

"""Structured changelog and commit models."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChangedFile(BaseModel):
    """A file changed in a GitHub commit."""

    filename: str
    status: str
    additions: int
    deletions: int
    patch: str | None = None


class ProcessedCommit(BaseModel):
    """Commit metadata plus changed-file details used by the prompt."""

    sha: str
    message: str
    author: str
    date: str
    files: list[ChangedFile] = Field(default_factory=list)

    def to_prompt_dict(self) -> dict[str, Any]:
        """Serialize using the original key names the prompt previously received."""

        return {
            "sha": self.sha,
            "Commit:": self.message,
            "Author:": self.author,
            "Date:": self.date,
            "files": [file.model_dump() for file in self.files],
        }


class ChangelogResult(BaseModel):
    """Validated Gemini changelog output."""

    model_config = ConfigDict(extra="ignore")

    summary: str
    overall_summary: str
    features: list[str] = Field(default_factory=list)
    bug_fixes: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    breaking_changes: list[str] = Field(default_factory=list)

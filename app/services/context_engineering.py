"""Deterministic context collection, filtering, prioritization, and assembly."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from app.config import Settings, get_settings
from app.models.changelog import ProcessedCommit


class ContextEngineeringService:
    """Prepare bounded repository context for Gemini analysis."""

    _LOCK_SUFFIXES = {
        ".lock",
        "-lock.json",
        ".lockb",
    }
    _LOCK_NAMES = {
        "cargo.lock",
        "gemfile.lock",
        "go.sum",
        "package-lock.json",
        "pnpm-lock.yaml",
        "poetry.lock",
        "pipfile.lock",
        "yarn.lock",
    }
    _GENERATED_DIRS = {
        "dist",
        "build",
        "coverage",
        "target",
        "vendor",
        "node_modules",
        "__pycache__",
        ".next",
    }
    _BINARY_SUFFIXES = {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".ico",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".bin",
        ".woff",
        ".woff2",
    }

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Use a documented four-character approximation for prompt-size estimation."""

        if not text:
            return 0
        return max(1, (len(text) + 3) // 4)

    def _is_lock_file(self, filename: str) -> bool:
        name = PurePosixPath(filename).name.lower()
        return name in self._LOCK_NAMES or name.endswith(tuple(self._LOCK_SUFFIXES))

    def _is_generated(self, filename: str) -> bool:
        path = PurePosixPath(filename)
        return any(part.lower() in self._GENERATED_DIRS for part in path.parts)

    def _is_binary(self, filename: str) -> bool:
        return PurePosixPath(filename).suffix.lower() in self._BINARY_SUFFIXES

    def _file_priority(self, filename: str, status: str) -> tuple[int, list[str]]:
        name = PurePosixPath(filename).name.lower()
        path = filename.lower()
        path_parts = {part.lower() for part in PurePosixPath(filename).parts}
        stem = PurePosixPath(filename).stem.lower()
        score = 0
        reasons: list[str] = []

        if "api" in path_parts or stem == "api" or stem.startswith("api_"):
            score += 50
            reasons.append("API-related file")
        if "schema" in path or "migration" in path or path.endswith(".sql"):
            score += 50
            reasons.append("potential API, schema, or migration change")
        if name in {
            "package.json",
            "pyproject.toml",
            "requirements.txt",
            "cargo.toml",
            "go.mod",
            "gemfile",
            "pom.xml",
        }:
            score += 40
            reasons.append("dependency or build configuration change")
        if "config" in path or name.startswith(".env") or name in {"dockerfile", "docker-compose.yml"}:
            score += 35
            reasons.append("configuration change")
        if path.endswith((".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".cs", ".c", ".cpp", ".h")):
            score += 30
            reasons.append("source-code change")
        if status == "removed":
            score += 25
            reasons.append("removed file")
        elif status == "renamed":
            score += 20
            reasons.append("renamed file")
        elif status == "added":
            score += 15
            reasons.append("added file")
        elif status == "modified":
            score += 10
            reasons.append("modified file")
        if PurePosixPath(filename).suffix.lower() in {".md", ".rst", ".adoc"}:
            score -= 5
            reasons.append("documentation change")
        return score, reasons

    def prepare(
        self,
        owner: str,
        repo: str,
        commits: list[ProcessedCommit],
        commit_details: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Collect commit/file metadata, filter low-value files, rank, and fit a token budget."""

        del commit_details  # Commit files already contain the GitHub detail data; details are not fetched again.

        total_files = sum(len(commit.files) for commit in commits)
        candidates: list[dict[str, Any]] = []
        filtered: list[dict[str, Any]] = []
        all_selection_reasons: list[str] = []

        for commit in commits:
            commit_message = (commit.message or "").strip()
            message_relevance = bool(commit_message)
            if message_relevance:
                all_selection_reasons.append(
                    f"Commit {commit.sha[:7]} included for its commit summary."
                )
            for changed_file in commit.files:
                filename = changed_file.filename
                status = changed_file.status
                low_value: str | None = None
                if self._settings.context_filter_lock_files and self._is_lock_file(filename):
                    low_value = "lock file"
                elif self._settings.context_filter_generated and self._is_generated(filename):
                    low_value = "generated or dependency-directory file"
                elif self._settings.context_filter_binary and self._is_binary(filename):
                    low_value = "large or binary file"
                if low_value:
                    filtered.append({
                        "filename": filename,
                        "reason": low_value,
                    })
                    continue

                score, reasons = self._file_priority(filename, status)
                patch = changed_file.patch
                candidates.append({
                    "commit_sha": commit.sha,
                    "filename": filename,
                    "status": status,
                    "additions": changed_file.additions,
                    "deletions": changed_file.deletions,
                    "patch": patch,
                    "priority": score,
                    "selection_reasons": reasons,
                })

        candidates.sort(
            key=lambda item: (
                item["priority"],
                item["commit_sha"],
                item["filename"],
            ),
            reverse=True,
        )

        commit_summaries: list[dict[str, str]] = [
            {
                "sha": commit.sha,
                "message": commit.message,
                "author": commit.author,
                "timestamp": commit.date,
            }
            for commit in commits
        ]

        selected_files: list[dict[str, Any]] = []
        diffs: list[dict[str, Any]] = []
        truncated = False
        budget = self._settings.context_token_budget

        max_diff_chars = self._settings.context_max_diff_chars
        for candidate in candidates:
            patch = candidate["patch"]
            if patch:
                patch_text = patch[:max_diff_chars]
                if len(patch) > max_diff_chars:
                    patch_text += "\n...[diff truncated safely]"
                    truncated = True
            else:
                patch_text = None

            file_record = {
                "commit_sha": candidate["commit_sha"],
                "filename": candidate["filename"],
                "status": candidate["status"],
                "additions": candidate["additions"],
                "deletions": candidate["deletions"],
                "selection_reasons": candidate["selection_reasons"],
            }
            proposed_files = [*selected_files, file_record]
            proposed_diffs = list(diffs)
            if patch_text:
                proposed_diffs = [
                    *proposed_diffs,
                    {
                        "commit_sha": candidate["commit_sha"],
                        "filename": candidate["filename"],
                        "patch": patch_text,
                    },
                ]
            proposed_text = str({
                "repository": {"owner": owner, "repo": repo},
                "commits": commit_summaries,
                "important_changed_files": proposed_files,
                "relevant_code_diffs": proposed_diffs,
            })
            if self.estimate_tokens(proposed_text) > budget:
                truncated = True
                break

            selected_files = proposed_files
            if patch_text:
                diffs.append({
                    "commit_sha": candidate["commit_sha"],
                    "filename": candidate["filename"],
                    "patch": patch_text,
                })
            all_selection_reasons.extend(
                f"{candidate['filename']}: {reason}"
                for reason in candidate["selection_reasons"]
            )

        assembled_text = str({
            "repository": {"owner": owner, "repo": repo},
            "commits": commit_summaries,
            "important_changed_files": selected_files,
            "relevant_code_diffs": diffs,
        })
        estimated_tokens = self.estimate_tokens(assembled_text)

        if estimated_tokens > budget:
            truncated = True
            while commit_summaries and estimated_tokens > budget:
                commit_summaries = commit_summaries[:-1]
                assembled_text = str({
                    "repository": {"owner": owner, "repo": repo},
                    "commits": commit_summaries,
                    "important_changed_files": selected_files,
                    "relevant_code_diffs": diffs,
                })
                estimated_tokens = self.estimate_tokens(assembled_text)
            while selected_files and estimated_tokens > budget:
                selected_files = selected_files[:-1]
                selected_keys = {
                    (item["commit_sha"], item["filename"])
                    for item in selected_files
                }
                diffs = [
                    item
                    for item in diffs
                    if (item["commit_sha"], item["filename"]) in selected_keys
                ]
                assembled_text = str({
                    "repository": {"owner": owner, "repo": repo},
                    "commits": commit_summaries,
                    "important_changed_files": selected_files,
                    "relevant_code_diffs": diffs,
                })
                estimated_tokens = self.estimate_tokens(assembled_text)

        metadata = {
            "total_commits_retrieved": len(commits),
            "total_files_changed": total_files,
            "files_selected": len(selected_files),
            "files_filtered": len(filtered),
            "estimated_token_count": estimated_tokens,
            "token_budget": budget,
            "truncated": truncated or estimated_tokens > budget,
            "filtered_files": filtered,
            "context_selection_reasons": list(dict.fromkeys(all_selection_reasons)),
            "useful_context": bool(commit_summaries and (
                selected_files or any(commit.message.strip() for commit in commits)
            )),
        }
        context = {
            "repository": {"owner": owner, "repo": repo},
            "commit_summaries": commit_summaries,
            "important_changed_files": selected_files,
            "relevant_code_diffs": diffs,
            "change_metadata": {
                "total_commits": len(commits),
                "total_files_changed": total_files,
                "files_with_available_diffs": len(diffs),
            },
            "context_selection_reasons": metadata["context_selection_reasons"],
            "context_metadata": metadata,
        }
        return context

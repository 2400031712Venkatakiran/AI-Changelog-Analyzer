"""Small evidence-based classifiers shared by investigation nodes."""

from pathlib import PurePosixPath
import re

from app.models.changelog import ProcessedCommit

_REFACTOR_RE = re.compile(r"\brefactor(?:ing)?\b", re.IGNORECASE)
_DOCUMENTATION_SUFFIXES = {".md", ".rst", ".adoc"}
_DEPENDENCY_MANIFESTS = {
    "cargo.lock",
    "cargo.toml",
    "composer.json",
    "composer.lock",
    "gemfile",
    "gemfile.lock",
    "go.mod",
    "go.sum",
    "package-lock.json",
    "package.json",
    "pipfile",
    "pipfile.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "pyproject.toml",
    "requirements.txt",
    "yarn.lock",
}
_DECLARATION_RE = re.compile(
    r"^\s*([+-])\s*(?:(?:export|default)\s+)*(?:async\s+)?"
    r"(?:def|function|class|interface|type)\s+([A-Za-z_$][\w$]*)\b.*"
)


def is_documentation_file(filename: str) -> bool:
    path = PurePosixPath(filename)
    return "docs" in path.parts or path.suffix.lower() in _DOCUMENTATION_SUFFIXES


def is_dependency_manifest(filename: str) -> bool:
    return PurePosixPath(filename).name.lower() in _DEPENDENCY_MANIFESTS


def refactoring_messages(commits: list[ProcessedCommit]) -> list[str]:
    return [commit.message for commit in commits if _REFACTOR_RE.search(commit.message)]


def potential_breaking_diff_signals(
    commits: list[ProcessedCommit],
) -> list[tuple[str, list[str]]]:
    """Return potential risks with concrete paths or patch lines as supporting evidence."""

    findings: list[tuple[str, list[str]]] = []
    for commit in commits:
        for changed_file in commit.files:
            filename = changed_file.filename
            patch_lines = (changed_file.patch or "").splitlines()
            removed_declarations: dict[str, str] = {}
            added_declarations: dict[str, str] = {}
            for line in patch_lines:
                match = _DECLARATION_RE.match(line)
                if not match:
                    continue
                sign, name = match.groups()
                (removed_declarations if sign == "-" else added_declarations)[name] = line[1:].strip()

            for name, old_signature in removed_declarations.items():
                new_signature = added_declarations.get(name)
                if new_signature:
                    if old_signature != new_signature:
                        findings.append(
                            (
                                f"Potential signature change for {name} in {filename}.",
                                [f"{filename}: {old_signature}", f"{filename}: {new_signature}"],
                            )
                        )
                else:
                    findings.append(
                        (
                            f"Potential removed or renamed declaration {name} in {filename}.",
                            [f"{filename}: {old_signature}"],
                        )
                    )

            normalized_path = filename.lower()
            if ".env" in PurePosixPath(filename).name.lower() or "config" in normalized_path:
                findings.append(
                    (
                        f"Configuration-related file changed: {filename}; review compatibility.",
                        [f"{filename} ({changed_file.status})"],
                    )
                )
            if (
                "migration" in normalized_path
                or "schema" in PurePosixPath(filename).name.lower()
                or PurePosixPath(filename).suffix.lower() == ".sql"
            ):
                findings.append(
                    (
                        f"Database schema or migration file changed: {filename}; review compatibility.",
                        [f"{filename} ({changed_file.status})"],
                    )
                )
            if is_dependency_manifest(filename):
                findings.append(
                    (
                        f"Dependency manifest changed: {filename}; review version compatibility.",
                        [f"{filename} ({changed_file.status})"],
                    )
                )

    return findings

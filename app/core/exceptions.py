"""Domain exceptions used by GitHub, LLM, and the HTTP layer."""


class ChangelogAnalyzerError(Exception):
    """Base error for the changelog analyzer."""


class GitHubAPIError(ChangelogAnalyzerError):
    """GitHub REST API request failed."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class RepositoryNotFoundError(GitHubAPIError):
    """The requested owner/repo combination does not exist or is private."""


class GitHubAuthenticationError(GitHubAPIError):
    """The GitHub token is missing, invalid, or not authorized."""


class GitHubRateLimitError(GitHubAPIError):
    """GitHub rejected the request because of rate limiting."""


class LLMError(ChangelogAnalyzerError):
    """Gemini request or configuration failed."""


class LLMConfigurationError(LLMError):
    """Gemini is not configured correctly."""


class ChangelogParseError(ChangelogAnalyzerError):
    """The model response was not valid changelog JSON."""


class LangSmithEvaluationError(ChangelogAnalyzerError):
    """LangSmith dataset or experiment integration failed."""

"""Shared graph-node failure routing and status handling."""

import logging
from typing import Literal

from langgraph.errors import NodeError
from langgraph.types import Command

from app.agents.state import InvestigationState
from app.core.exceptions import (
    ChangelogParseError,
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubRateLimitError,
    LLMConfigurationError,
    LLMError,
    RepositoryNotFoundError,
)

logger = logging.getLogger(__name__)


def _safe_error_details(error: BaseException) -> tuple[str, str, int]:
    if isinstance(error, RepositoryNotFoundError):
        return type(error).__name__, str(error), 404
    if isinstance(error, GitHubAuthenticationError):
        return type(error).__name__, "GitHub authentication failed", 401
    if isinstance(error, GitHubRateLimitError):
        return type(error).__name__, "GitHub API rate limit exceeded", 429
    if isinstance(error, GitHubAPIError):
        return type(error).__name__, "Failed to retrieve GitHub data", 502
    if isinstance(error, LLMConfigurationError):
        return type(error).__name__, str(error), 500
    if isinstance(error, ChangelogParseError):
        return type(error).__name__, str(error), 502
    if isinstance(error, LLMError):
        return type(error).__name__, "Failed to generate changelog from the language model", 502
    return type(error).__name__, "Repository investigation failed unexpectedly", 500


def route_node_error(
    state: InvestigationState,
    error: NodeError,
) -> Command[Literal["handle_error"]]:
    exception = error.error
    error_type, message, status_code = _safe_error_details(exception)
    logger.error("Investigation node %s failed: %s", error.node, error_type)
    return Command(
        update={
            "current_status": "failed",
            "error_type": error_type,
            "error_message": message,
            "error_status_code": status_code,
            "errors": [message],
        },
        goto="handle_error",
    )


def handle_error(state: InvestigationState) -> dict:
    return {"current_status": "failed"}

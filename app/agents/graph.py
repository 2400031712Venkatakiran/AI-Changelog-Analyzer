"""LangGraph repository investigation workflow."""

from functools import lru_cache
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy

from app.agents.nodes.breaking_changes_node import identify_potential_breaking_changes
from app.agents.nodes.commit_analysis_node import analyze_commits
from app.agents.nodes.context_node import prepare_repository_context
from app.agents.nodes.error_node import handle_error, route_node_error
from app.agents.nodes.report_node import generate_report
from app.agents.nodes.repository_node import retrieve_repository_data
from app.agents.routing import (
    route_after_context_preparation,
    route_after_repository_retrieval,
)
from app.agents.state import InvestigationState
from app.core.exceptions import (
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubRateLimitError,
    LLMConfigurationError,
    LLMError,
    RepositoryNotFoundError,
)
from app.integrations.github.github_service import GitHubService
from app.services.changelog_service import ChangelogService
from app.services.context_engineering import ContextEngineeringService


def _retry_github_error(error: Exception) -> bool:
    return isinstance(error, GitHubAPIError) and not isinstance(
        error,
        (RepositoryNotFoundError, GitHubAuthenticationError, GitHubRateLimitError),
    )


def _retry_llm_error(error: Exception) -> bool:
    return isinstance(error, LLMError) and not isinstance(error, LLMConfigurationError)


def create_investigation_graph(
    github_service: GitHubService | None = None,
    changelog_service: ChangelogService | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    context_service: ContextEngineeringService | None = None,
) -> CompiledStateGraph[InvestigationState, Any, InvestigationState, InvestigationState]:
    """Build the investigation graph with injectable services for callers and tests."""

    github = github_service or GitHubService()
    changelog = changelog_service or ChangelogService(github_service=github)
    context = context_service or ContextEngineeringService()
    builder = StateGraph(InvestigationState)
    builder.add_node(
        "retrieve_repository_data",
        lambda state: retrieve_repository_data(state, github),
        retry_policy=RetryPolicy(
            max_attempts=2,
            initial_interval=0.5,
            max_interval=1.0,
            jitter=False,
            retry_on=_retry_github_error,
        ),
        error_handler=route_node_error,
    )
    builder.add_node(
        "prepare_repository_context",
        lambda state: prepare_repository_context(state, context),
        error_handler=route_node_error,
    )
    builder.add_node(
        "analyze_commits",
        lambda state: analyze_commits(state, changelog),
        retry_policy=RetryPolicy(
            max_attempts=2,
            initial_interval=0.5,
            max_interval=1.0,
            jitter=False,
            retry_on=_retry_llm_error,
        ),
        error_handler=route_node_error,
    )
    builder.add_node("identify_potential_breaking_changes", identify_potential_breaking_changes)
    builder.add_node("generate_report", generate_report)
    builder.add_node("handle_error", handle_error)
    builder.add_edge(START, "retrieve_repository_data")
    builder.add_conditional_edges(
        "retrieve_repository_data",
        route_after_repository_retrieval,
        {
            "handle_error": "handle_error",
            "generate_report": "generate_report",
            "prepare_repository_context": "prepare_repository_context",
        },
    )
    builder.add_conditional_edges(
        "prepare_repository_context",
        route_after_context_preparation,
        {
            "handle_error": "handle_error",
            "generate_report": "generate_report",
            "analyze_commits": "analyze_commits",
        },
    )
    builder.add_edge("analyze_commits", "identify_potential_breaking_changes")
    builder.add_edge("identify_potential_breaking_changes", "generate_report")
    builder.add_edge("generate_report", END)
    builder.add_edge("handle_error", END)
    return builder.compile(
        checkpointer=checkpointer if checkpointer is not None else InMemorySaver()
    )


@lru_cache
def get_investigation_graph(
) -> CompiledStateGraph[InvestigationState, Any, InvestigationState, InvestigationState]:
    """Return a process-wide graph and in-memory checkpointer."""

    return create_investigation_graph()

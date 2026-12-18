"""HTTP endpoint for the LangGraph repository investigation workflow."""

import logging
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from langgraph.graph.state import CompiledStateGraph
from pydantic import ValidationError

from app.agents.graph import get_investigation_graph
from app.agents.state import InvestigationState
from app.models.investigation import InvestigationReport
from app.core.guardrails import validate_commit_limit, validate_repository_name

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/ai_changelog_investigation",
    response_model=InvestigationReport,
)
def investigate_repository(
    owner: str = Query(
        ...,
        min_length=1,
        max_length=39,
        pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$",
    ),
    repo: str = Query(
        ...,
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$",
    ),
    limit: int = Query(default=10, ge=1, le=100),
    graph: CompiledStateGraph[
        InvestigationState,
        Any,
        InvestigationState,
        InvestigationState,
    ] = Depends(get_investigation_graph),
) -> InvestigationReport:
    validate_repository_name(owner, repo)
    validate_commit_limit(limit)
    thread_id = f"investigation:{uuid4()}"
    try:
        state = graph.invoke(
            {
                "owner": owner,
                "repo": repo,
                "limit": limit,
                "thread_id": thread_id,
                "current_status": "pending",
            },
            config={
                "configurable": {"thread_id": thread_id},
                "run_name": "repository-investigation",
                "tags": ["changelog-analyzer", "repository-investigation"],
                "metadata": {
                    "owner": owner,
                    "repo": repo,
                    "limit": limit,
                },
            },
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid investigation input") from exc
    except Exception as exc:
        logger.exception("Unexpected repository investigation workflow failure")
        raise HTTPException(
            status_code=500,
            detail="Repository investigation failed unexpectedly",
        ) from exc

    if state.get("current_status") == "failed":
        raise HTTPException(
            status_code=state.get("error_status_code", 500),
            detail=state.get("error_message", "Repository investigation failed"),
        )
    report = state.get("report")
    if report is None:
        logger.error("Investigation graph completed without a report for %s/%s", owner, repo)
        raise HTTPException(status_code=500, detail="Investigation workflow returned no report")
    return report

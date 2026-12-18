"""FastAPI application entrypoint."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes.changelog import router as changelog_router
from app.api.routes.investigation import router as investigation_router
from app.core.exceptions import (
    ChangelogAnalyzerError,
    ChangelogParseError,
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubRateLimitError,
    LLMConfigurationError,
    LLMError,
    RepositoryNotFoundError,
)
from app.core.logging import configure_logging


def _error_payload(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail})


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RepositoryNotFoundError)
    async def not_found_handler(_request: Request, exc: RepositoryNotFoundError) -> JSONResponse:
        return _error_payload(404, str(exc))

    @app.exception_handler(GitHubAuthenticationError)
    async def github_auth_handler(
        _request: Request,
        exc: GitHubAuthenticationError,
    ) -> JSONResponse:
        return _error_payload(401, str(exc))

    @app.exception_handler(GitHubRateLimitError)
    async def github_rate_handler(
        _request: Request,
        exc: GitHubRateLimitError,
    ) -> JSONResponse:
        return _error_payload(429, str(exc))

    @app.exception_handler(GitHubAPIError)
    async def github_handler(_request: Request, exc: GitHubAPIError) -> JSONResponse:
        return _error_payload(502, "Failed to retrieve GitHub data")

    @app.exception_handler(LLMConfigurationError)
    async def llm_config_handler(
        _request: Request,
        exc: LLMConfigurationError,
    ) -> JSONResponse:
        return _error_payload(500, str(exc))

    @app.exception_handler(ChangelogParseError)
    async def parse_handler(_request: Request, exc: ChangelogParseError) -> JSONResponse:
        return _error_payload(502, str(exc))

    @app.exception_handler(LLMError)
    async def llm_handler(_request: Request, exc: LLMError) -> JSONResponse:
        return _error_payload(502, "Failed to generate changelog from the language model")

    @app.exception_handler(ChangelogAnalyzerError)
    async def domain_handler(_request: Request, exc: ChangelogAnalyzerError) -> JSONResponse:
        return _error_payload(500, "Internal server error")


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="Changelog Analyzer",
        description=(
            "Generate structured changelogs and investigate GitHub repository changes "
            "using Gemini and LangGraph."
        ),
        version="0.1.0",
    )
    register_exception_handlers(app)
    app.include_router(changelog_router)
    app.include_router(investigation_router)
    return app


app = create_app()

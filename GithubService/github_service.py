"""Compatibility re-export of the original GithubService functions."""

from app.integrations.github.github_service import (
    convert_data_into_response,
    get_commit_details,
    get_file_data,
    get_headers,
    get_processed_commit,
    get_requests,
)

__all__ = [
    "convert_data_into_response",
    "get_commit_details",
    "get_file_data",
    "get_headers",
    "get_processed_commit",
    "get_requests",
]

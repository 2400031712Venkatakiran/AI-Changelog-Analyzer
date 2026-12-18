# MCP Guide

## What MCP is

The Model Context Protocol (MCP) is a standard protocol for connecting AI
applications to external tools and read-only context. An MCP client discovers
capabilities from an MCP server, and the server executes operations or returns
application data.

## Project architecture

FastAPI and MCP are separate interfaces:

```text
FastAPI client -> FastAPI -> ChangelogService -> GitHubService / LLMService
MCP client     -> MCP server -> MCP tools -> shared GitHub / Context / LLM services
```

Both interfaces reuse the same GitHub, LLM, parser, model, and changelog
service implementations. MCP does not contain duplicate GitHub or Gemini
business logic.

## Tools

- `get_repository_commits(owner, repo, limit)`
- `get_commit_details(owner, repo, commit_sha)`
- `generate_changelog(owner, repo, limit)`
- `generate_context_aware_changelog(owner, repo, limit)`

An MCP client discovers these tools through protocol list/discovery operations.
Tool arguments are validated against Pydantic-generated JSON schemas and
additional repository/commit checks.

## Resources

- `changelog://about`
- `changelog://workflow`
- `changelog://output-schema`

Resources are readable application information. The output-schema resource is
generated from `ChangelogResult.model_json_schema()` instead of a duplicate
hardcoded schema.

## Prompts

- `analyze_repository_changes(owner, repo, limit)`
- `summarize_commit(owner, repo, commit_sha)`
- `review_potential_breaking_changes(owner, repo, limit)`

Prompts provide instructions to an MCP client. They do not execute tools or
perform repository analysis by themselves.

## Starting the server

```powershell
python -m app.mcp.server
```

The server uses stdio transport. MCP protocol messages are written to stdin/stdout.
Application logging must use stderr or file logging and must not contaminate
stdout protocol traffic.

## Example MCP client configuration

For an MCP client that accepts a command and arguments, configure:

```json
{
  "mcpServers": {
    "changelog-analyzer": {
      "command": "python",
      "args": [
        "-m",
        "app.mcp.server"
      ],
      "cwd": "C:\\Users\\Venkata Kiran\\Downloads\\projects\\ChangelogAnalyzer"
    }
  }
}
```

Verify the absolute working directory before using the example. The client
process will start the server as a child process and communicate over stdio.

## Environment

Set `GEMINI_API_KEY` for `generate_changelog`. `GITHUB_TOKEN` is optional but
provides higher GitHub API limits. Do not place credentials in MCP resources,
tool output, prompts, or client configuration files.

## Errors

The MCP tools return protocol errors for:

- Missing or invalid repositories
- Invalid commit SHAs
- Invalid commit limits
- Missing repositories
- GitHub authentication or rate-limit failures
- Gemini configuration or request failures
- Invalid or unparsable Gemini JSON

Successful responses are structured JSON only. API keys and environment values
are never included.

## Security and transport limitations

stdio is appropriate for local MCP client integration and does not provide
remote authentication. The current tools are read-only and do not accept
arbitrary URLs or shell commands. Authentication and authorization must be
implemented separately before exposing the server over a remote transport.

# Changelog Analyzer

FastAPI service that retrieves GitHub commit history and changed-file details, builds an analysis prompt, and asks Gemini for a structured changelog.

The project includes the FastAPI/Gemini foundation, a standalone MCP server,
and a LangGraph repository-investigation workflow.

## What the application does

1. `POST /ai_changelog_analyzer?owner=OWNER&repo=REPO` receives a repository identity.
2. The GitHub integration lists recent commits and fetches each commit's changed files.
3. The prompt service turns that data into a changelog prompt.
4. The Gemini client requests JSON output.
5. The output parser validates the JSON against a Pydantic schema before it is returned.

## Phase 4 and 5 architecture

```text
FastAPI -> LangGraph -> Context Engineering -> GitHub / Gemini
MCP     -> shared Changelog / GitHub / Context services
```

The LangGraph investigation sequence is:

1. Retrieve GitHub commits and changed-file details.
2. Prepare deterministic repository context.
3. Filter and prioritize files and diffs.
4. Fit the context to the token budget.
5. Analyze the prepared context with Gemini.
6. Identify potential breaking-change concerns.
7. Generate the structured investigation report.

Context engineering filters lock files, generated/dependency directories, and
known binary formats. It prioritizes APIs, schemas, migrations,
configuration, dependency manifests, source code, and modification type.
It estimates tokens with a four-character approximation and truncates patches
at configurable character and token limits. It does not infer a change is
breaking solely from priority.

## Endpoints

- `POST /ai_changelog_analyzer?owner=OWNER&repo=REPO&limit=10`
- `POST /ai_changelog_investigation?owner=OWNER&repo=REPO&limit=10`

Example:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/ai_changelog_investigation?owner=octocat&repo=hello-world&limit=10"
```

## Project structure (Phase 1)

```text
ChangelogAnalyzer/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── api/
│   ├── core/
│   ├── integrations/github/
│   ├── integrations/llm/
│   ├── models/
│   └── services/
├── GithubService/          # compatibility re-exports
├── tests/
├── main.py                 # uvicorn compatibility entrypoint
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

Python 3.13 is the version used in the existing virtual environment.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` (do not commit `.env`) and set:

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Yes, for live changelog generation | Google AI Studio API key |
| `GITHUB_TOKEN` | Optional for public repos | Higher GitHub rate limits |
| `LLM_MODEL` | Optional | Defaults to `gemini-2.5-flash` |
| `LLM_TEMPERATURE` | Optional | Defaults to `0.5` |
| `LLM_TIMEOUT_MS` | Optional | Gemini HTTP timeout in milliseconds |
| `GITHUB_COMMIT_LIMIT` | Optional | Default number of commits (10) |
| `GITHUB_TIMEOUT_SECONDS` | Optional | GitHub HTTP timeout in seconds |
| `CONTEXT_TOKEN_BUDGET` | Optional | Estimated prompt context budget (12000) |
| `CONTEXT_MAX_DIFF_CHARS` | Optional | Maximum characters per selected patch (6000) |
| `CONTEXT_FILTER_GENERATED` | Optional | Filter generated/dependency directories (true) |
| `CONTEXT_FILTER_LOCK_FILES` | Optional | Filter lock files (true) |
| `CONTEXT_FILTER_BINARY` | Optional | Filter known binary formats (true) |

Get a Gemini key from [Google AI Studio](https://aistudio.google.com/apikey). Get a GitHub token from [GitHub token settings](https://github.com/settings/tokens).

## Run

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

`python main.py` still works and starts the same application.

Example request:

```bash
curl -X POST "http://127.0.0.1:8000/ai_changelog_analyzer?owner=octocat&repo=hello-world"
```

## Tests

Unit and API tests mock GitHub and Gemini. They do not need live credentials.

```bash
pytest
```

## MCP Server

Phase 2 adds a standalone MCP server. The MCP server uses the same existing
GitHub and changelog services and does not replace FastAPI.

Start the MCP server over local stdio:

```bash
python -m app.mcp.server
```

MCP tools include `get_repository_commits`, `get_commit_details`,
`generate_changelog`, and `generate_context_aware_changelog`. The
context-aware tool uses the same context engineering and changelog services as
LangGraph and FastAPI; MCP does not call LangGraph internally.

See [docs/MCP_GUIDE.md](docs/MCP_GUIDE.md) for MCP concepts, tool discovery,
resources, prompts, client configuration, and security limitations.

## LangGraph Investigation

The `POST /ai_changelog_investigation` endpoint runs the internal LangGraph
workflow while preserving the original changelog endpoint and MCP server.
Start FastAPI as above and see [docs/LANGGRAPH_GUIDE.md](docs/LANGGRAPH_GUIDE.md)
for graph routing, checkpointing, and invocation details.

## Compatibility

Root modules `main.py`, `llm_service.py`, `prompt_service.py`, and `GithubService/github_service.py` re-export the Phase 1 implementations so previous import paths keep working.

## Guardrails and observability

Repository names, commit limits, thread IDs, and request payload sizes are
validated before external operations. Commit messages and patches are wrapped
as untrusted repository content, and secret-like values are redacted in prompts,
logs, reports, and errors.

LangSmith tracing is optional:

```text
LANGSMITH_TRACING_ENABLED=true
LANGSMITH_API_KEY=<key>
LANGSMITH_PROJECT=changelog-analyzer
```

Leave tracing disabled unless credentials are configured. The application also
tracks GitHub/Gemini latency, context-preparation latency, request success and
failure counts, provider or estimated token usage, and configurable cost
estimates.

Run the offline retrieval evaluation:

```powershell
python -m app.evaluation.runner --dataset evaluation/dataset.json --output evaluation/results.json --k 5
```

Run the LangSmith experiment against the existing
`changelog-analyzer-evaluation` dataset:

```powershell
python -m app.evaluation.langsmith_experiment --dataset changelog-analyzer-evaluation --experiment changelog-analyzer-first-evaluation
```

Evaluate one selected dataset example only:

```powershell
python -m app.evaluation.langsmith_experiment --dataset changelog-analyzer-evaluation --experiment changelog-analyzer-first-evaluation --example-id <EXAMPLE_ID>
```

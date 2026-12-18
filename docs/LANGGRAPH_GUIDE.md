# LangGraph Investigation Workflow

LangGraph orchestrates the repository investigation as a `StateGraph`: nodes
perform service-backed work and edges determine what runs next. The existing
FastAPI and MCP interfaces remain independent; the graph is an internal
workflow and calls the existing Python services directly.

```text
START
  |
  v
Retrieve commits and changed files
  | empty -----------------------> Generate empty report
  | success
  v
Prepare deterministic repository context
  | failure --------------------> Error report
  | missing useful context -----> Generate report
  | success
  v
Analyze commits with existing Gemini pipeline
  v
Identify potential breaking changes
  v
Generate structured report
  v
 END
```

## State and routing

`InvestigationState` is the shared TypedDict state. Nodes read values such as
the repository and commit list, then return partial updates. Conditional
routing sends a successful retrieval with commits to analysis, an empty result
directly to report generation, and exhausted node failures to the error node.
LangGraph owns this execution flow; it is more than a manually chained
sequence because graph transitions, retries, and checkpoints are explicit.

## Context engineering

After commit retrieval, `ContextEngineeringService` collects commit summaries
and changed-file metadata already returned by `GitHubService`, filters
irrelevant files, prioritizes source/configuration/API/schema changes, and
assembles bounded text with available diffs. It records total commits/files,
selected/filtered files, estimated tokens, truncation state, and selection
reasons in graph state. A context failure routes to the error node.

## Checkpointing and thread IDs

The compiled graph uses LangGraph's in-memory `InMemorySaver`. Each API call
receives a unique `thread_id` and passes it through the graph configuration:

```python
config = {"configurable": {"thread_id": thread_id}}
result = graph.invoke(initial_state, config=config)
```

A thread ID selects the checkpoint stream for one workflow execution and
isolates it from other runs. Reusing the same ID allows LangGraph to access
that thread's saved state while the process remains alive. In-memory
checkpoints disappear when the process restarts; durable persistence is
intentionally out of scope.

## Existing services and report interpretation

The retrieval node uses `GitHubService` once to fetch commits and details.
`ChangelogService.analyze_commits()` passes those already-fetched commits
through the existing prompt, Gemini service, and Pydantic output parser without
repeating GitHub requests.

The report includes observed commit summaries and changed paths. Feature,
bug-fix, and improvement descriptions come from the existing LLM analysis.
Potential breaking-change findings combine the LLM's assessment with
evidence-backed signals in available patches, configuration/schema paths, and
dependency manifests. They are explicitly labeled **potential** and require
human review. Documentation and dependency-manifest changes are identified
from paths without asserting details unavailable in the diffs.

## Retry and error behavior

LangGraph retries transient GitHub API and Gemini request failures once.
Missing repositories, authentication failures, rate limits, configuration
errors, and invalid model output are not retried. After retries, node error
handlers route the failure to the graph's error node. The API maps known
failures to HTTP statuses and never returns a fabricated report after failure.

## Invoke the endpoint

Run FastAPI:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Call the investigation endpoint (inputs are query parameters):

```powershell
curl.exe -X POST "http://127.0.0.1:8000/ai_changelog_investigation?owner=octocat&repo=hello-world&limit=10"
```

The existing `/ai_changelog_analyzer` endpoint and the separate stdio MCP
server remain available.

## Guardrails and observability

Repository inputs are validated before graph execution. Repository text is
treated as untrusted prompt data, and secrets are redacted from logs and
reports. Optional LangSmith tracing is controlled by `LANGSMITH_TRACING_ENABLED`
and `LANGSMITH_API_KEY`; disabled tracing leaves graph behavior unchanged.
The graph and external services record latency and retry metrics through the
shared structured observability module.

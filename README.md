# Changelog Analyzer

FastAPI service that retrieves GitHub commit history and changed-file details, builds an analysis prompt, and asks Gemini for a structured changelog.

This is **Phase 1**: project foundation and AI integration. MCP and LangGraph are not part of this phase.

## What the application does

1. `POST /ai_changelog_analyzer?owner=OWNER&repo=REPO` receives a repository identity.
2. The GitHub integration lists recent commits and fetches each commit's changed files.
3. The prompt service turns that data into a changelog prompt.
4. The Gemini client requests JSON output.
5. The output parser validates the JSON against a Pydantic schema before it is returned.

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

## Compatibility

Root modules `main.py`, `llm_service.py`, `prompt_service.py`, and `GithubService/github_service.py` re-export the Phase 1 implementations so previous import paths keep working.

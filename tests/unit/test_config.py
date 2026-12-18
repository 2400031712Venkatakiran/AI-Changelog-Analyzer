"""Settings loading and environment aliases."""

from app.config import Settings, get_settings


def test_github_token_alias_from_legacy_key(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setenv("GITHUB_API_KEY", "legacy-token")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini")
    get_settings.cache_clear()
    settings = Settings()
    assert settings.github_token == "legacy-token"


def test_empty_secrets_become_none():
    settings = Settings(gemini_api_key="  ", github_token="")
    assert settings.gemini_api_key is None
    assert settings.github_token is None


def test_default_model_is_not_empty():
    settings = Settings(gemini_api_key="k", _env_file=None)
    assert settings.llm_model == "gemini-3.5-flash-lite"


def test_context_defaults():
    settings = Settings(gemini_api_key="k", _env_file=None)
    assert settings.context_token_budget == 12_000
    assert settings.context_max_diff_chars == 6_000
    assert settings.context_filter_generated is True
    assert settings.context_filter_lock_files is True
    assert settings.context_filter_binary is True

"""Tests for config + secrets resolution."""

from __future__ import annotations

import stat

import pytest

from fresh_eyes import config


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Point config_dir() at a tmp dir and clear relevant env vars."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for var in (
        "GEMINI_API_KEY",
        "MISTRAL_API_KEY",
        "DEEPSEEK_API_KEY",
        "FRESH_EYES_GEMINI_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)
    return tmp_path


def _write_config(text: str) -> None:
    config.config_path().parent.mkdir(parents=True, exist_ok=True)
    config.config_path().write_text(text)


# --- key resolution -------------------------------------------------------

def test_resolve_key_env_wins(monkeypatch):
    config.set_key("gemini", "from-file")
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert config.resolve_key("gemini", "GEMINI_API_KEY") == "from-env"


def test_resolve_key_falls_back_to_secrets():
    config.set_key("gemini", "from-file")
    assert config.resolve_key("gemini", "GEMINI_API_KEY") == "from-file"


def test_resolve_key_none_when_absent():
    assert config.resolve_key("gemini", "GEMINI_API_KEY") is None


# --- model resolution -----------------------------------------------------

def test_resolve_model_default():
    assert config.resolve_model("gemini", "FRESH_EYES_GEMINI_MODEL", "default-x") == "default-x"


def test_resolve_model_config_beats_default():
    _write_config('[reviewers.gemini]\nmodel = "cfg-model"\n')
    assert config.resolve_model("gemini", "FRESH_EYES_GEMINI_MODEL", "default-x") == "cfg-model"


def test_resolve_model_env_beats_config(monkeypatch):
    _write_config('[reviewers.gemini]\nmodel = "cfg-model"\n')
    monkeypatch.setenv("FRESH_EYES_GEMINI_MODEL", "env-model")
    assert config.resolve_model("gemini", "FRESH_EYES_GEMINI_MODEL", "default-x") == "env-model"


# --- enabled flag ---------------------------------------------------------

def test_enabled_defaults_true():
    assert config.is_enabled_in_config("mistral") is True


def test_enabled_false():
    _write_config("[reviewers.mistral]\nenabled = false\n")
    assert config.is_enabled_in_config("mistral") is False


# --- permission enforcement ----------------------------------------------

def test_insecure_perms_raises():
    config.set_key("gemini", "secret")
    config.secrets_path().chmod(0o644)
    with pytest.raises(config.ConfigError):
        config.resolve_key("gemini", "GEMINI_API_KEY")


# --- set_key round trip ---------------------------------------------------

def test_set_key_writes_0600():
    path = config.set_key("gemini", "abc")
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600


def test_set_key_preserves_existing():
    config.set_key("gemini", "g-key")
    config.set_key("mistral", "m-key")
    assert config.resolve_key("gemini", "GEMINI_API_KEY") == "g-key"
    assert config.resolve_key("mistral", "MISTRAL_API_KEY") == "m-key"


def test_set_key_repairs_loose_perms():
    path = config.set_key("gemini", "g-key")
    path.chmod(0o644)
    config.set_key("mistral", "m-key")  # should rewrite at 0600
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert config.resolve_key("gemini", "GEMINI_API_KEY") == "g-key"


def test_set_key_escapes_quotes():
    config.set_key("gemini", 'has"quote\\and-backslash')
    assert config.resolve_key("gemini", "GEMINI_API_KEY") == 'has"quote\\and-backslash'

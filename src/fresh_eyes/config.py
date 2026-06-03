"""User-global config and the 0600 secrets file.

Two files under ``$XDG_CONFIG_HOME/fresh-eyes`` (default ``~/.config/fresh-eyes``):

- ``config.toml`` — non-secret per-reviewer overrides (``model``, ``enabled``).
- ``secrets.toml`` — API keys, mode ``0600`` enforced.

Resolution precedence:
- key:   env var  > secrets.toml
- model: ``FRESH_EYES_*_MODEL`` env  > config.toml  > registry default
"""

from __future__ import annotations

import os
import stat
import tomllib
from pathlib import Path


class ConfigError(Exception):
    pass


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "fresh-eyes"


def config_path() -> Path:
    return config_dir() / "config.toml"


def secrets_path() -> Path:
    return config_dir() / "secrets.toml"


def _load_toml(path: Path) -> dict:
    if not path.is_file():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def load_config() -> dict:
    return _load_toml(config_path())


def _load_secrets() -> dict:
    """Read the ``[keys]`` table from secrets.toml. Hard-fails if the file is
    readable by group or other (any of the 0o077 bits set)."""
    path = secrets_path()
    if not path.is_file():
        return {}
    mode = path.stat().st_mode
    if mode & 0o077:
        raise ConfigError(
            f"{path} has insecure permissions {stat.filemode(mode)} "
            f"({oct(mode & 0o777)}); keys must not be group/world-readable. "
            f"Run: chmod 600 {path}"
        )
    data = _load_toml(path)
    keys = data.get("keys", {})
    if not isinstance(keys, dict):
        raise ConfigError(f"{path}: [keys] must be a table of name = \"value\" entries.")
    return keys


def reviewer_config(name: str) -> dict:
    reviewers = load_config().get("reviewers", {})
    cfg = reviewers.get(name, {}) if isinstance(reviewers, dict) else {}
    return cfg if isinstance(cfg, dict) else {}


def is_enabled_in_config(name: str) -> bool:
    return bool(reviewer_config(name).get("enabled", True))


def resolve_key(name: str, env_var: str) -> str | None:
    """Env var wins; otherwise fall back to secrets.toml. None if neither."""
    env_val = os.environ.get(env_var)
    if env_val:
        return env_val
    return _load_secrets().get(name)


def resolve_model(name: str, model_env_var: str, default_model: str) -> str:
    """Env var > config.toml > registry default."""
    env_val = os.environ.get(model_env_var)
    if env_val:
        return env_val
    cfg_val = reviewer_config(name).get("model")
    if cfg_val:
        return str(cfg_val)
    return default_model


def _format_secrets(keys: dict[str, str]) -> str:
    lines = ["[keys]"]
    for name in sorted(keys):
        value = keys[name].replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'{name} = "{value}"')
    return "\n".join(lines) + "\n"


def set_key(name: str, value: str) -> Path:
    """Store an API key in secrets.toml, merging with any existing keys.

    Creates the directory and file with mode 0600 so the key is never
    group/world-readable, even momentarily on creation.
    """
    path = secrets_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    keys: dict[str, str] = {}
    if path.is_file():
        # Read existing keys directly (bypass the perm check so a previously
        # loose file can still be repaired by writing it back at 0600).
        existing = _load_toml(path).get("keys", {})
        if isinstance(existing, dict):
            keys = {k: str(v) for k, v in existing.items()}
    keys[name] = value

    content = _format_secrets(keys)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(content)
    os.chmod(path, 0o600)
    return path

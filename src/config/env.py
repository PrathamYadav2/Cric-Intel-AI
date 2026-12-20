"""Secure environment variable loader reading `.env` without exposing secret values."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from src.config.paths import PROJECT_ROOT


def _read_dotenv(dotenv_path: Path) -> dict[str, str]:
    """Parse simple KEY=VALUE lines from `.env` without mutating process env globally."""
    if not dotenv_path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        clean_key = key.strip()
        clean_val = val.strip().strip('"').strip("'")
        if clean_key:
            values[clean_key] = clean_val
    return values


def get_env_secret(name: str, dotenv_path: Optional[Path] = None) -> Optional[str]:
    """Read secret from environment first, then local `.env`. Returns None when blank/unset."""
    env_val = (os.environ.get(name) or "").strip()
    if env_val:
        return env_val
    path = dotenv_path or (PROJECT_ROOT / ".env")
    dotenv_vals = _read_dotenv(path)
    file_val = (dotenv_vals.get(name) or "").strip()
    return file_val or None


def get_bbs_api_key(dotenv_path: Optional[Path] = None) -> Optional[str]:
    """Return configured `BBS_API_KEY` or None if unconfigured. Never log return value."""
    return get_env_secret("BBS_API_KEY", dotenv_path=dotenv_path)


def has_bbs_api_key(dotenv_path: Optional[Path] = None) -> bool:
    """Return True if a non-empty `BBS_API_KEY` is configured."""
    return get_bbs_api_key(dotenv_path=dotenv_path) is not None

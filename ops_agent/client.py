from __future__ import annotations

from pathlib import Path

import anthropic
from dotenv import dotenv_values

MODEL = "claude-sonnet-5-5"
REPO_ROOT = Path(__file__).resolve().parent.parent


def make_client(env_path: Path | None = None) -> anthropic.Anthropic:
    env_path = Path(env_path) if env_path else REPO_ROOT / ".env"
    key = dotenv_values(env_path).get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError(f"ANTHROPIC_API_KEY not found in {env_path} (shell variables are deliberately ignored)")
    return anthropic.Anthropic(api_key=key)

"""Settings shared by the app and the overlay process."""

from __future__ import annotations

import json
import os
from pathlib import Path


def path() -> Path:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(base) / "Lexicon" / "overlay.json"


def load() -> dict:
    try:
        data = json.loads(path().read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {
        "enabled": data.get("enabled") is not False,
        "excluded": list(data.get("excluded", [])),
    }


def update(**changes) -> dict:
    """Change single keys and keep what the other process wrote."""
    data = {**load(), **changes}
    path().parent.mkdir(parents=True, exist_ok=True)
    path().write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    return data

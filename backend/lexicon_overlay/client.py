"""The overlay uses the running app: same checker, same dictionary."""

from __future__ import annotations

import os

import requests

URL = os.environ.get("LEXICON_OVERLAY_URL", "http://127.0.0.1:18000")


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.environ.get('LEXICON_OVERLAY_TOKEN', '')}"}


def check_text(text: str, language: str = "de-DE") -> list[dict]:
    """The app removes words from the user's dictionary itself."""
    response = requests.post(
        f"{URL}/grammar/check",
        json={"text": text, "language": language, "ignore": []},
        headers=_headers(),
        timeout=40,
    )
    response.raise_for_status()
    return response.json()["matches"]


def add_word(word: str) -> None:
    requests.post(
        f"{URL}/dictionary/add", json={"word": word}, headers=_headers(), timeout=10
    ).raise_for_status()


def app_is_running() -> bool:
    """False too when the app restarted and no longer knows our token."""
    try:
        return requests.get(f"{URL}/overlay", headers=_headers(), timeout=3).ok
    except requests.RequestException:
        return False

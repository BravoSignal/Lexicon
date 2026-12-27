"""Start and stop the Windows overlay as a child process of the app."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from lexicon_overlay import settings

_lock = threading.Lock()
_process: subprocess.Popen | None = None


def supported() -> bool:
    return sys.platform == "win32"


def _command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--overlay"]
    return [sys.executable, "-m", "lexicon_overlay"]


def running() -> bool:
    return _process is not None and _process.poll() is None


def start(token: str) -> None:
    global _process
    with _lock:
        if not supported() or running():
            return
        env = {
            **os.environ,
            "LEXICON_OVERLAY_URL": f"http://127.0.0.1:{os.environ.get('LEXICON_PORT', '8000')}",
            "LEXICON_OVERLAY_TOKEN": token,
        }
        _process = subprocess.Popen(
            _command(),
            cwd=str(Path(__file__).resolve().parent),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


def stop() -> None:
    global _process
    with _lock:
        process, _process = _process, None
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()


def state() -> dict:
    return {
        "supported": supported(),
        "enabled": settings.load()["enabled"],
        "running": running(),
    }


def set_enabled(enabled: bool, token: str) -> dict:
    settings.update(enabled=enabled)
    if enabled:
        start(token)
    else:
        stop()
    return state()


def start_if_enabled(token: str) -> None:
    """A failed overlay must never keep the app from starting."""
    if supported() and settings.load()["enabled"]:
        try:
            start(token)
        except OSError:
            pass

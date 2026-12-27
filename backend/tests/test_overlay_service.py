import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import overlay_service  # noqa: E402
from lexicon_overlay import settings  # noqa: E402


class FakeProcess:
    def __init__(self, command, **options):
        self.command, self.env, self.alive = command, options["env"], True

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.alive = False

    def wait(self, timeout=None):
        return 0


def test_switch_starts_and_stops_one_process(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LEXICON_PORT", "18000")
    monkeypatch.setattr(overlay_service, "supported", lambda: True)
    monkeypatch.setattr(overlay_service.subprocess, "Popen", FakeProcess)

    assert settings.load()["enabled"]
    overlay_service.start_if_enabled("secret")
    process = overlay_service._process
    overlay_service.start("secret")
    assert overlay_service._process is process
    assert process.env["LEXICON_OVERLAY_URL"] == "http://127.0.0.1:18000"

    assert overlay_service.set_enabled(False, "secret")["running"] is False
    assert not process.alive
    overlay_service.start_if_enabled("secret")
    assert overlay_service._process is None


def test_excluded_programs_survive_the_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    settings.update(excluded=["discord.exe"])
    settings.update(enabled=False)
    assert settings.load() == {"enabled": False, "excluded": ["discord.exe"]}

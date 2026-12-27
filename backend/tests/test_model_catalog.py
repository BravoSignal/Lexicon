import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import model_manager  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "models_dir", lambda: str(tmp_path))
    before = set(model_manager.MODELS)
    yield tmp_path
    for key in set(model_manager.MODELS) - before:
        model_manager.MODELS.pop(key)


def test_unpinned_catalog_models_cannot_be_downloaded(store):
    for entry in model_manager.catalog_state()["models"]:
        assert entry["available"] == bool(entry["sha256"])


def test_recommendation_fits_the_graphics_memory():
    entries = [
        {"key": "small", "size_gb": 1.3, "available": True},
        {"key": "mid", "size_gb": 2.8, "available": True},
        {"key": "big", "size_gb": 7.0, "available": True},
        {"key": "unpinned", "size_gb": 5.0, "available": False},
    ]
    assert model_manager.recommend_model_key(entries, 8.0, 16.0) == "mid"
    assert model_manager.recommend_model_key(entries, 0.0, 6.0) == "small"
    assert model_manager.recommend_model_key(entries, 0.0, 2.0) is None


def test_own_file_is_usable_and_never_deleted(store):
    path = store / "mine.gguf"
    path.write_bytes(b"GGUF" + b"0" * 32)
    key = model_manager.add_custom_model(str(path), "Mein Modell")
    assert model_manager.is_model_file_available(key)
    assert model_manager.verify_model_file(model_manager.model_path(key))
    model_manager.delete_model(key)
    assert path.exists()
    assert key not in model_manager.MODELS


def test_other_files_are_refused(store):
    path = store / "notes.gguf"
    path.write_text("hello")
    with pytest.raises(ValueError):
        model_manager.add_custom_model(str(path))

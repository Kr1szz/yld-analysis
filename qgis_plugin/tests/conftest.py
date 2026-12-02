"""Puts the plugin package and the test helpers on sys.path (pytest runs with --import-mode=importlib)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from helpers import make_repo  # noqa: E402


@pytest.fixture
def fake_repo(tmp_path) -> Path:
    return make_repo(tmp_path / "repo")

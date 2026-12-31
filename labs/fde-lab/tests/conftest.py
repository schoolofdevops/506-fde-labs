"""Shared fixtures. Every test works on a throw-away copy of the demo pack, offline."""
import shutil
from pathlib import Path

import pytest

REAL_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """A scratch lab root that holds only the demo pack."""
    shutil.copytree(REAL_ROOT / "packs" / "_demo", tmp_path / "packs" / "_demo")
    monkeypatch.setenv("FDE_LAB_ROOT", str(tmp_path))
    monkeypatch.setenv("FDE_NOW", "2026-01-02T03:04:05Z")
    return tmp_path


@pytest.fixture
def run(lab, capsys):
    """Run `fde <args>` in-process and return (exit code, stdout, stderr)."""
    from fieldkit.cli import main

    def _run(*argv):
        code = main(list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err

    return _run

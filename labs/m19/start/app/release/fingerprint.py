"""The fingerprint of the code that would be released, and the package made from exactly those files.

The fingerprint covers the files under app/ and evals/ (the code, its tests and the labelled cases). It leaves out caches and
app/.env, which holds local settings and is different on every machine. Two copies of the repository that hold the same
files give the same fingerprint, so a reviewer can check a clean checkout against the working copy.
"""
from __future__ import annotations

import hashlib
import tarfile
from dataclasses import dataclass
from pathlib import Path

ROOTS = ("app", "evals")
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP_NAMES = {".env"}
SKIP_SUFFIXES = (".pyc",)


@dataclass(frozen=True)
class Package:
    fingerprint: str
    files: int
    path: Path


def members(lab_dir: Path) -> list[tuple[str, Path]]:
    """(name inside the package, path on disk) for every file the fingerprint covers, in name order."""
    found = []
    for top in ROOTS:
        base = lab_dir / top
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            rel = p.relative_to(lab_dir)
            if p.is_file() and not (SKIP_DIRS & set(rel.parts)) and p.name not in SKIP_NAMES and not p.name.endswith(SKIP_SUFFIXES):
                found.append((rel.as_posix(), p))
    return sorted(found)


def tree_hash(lab_dir: Path) -> str:
    h = hashlib.sha256()
    for name, path in members(lab_dir):
        h.update(f"{name}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode("utf-8"))
    return h.hexdigest()


def package(lab_dir: Path, out_dir: Path) -> Package:
    """Write var/release/app-<first 12 characters of the fingerprint>.tar.gz and say what went in."""
    found = members(lab_dir)
    fp = tree_hash(lab_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"app-{fp[:12]}.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for name, p in found:
            tar.add(p, arcname=name, recursive=False)
    return Package(fp, len(found), path)


def listing(path: Path) -> list[str]:
    with tarfile.open(path, "r:gz") as tar:
        return tar.getnames()

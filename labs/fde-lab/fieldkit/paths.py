"""Where things live. Everything is relative to the lab root, so a test can point at a scratch copy."""
from __future__ import annotations

import os
import re
from pathlib import Path

from .errors import UsageError

_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


def lab_root() -> Path:
    """The `fde-lab/` directory. `FDE_LAB_ROOT` overrides it (tests do)."""
    env = os.environ.get("FDE_LAB_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


def safe_name(value: str, what: str) -> str:
    """Names that become path parts must be plain words. This blocks `../` tricks."""
    if not _NAME.match(value or "") or ".." in value:
        raise UsageError(f"{what} {value!r} is not a plain name (letters, digits, _ . - only)")
    return value


def pack_dir(pack: str) -> Path:
    d = lab_root() / "packs" / safe_name(pack, "pack")
    if not d.is_dir():
        raise UsageError(f"pack {pack!r} not found (looked in {rel(d)})")
    return d


def deliverables_dir(pack: str) -> Path:
    return lab_root() / "deliverables" / safe_name(pack, "pack")


def rel(path: Path) -> str:
    """A path printed relative to the lab root, so output is the same on every machine."""
    try:
        return str(path.resolve().relative_to(lab_root()))
    except ValueError:
        return str(path)


def inside_root(relative: str) -> Path:
    """Resolve a path from a pack file and refuse anything that leaves the lab root."""
    root = lab_root()
    target = (root / relative).resolve()
    if root != target and root not in target.parents:
        raise UsageError(f"path {relative!r} leaves the lab directory")
    return target

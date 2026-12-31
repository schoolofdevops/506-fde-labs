"""What the builder may take from your working folder, and what it never takes. Pure: names and folder listings; no file is ever opened here.

The builder copies four named files from deliverables/purchasing/ and nothing else. A file whose name looks like a secret is refused by name.
"""
from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

# (file under deliverables/purchasing/, name inside the repository, what it is used for, required)
TAKE = (
    ("acceptance-test.md", "evidence/acceptance-test.md", "the decision, the measure and the pass condition", True),
    ("plan-12h.md", "evidence/plan-12h.md", "the plan, the reused component and where reuse stops", True),
    ("profiles/erp.toml", "evidence/erp-profile.toml", "the profile of the third source", True),
    ("interview-log.md", "evidence/interview-log.md", "the questions you asked and the answers", False),
)
SECRET_NAMES = (".env", ".env.*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "credentials*", "*.tfstate", "*.p12")
SAFE_NAMES = (".env.example",)
LOOK_IN = ("", "app", "deliverables/purchasing", "deliverables/purchasing/profiles")   # where a secret usually sits in this working folder


@dataclass(frozen=True)
class Source:
    path: str
    target: str
    use: str
    required: bool
    status: str   # "use" or "not there"


def is_secret_name(path: str) -> bool:
    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    return name not in SAFE_NAMES and any(fnmatch(name, p) for p in SECRET_NAMES)


def plan(root: Path) -> list[Source]:
    base = Path(root) / "deliverables" / "purchasing"
    return [Source(p, t, u, r, "use" if (base / p).is_file() and not is_secret_name(p) else "not there") for p, t, u, r in TAKE]


def missing_required(sources: list[Source]) -> list[Source]:
    return [s for s in sources if s.required and s.status != "use"]


def refused_found(root: Path) -> list[str]:
    """Files in the usual places of the working folder whose names look like a secret. Only names are listed; nothing is opened."""
    root = Path(root)
    found = []
    for place in LOOK_IN:
        folder = root / place if place else root
        if folder.is_dir():
            found += [(Path(place) / f.name).as_posix() for f in sorted(folder.iterdir()) if f.is_file() and is_secret_name(f.name)]
    return found


def secret_names_in(repo: Path) -> list[str]:
    """Files anywhere in a built repository whose names look like a secret (the .git folder is skipped)."""
    repo = Path(repo)
    return sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file() and ".git" not in p.relative_to(repo).parts and is_secret_name(p.name))

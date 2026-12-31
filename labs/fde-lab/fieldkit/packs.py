"""Read-only access to the data under packs/<pack>/. The engine knows formats, never content."""
from __future__ import annotations

import json
from pathlib import Path

from .errors import UsageError
from .paths import pack_dir, rel, safe_name


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UsageError(f"file not found: {rel(path)}")
    except json.JSONDecodeError as e:
        raise UsageError(f"{rel(path)} is not valid JSON: {e}")


def text_file(pack: str, folder: str, name: str, what: str) -> Path:
    path = pack_dir(pack) / folder / f"{safe_name(name, what)}.md"
    if not path.is_file():
        known = sorted(p.stem for p in (pack_dir(pack) / folder).glob("*.md")) if (pack_dir(pack) / folder).is_dir() else []
        hint = f" (known: {', '.join(known)})" if known else ""
        raise UsageError(f"{what} {name!r} not found in pack {pack!r}{hint}")
    return path


def list_ids(pack: str, folder: str) -> list[str]:
    d = pack_dir(pack) / folder
    return sorted(p.stem for p in d.glob("*.md")) if d.is_dir() else []


def load_person(pack: str, person: str) -> dict:
    path = pack_dir(pack) / "people" / f"{safe_name(person, 'person')}.json"
    if not path.is_file():
        known = sorted(p.stem for p in (pack_dir(pack) / "people").glob("*.json")) if (pack_dir(pack) / "people").is_dir() else []
        hint = f" (known: {', '.join(known)})" if known else ""
        raise UsageError(f"person {person!r} not found in pack {pack!r}{hint}")
    return read_json(path)

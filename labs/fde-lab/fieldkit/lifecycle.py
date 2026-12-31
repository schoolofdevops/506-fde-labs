"""`fde reset` and `fde unlock`."""
from __future__ import annotations

import shutil

from .docs import check_document, doc_path
from .errors import UsageError
from .packs import read_json, text_file
from .paths import inside_root, pack_dir, rel, safe_name
from .services import port_of, reachable


def reset(pack: str) -> tuple[int, str]:
    """packs/<pack>/reset.json:
    {"fixtures": [{"from": "fixtures/seed.csv", "to": "var/<pack>/seed.csv"}], "services": ["postgres"]}
    `from` is inside the pack, `to` is inside the lab. Services listed must be reachable first; if one is
    not, nothing is changed and the exit code is 2. Deliverables are the learner's work and are never touched.
    """
    base = pack_dir(pack)
    cfg_path = base / "reset.json"
    if not cfg_path.is_file():
        raise UsageError(f"pack {pack!r} has no reset.json")
    cfg = read_json(cfg_path)
    plan = []
    for item in cfg.get("fixtures", []):
        src = (base / item["from"]).resolve()
        if base.resolve() not in src.parents:
            raise UsageError(f"fixture source {item['from']!r} leaves the pack")
        if not src.is_file():
            raise UsageError(f"fixture source {item['from']!r} not found in pack {pack!r}")
        plan.append((src, inside_root(item["to"])))
    missing = [s for s in cfg.get("services", []) if not reachable(s)]
    if missing:
        detail = ", ".join(f"{s} (127.0.0.1:{port_of(s)})" for s in missing)
        return 2, f"SKIP reset-{pack}: service not running: {detail}; nothing was changed. Start it first (it arrives with the module that needs it)."
    for src, dst in plan:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    names = ", ".join(rel(d) for _, d in plan) or "nothing to copy"
    return 0, f"restored: {names}\nPASS reset-{pack}"


def unlock(pack: str, uid: str) -> tuple[int, str]:
    """packs/<pack>/unlocks.json: {"<id>": {"requires": {"kind": "<doc kind>"}, "reveal": "solutions/<file>.md"}}"""
    cfg = read_json(pack_dir(pack) / "unlocks.json")
    entry = cfg.get(safe_name(uid, "unlock id"))
    if not entry:
        raise UsageError(f"nothing to unlock called {uid!r} in pack {pack!r} (known: {', '.join(cfg) or 'none'})")
    kind = entry["requires"]["kind"]
    try:
        res = check_document(pack, kind)
        why = "; ".join(res.problems)
        ok = res.ok
    except FileNotFoundError:
        ok, why = False, f"{rel(doc_path(pack, kind))} does not exist yet"
    if not ok:
        return 1, f"FAIL unlock-{uid}: commit your {kind} first: {why}"
    reveal = (pack_dir(pack) / entry["reveal"]).resolve()
    if pack_dir(pack).resolve() not in reveal.parents or not reveal.is_file():
        raise UsageError(f"unlock {uid!r} points at a missing file {entry['reveal']!r}")
    return 0, reveal.read_text(encoding="utf-8").rstrip() + f"\n\nPASS unlock-{uid}"

"""`fde doc new` and `fde doc check`: a required-fields check driven by a per-kind spec file.

packs/<pack>/docs/<kind>.spec.json     what must be filled in (never how well)
packs/<pack>/docs/<kind>.template.md   optional; the text `doc new` copies. Built from the spec if absent.

Spec format:
{
  "kind": "note", "title": "Engineering note",
  "fields": [
    {"label": "Request"},                                           a heading with text under it
    {"label": "Commitment type", "choices": ["pilot", "production"]},  the text must be one of these
    {"label": "Code", "style": "line", "section": "Posting A"}        a `Code: value` line inside a section
  ],
  "forbid": [{"pattern": "regex", "reason": "contains a calendar date"}]
}
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import UsageError
from .packs import read_json
from .paths import deliverables_dir, pack_dir, rel, safe_name

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_PLACEHOLDER = re.compile(r"^(todo|tbd|\.\.\.|…|-|\*|>|_+|<[^>]*>)$", re.I)


@dataclass
class Result:
    ok: bool
    problems: list[str]


def spec_path(pack: str, kind: str):
    return pack_dir(pack) / "docs" / f"{safe_name(kind, 'document kind')}.spec.json"


def load_spec(pack: str, kind: str) -> dict:
    p = spec_path(pack, kind)
    if not p.is_file():
        d = pack_dir(pack) / "docs"
        known = sorted(x.name.removesuffix(".spec.json") for x in d.glob("*.spec.json")) if d.is_dir() else []
        hint = f" (known: {', '.join(known)})" if known else ""
        raise UsageError(f"no document kind {kind!r} in pack {pack!r}{hint}")
    return read_json(p)


def doc_path(pack: str, kind: str):
    return deliverables_dir(pack) / f"{safe_name(kind, 'document kind')}.md"


def build_template(spec: dict) -> str:
    out = [f"# {spec.get('title', spec.get('kind', 'Document'))}", ""]
    last_section = None
    for f in spec.get("fields", []):
        hint = f"<!-- {f['hint']} -->" if f.get("hint") else "<!-- write here -->"
        if f.get("style") == "line":
            if f.get("section") != last_section:
                out += [f"## {f['section']}"] if f.get("section") else []
                last_section = f.get("section")
            out.append(f"{f['label']}: ")
        else:
            if f.get("choices"):
                hint = f"<!-- one of: {', '.join(f['choices'])} -->"
            out += [f"## {f['label']}", hint, ""]
    return "\n".join(out).rstrip() + "\n"


def new_document(pack: str, kind: str) -> str:
    spec = load_spec(pack, kind)
    target = doc_path(pack, kind)
    if target.exists():
        raise FileExistsError(f"{rel(target)} already exists; open it in your editor (it was not changed)")
    tpl = pack_dir(pack) / "docs" / f"{kind}.template.md"
    text = tpl.read_text(encoding="utf-8") if tpl.is_file() else build_template(spec)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return rel(target)


def _sections(text: str):
    """[(level, title, [body lines])] for every heading."""
    secs: list[tuple[int, str, list[str]]] = []
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            secs.append((len(m.group(1)), m.group(2), []))
        elif secs:
            secs[-1][2].append(line)
    return secs


def _body(secs, idx: int) -> list[str]:
    """A section's own lines plus nested sub-sections, up to the next heading of the same or higher level."""
    level, _, body = secs[idx]
    lines = list(body)
    for lv, title, b in secs[idx + 1:]:
        if lv <= level:
            break
        lines += [f"{'#' * lv} {title}"] + b
    return lines


def _content(lines: list[str]) -> list[str]:
    return [l.strip() for l in lines if l.strip() and not _PLACEHOLDER.match(l.strip())]


def _find(secs, title_part: str):
    want = title_part.lower()
    for i, (_, title, _) in enumerate(secs):  # an exact title first: "Release recommendation" must not answer for "Recommendation"
        if want == title.strip().lower():
            return i
    for i, (_, title, _) in enumerate(secs):
        if want in title.lower():
            return i
    return None


def _choice_ok(value: str, choices: list[str]) -> bool:
    return value.strip().strip("`*_ ").lower() in {c.lower() for c in choices}


def check_text(spec: dict, text: str) -> Result:
    text = _COMMENT.sub("", text)
    secs = _sections(text)
    problems: list[str] = []
    for f in spec.get("fields", []):
        label = f["label"]
        choices = f.get("choices")
        if f.get("style") == "line":
            if f.get("section"):
                i = _find(secs, f["section"])
                lines = _body(secs, i) if i is not None else []
            else:
                lines = text.splitlines()
            pat = re.compile(rf"^\s*(?:[-*]\s*)?(?:\*\*)?{re.escape(label)}(?:\*\*)?\s*:\s*(.*)$", re.I)
            value = next((m.group(1).strip() for l in lines if (m := pat.match(l))), "")
            shown = f"{f['section']} / {label}" if f.get("section") else label
            if not _content([value]):
                problems.append(shown)
            elif choices and not _choice_ok(value, choices):
                problems.append(f"{shown} (must be one of: {', '.join(choices)})")
        else:
            i = _find(secs, label)
            body = _content(_body(secs, i)) if i is not None else []
            if not body:
                problems.append(label)
            elif choices and not _choice_ok(body[0], choices):
                problems.append(f"{label} (must be one of: {', '.join(choices)})")
    out = [f"missing or empty: {', '.join(problems)}"] if problems else []
    for rule in spec.get("forbid", []):
        if re.search(rule["pattern"], text, re.I | re.M):
            out.append(f"{rule.get('reason', 'contains forbidden text')} (not allowed here)")
    return Result(ok=not out, problems=out)


def check_document(pack: str, kind: str) -> Result:
    spec = load_spec(pack, kind)
    path = doc_path(pack, kind)
    if not path.is_file():
        raise FileNotFoundError(f"{rel(path)} not found; create it with: uv run fde doc new {kind} {pack}")
    return check_text(spec, path.read_text(encoding="utf-8"))

"""Command line for the public case study. Run from labs/fde-lab/:  uv run python -m app.casestudy <command>

  sources              which files of your working folder the builder may take, and the names it never takes
  build                assemble the case study repository (case-study/) from your engagement files and the seeded data
  check                the eight rules: is the repository ready to be public?
  demo [--init]        (optional) the three-minute demo script: write the template, or check your script
  stories [--init]     (optional) the three stories: write the template, or check your stories

Nothing here starts a service, reaches the network or copies a secret. Exit 0 done, 1 not as required, 2 cannot tell (a file is missing, bad arguments).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..metrics.report import table
from . import build, rules, sources, story

START_HINT = "Build it first: uv run python -m app.casestudy build"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"SKIP casestudy: {message}. See: uv run python -m app.casestudy --help", file=sys.stderr)
        raise SystemExit(2)


def build_parser() -> Parser:
    p = Parser(prog="python -m app.casestudy")
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("sources")
    sub.add_parser("build").add_argument("--into", default="case-study")
    for name in ("check", "demo", "stories"):
        s = sub.add_parser(name)
        s.add_argument("--repo", default="case-study")
        if name != "check":
            s.add_argument("--init", action="store_true")
    return p


def skip(message: str) -> int:
    print(f"SKIP casestudy: {message}", file=sys.stderr)
    return 2


def cmd_sources(a) -> int:
    plan = sources.plan(Path("."))
    missing = sources.missing_required(plan)
    if missing:
        return skip("not in deliverables/purchasing/: " + ", ".join(s.path for s in missing)
                    + ". Run make restore-m24 to fill them from the module 23 reference, or finish module 23 first.")
    print("Files the builder may take from your working folder (deliverables/purchasing/):")
    print(table(["file", "goes to", "what it is for", "status"], [[s.path, s.target, s.use, s.status if s.status == "use" else "not there (optional)"] for s in plan]))
    print("The figures are counted from the seed of the practice ERP (mocks/erp/seed.py), not from a service.")
    print("Never taken, by name: " + ", ".join(sources.SECRET_NAMES))
    refused = sources.refused_found(Path("."))
    for name in refused:
        print(f"refused  {name}  (a secret-looking name: listed, never opened)")
    absent = sum(1 for s in plan if s.status != "use")
    print(f"PASS casestudy-sources: {len(plan) - absent} files to take, {absent} optional not there, {len(refused)} refused")
    return 0


def cmd_build(a) -> int:
    into = Path(a.into)
    try:
        written = build.build(Path("."), into)
    except build.BuildError as e:
        return skip(str(e))
    print(f"Built {into.as_posix()}/ from your engagement files and the seeded data (no service was used)")
    print(table(["file", "what it is"], [[n, w] for n, w in written]))
    print(f"The simulated figures rest on one assumption: {rules.figures.KEY} = {rules.load()['assumption_percent']} (assumptions.json).")
    print("Next: uv run python -m app.casestudy check")
    print(f"PASS casestudy-build: {len(written)} files written to {into.as_posix()}/")
    return 0


def report(label: str, results) -> int:
    print(table(["rule", "result", "why"], [[r.id, "ok" if r.ok else "not met", r.why] for r in results]))
    failed = [r for r in results if not r.ok]
    if failed:
        print(f"FAIL {label}: {len(failed)} of {len(results)} rules not met")
        return 1
    print(f"PASS {label}: {len(results)} of {len(results)} rules met")
    return 0


def need_repo(a):
    repo = Path(a.repo)
    return repo if repo.is_dir() else None


def cmd_check(a) -> int:
    repo = need_repo(a)
    if repo is None:
        return skip(f"{a.repo}/ is not there. {START_HINT}")
    return report("casestudy-check", rules.check(rules.read_repo(repo), rules.load()))


def cmd_file(a, name: str, template: str, made: str, label: str, make):
    repo = need_repo(a)
    if repo is None:
        return skip(f"{a.repo}/ is not there. {START_HINT}")
    f = repo / name
    if a.init:
        if f.exists():
            print(f"kept {f.as_posix()} (it already exists)")
        else:
            f.write_text(template, encoding="utf-8")
            print(f"created {f.as_posix()} ({made})")
        return 0
    if not f.is_file():
        return skip(f"{f.as_posix()} is not there. Create it: uv run python -m app.casestudy {name.split('.')[0]} --init")
    return report(label, make(f.read_text(encoding="utf-8"), repo))


def cmd_demo(a) -> int:
    return cmd_file(a, "demo.md", story.DEMO_TEMPLATE, "five parts to fill in, three minutes at most", "casestudy-demo",
                    lambda text, repo: story.check_demo(text, rules.load()))


def cmd_stories(a) -> int:
    def make(text, repo):
        log = repo / "decisions.md"
        ids = [key for key, _ in rules.entries(log.read_text(encoding="utf-8"))] if log.is_file() else []
        return story.check_stories(text, ids, rules.load())
    return cmd_file(a, "stories.md", story.STORIES_TEMPLATE, "three stories to write, each naming a decision of decisions.md", "casestudy-stories", make)


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return {"sources": cmd_sources, "build": cmd_build, "check": cmd_check, "demo": cmd_demo, "stories": cmd_stories}[a.command](a)


if __name__ == "__main__":
    sys.exit(main())

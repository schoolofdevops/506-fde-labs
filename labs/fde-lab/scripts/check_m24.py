"""Check the module 24 work.

Usage: uv run python scripts/check_m24.py [core|optional|refusals] [--root DIR]   (default: core)

core      tests    the tests of the case study builder pass (sources, figures, rules, build, story, command line)
          sources  a scratch working folder with a .env, an app/.env and a credentials file: all three are listed as refused, none reaches a built
                   repository, and the text inside them appears nowhere in it
          rules    case-study/ passes `casestudy check` (8 of 8); a copy with the first draft of the story is refused with exactly labelled, names and
                   story; a copy with an email address on a real-looking domain is refused by names
          figures  the figures of outcomes.csv equal an independent count from the seed and the assumption of assumptions.json
          repo     case-study/ is a git repository with a commit, nothing waits to be committed, and the data files are tracked
          clone    a fresh clone of case-study/ in a scratch folder passes reproduce.py with a scrubbed environment and prints no path of yours
          trap     a repository built with the starter .gitignore and committed fails its clean clone for the documented reason, naming
                   data/warehouse_counts.csv and `git check-ignore`
optional  demo     case-study/demo.md passes `casestudy demo` (time at 160 words a minute, five parts, the clone, the word simulated)
          stories  case-study/stories.md passes `casestudy stories`
refusals  (optional) needs your reference files only: a script of 700 words, a script that never says simulated, a story with no cause for the failure,
                   a customer-facing story with a tool word, a README with a path of someone's machine and an outcomes file with a wrong figure are each
                   refused with the command's own message; only a temp folder is written

No service is needed and nothing is started. Your own files under case-study/ are read, never changed. Exit 0 pass, 1 fail, 2 cannot tell. The last line
is PASS m24-..., FAIL m24-...: ... or SKIP m24-...: ...
--root DIR checks the app in DIR/app (and the files in DIR/case-study, DIR/deliverables and DIR/packs) instead of this folder.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FINAL = {"core": "m24-casestudy", "optional": "m24-optional", "refusals": "m24-refusals"}
TESTS = ("app/tests/test_casestudy_sources.py", "app/tests/test_casestudy_figures.py", "app/tests/test_casestudy_rules.py", "app/tests/test_casestudy_build.py",
         "app/tests/test_casestudy_story.py", "app/tests/test_casestudy_cli.py")
SECRET = "SECRET-TOKEN-FOR-THE-CHECK-0123456789"
DRAFT = {"Background": "I reused the reader of the Corvane connector, and a similar request I handled for Northfield Foods Ltd last year.",
         "Outcomes": "Stockouts fell by 53% and rush orders by half.", "Limits": "None."}
GIT_ID = ("-c", "user.name=Check Author", "-c", "user.email=author@example.test")


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m24check-"))
        (self.tmp / "home").mkdir()
        base = {k: os.environ[k] for k in ("PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "HOME": str(self.tmp / "home"), "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1",
                    "FDE_LAB_ROOT": str(root), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def run(self, *args: str, cwd: Path | None = None, timeout: int = 300, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=cwd or self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def casestudy(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return self.run("-m", "app.casestudy", *args, cwd=cwd)

    def git(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *GIT_ID, *args], cwd=cwd, env=self.env, capture_output=True, text=True, timeout=120)

    def folder(self, name: str) -> Path:
        d = self.tmp / name
        d.mkdir(parents=True)
        return d

    def copy_repo(self, name: str) -> Path:
        d = self.folder(name)
        shutil.copytree(self.root / "case-study", d / "case-study", ignore=shutil.ignore_patterns(".git"))
        return d

    def engagement(self, name: str) -> Path:
        """A scratch working folder holding the learner's three module 23 files (and the interview log when there is one)."""
        d = self.folder(name)
        src = self.root / "deliverables" / "purchasing"
        for f in ("acceptance-test.md", "plan-12h.md", "profiles/erp.toml", "interview-log.md"):
            if (src / f).is_file():
                (d / "deliverables" / "purchasing" / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src / f, d / "deliverables" / "purchasing" / f)
        return d


def last(p: subprocess.CompletedProcess) -> str:
    lines = (p.stdout.strip() or p.stderr.strip()).splitlines()
    return lines[-1] if lines else f"exit {p.returncode} with no output"


def need_repo(e: Env) -> str | None:
    return None if (e.root / "case-study" / "README.md").is_file() else "case-study/ is not there (uv run python -m app.casestudy build)"


def with_draft(readme: str) -> str:
    for heading, text in DRAFT.items():
        readme = re.sub(rf"(^## {re.escape(heading)}\n)(.*?)(?=^## |\Z)", lambda m: m.group(1) + text + "\n\n", readme, flags=re.M | re.S)
    return readme


# --- core ---------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=900)
    return None if p.returncode == 0 else f"the tests fail ({last(p)})"


def part_sources(e: Env) -> str | None:
    d = e.engagement("sources")
    if not (d / "deliverables" / "purchasing" / "profiles" / "erp.toml").is_file():
        return "deliverables/purchasing/profiles/erp.toml (and the two other files of module 23) are not there: make restore-m24 fills them from the reference"
    for name in (".env", "app/.env", "deliverables/purchasing/credentials.json"):
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(SECRET + "\n", encoding="utf-8")
    p = e.casestudy("sources", cwd=d)
    if p.returncode != 0 or not last(p).endswith("3 refused") or SECRET in p.stdout + p.stderr:
        return f"`casestudy sources` should list the three secret files as refused and never print them: {last(p)}"
    for name in (".env", "app/.env", "deliverables/purchasing/credentials.json"):
        if f"refused  {name}" not in p.stdout:
            return f"{name} should be listed as refused"
    p = e.casestudy("build", cwd=d)
    if p.returncode != 0:
        return f"`casestudy build` fails: {last(p)}"
    for f in (d / "case-study").rglob("*"):
        if f.is_file() and (f.name.startswith(".env") and f.name != ".env.example" or f.suffix in (".pem", ".key") or f.name.startswith("credentials")
                            or SECRET in f.read_text(encoding="utf-8", errors="replace")):
            return f"{f.relative_to(d / 'case-study').as_posix()} should not be in a built repository"
    return None


def part_rules(e: Env) -> str | None:
    if (why := need_repo(e)):
        return why
    p = e.casestudy("check", cwd=e.root)
    if p.returncode != 0 or not last(p).startswith("PASS casestudy-check: 8 of 8 rules met"):
        return f"case-study/ does not pass `casestudy check`: {last(p)}"
    d = e.copy_repo("draft")
    f = d / "case-study" / "README.md"
    f.write_text(with_draft(f.read_text(encoding="utf-8")), encoding="utf-8")
    p = e.casestudy("check", cwd=d)
    failed = sorted(re.findall(r"^(\w+)\s+not met", p.stdout, re.M))
    if p.returncode != 1 or failed != ["labelled", "names", "story"] or "FAIL casestudy-check: 3 of 8 rules not met" not in p.stdout:
        return f"the first draft of the story should be refused with labelled, names and story and nothing else: {last(p)}"
    d = e.copy_repo("email")
    f = d / "case-study" / "README.md"
    f.write_text(f.read_text(encoding="utf-8").rstrip() + "\n\nWrite to imran@marlow-pumps.com for details.\n", encoding="utf-8")
    p = e.casestudy("check", cwd=d)
    if p.returncode != 1 or not re.search(r"^names\s+not met.*imran@marlow-pumps\.com", p.stdout, re.M):
        return f"an email address on a real-looking domain should be refused by the names rule: {last(p)}"
    return None


def part_figures(e: Env) -> str | None:
    if (why := need_repo(e)):
        return why
    p = e.run("-c", "import json\nfrom mocks.erp import seed\nprint(json.dumps([sum(1 for r in seed.snapshots() if r['on_hand'] == 0),"
                    " len({o['po_id'] for o in seed.purchase_orders() if o['expedited']})]))")
    if p.returncode != 0:
        return "the seed of the practice ERP could not be read"
    counted = dict(zip(("stockout item-days", "expedited purchase orders"), json.loads(p.stdout)))
    try:
        percent = json.loads((e.root / "case-study" / "assumptions.json").read_text(encoding="utf-8"))["earlier_flag_share_percent"]
        with (e.root / "case-study" / "outcomes.csv").open(encoding="utf-8", newline="") as f:
            rows = {r["measure"]: r for r in csv.DictReader(f)}
    except (OSError, ValueError, KeyError) as ex:
        return f"outcomes.csv and assumptions.json cannot be read ({ex})"
    for name, before in counted.items():
        after = before - (before * percent + 50) // 100
        row = rows.get(name)
        if row is None or (row["before"], row["after"]) != (str(before), str(after)) or row["basis"] != "simulated":
            return f"{name} should be counted {before}, simulated {after} and marked simulated: {dict(row) if row else 'no row'}"
    return None


def part_repo(e: Env) -> str | None:
    if (why := need_repo(e)):
        return why
    repo = e.root / "case-study"
    if not (repo / ".git").exists():
        return "case-study/ is not a git repository yet (git -C case-study init)"
    if e.git("rev-parse", "--verify", "HEAD", cwd=repo).returncode != 0:
        return "case-study/ has no commit yet (name the files with git -C case-study add, then git -C case-study commit)"
    status = e.git("status", "--porcelain", cwd=repo).stdout.strip().splitlines()
    if status:
        return f"{len(status)} file(s) in case-study/ are not committed, such as {status[0][3:]}: name it with git -C case-study add, then commit"
    tracked = set(e.git("ls-files", cwd=repo).stdout.splitlines())
    missing = [f for f in ("README.md", "decisions.md", "outcomes.csv", "reproduce.py", "data/warehouse_counts.csv", "data/purchase_orders.csv") if f not in tracked]
    if missing:
        return "git does not track: " + ", ".join(missing) + ". A clone would not have them"
    return None


def clone_and_reproduce(e: Env, source: Path, name: str):
    where = e.folder(name)
    p = e.git("clone", "-q", str(source), str(where / "clone"), cwd=where)
    if p.returncode != 0:
        return None, f"git clone fails: {last(p)}"
    env = {k: e.env[k] for k in ("PATH", "HOME", "LANG") if k in e.env}
    q = subprocess.run([sys.executable, "-B", str(where / "clone" / "reproduce.py")], cwd=where, env=env, capture_output=True, text=True, timeout=120)
    return q, ""


def part_clone(e: Env) -> str | None:
    if (why := need_repo(e)):
        return why
    q, why = clone_and_reproduce(e, e.root / "case-study", "cleanclone")
    if q is None:
        return why
    if q.returncode != 0 or "PASS reproduce: 2 of 2 outcomes match the data" not in q.stdout:
        return f"a fresh clone does not reproduce: {last(q)}"
    if str(e.root) in q.stdout + q.stderr or str(e.tmp) in q.stdout + q.stderr:
        return "reproduce.py printed a path of a folder on this machine"
    return None


def part_trap(e: Env) -> str | None:
    d = e.engagement("trap")
    if not (d / "deliverables" / "purchasing" / "profiles" / "erp.toml").is_file():
        return "the three files of module 23 are not there: make restore-m24"
    p = e.casestudy("build", cwd=d)
    if p.returncode != 0:
        return f"`casestudy build` fails: {last(p)}"
    repo = d / "case-study"
    for args in (("init", "-q", "-b", "main"), ("add", "README.md", "decisions.md", "outcomes.csv", "assumptions.json", "reproduce.py", ".gitignore", "evidence"), ("commit", "-q", "-m", "first")):
        if e.git(*args, cwd=repo).returncode != 0:
            return f"git {args[0]} fails in a scratch repository"
    q, why = clone_and_reproduce(e, repo, "trapclone")
    if q is None:
        return why
    if q.returncode != 1 or "FAIL reproduce: data/warehouse_counts.csv is not in this clone." not in q.stdout or "git check-ignore -v data/warehouse_counts.csv" not in q.stdout:
        return f"a clone made with the starter .gitignore should fail for the documented reason: {last(q)}"
    c = e.git("check-ignore", "-v", "data/warehouse_counts.csv", cwd=repo)
    if c.returncode != 0 or not c.stdout.startswith(".gitignore:") or "data/" not in c.stdout:
        return f"git check-ignore should name the rule in .gitignore: {c.stdout.strip() or c.stderr.strip()}"
    return None


CORE = (("tests", part_tests), ("sources", part_sources), ("rules", part_rules), ("figures", part_figures), ("repo", part_repo), ("clone", part_clone),
        ("trap", part_trap))


# --- optional -----------------------------------------------------------------------------------------------

def part_demo(e: Env) -> str | None:
    if not (e.root / "case-study" / "demo.md").is_file():
        return "case-study/demo.md is not there (uv run python -m app.casestudy demo --init)"
    p = e.casestudy("demo", cwd=e.root)
    return None if p.returncode == 0 and last(p).startswith("PASS casestudy-demo: 5 of 5") else f"the demo script does not pass: {last(p)}"


def part_stories(e: Env) -> str | None:
    if not (e.root / "case-study" / "stories.md").is_file():
        return "case-study/stories.md is not there (uv run python -m app.casestudy stories --init)"
    p = e.casestudy("stories", cwd=e.root)
    return None if p.returncode == 0 and last(p).startswith("PASS casestudy-stories: 8 of 8") else f"the stories do not pass: {last(p)}"


OPTIONAL = (("demo", part_demo), ("stories", part_stories))


# --- refusals -----------------------------------------------------------------------------------------------

def part_refusals(e: Env) -> str | None:
    ref = e.root / "case-study"
    for name in ("README.md", "outcomes.csv", "demo.md", "stories.md", "decisions.md"):
        if not (ref / name).is_file():
            return f"case-study/{name} is not there"
    demo, stories, readme = [(ref / n).read_text(encoding="utf-8") for n in ("demo.md", "stories.md", "README.md")]
    cases = (
        ("demo", "demo.md", demo.replace("## What next", "## What next\n" + " ".join(["word"] * 600)), "the limit is 3:00"),
        ("demo", "demo.md", demo.replace("simulated", "estimated"), "the outcome part must say which figures are simulated"),
        ("stories", "stories.md", stories.replace("because the data folder was missing. Git had been told to ignore it by a line in the ignore file I had started from.",
                                                   "and I never learned why."), "Debugging: say what actually caused the failure"),
        ("stories", "stories.md", stories.replace("a part was missing", "a part was missing in the csv file"), "tool words in the customer-facing story: csv"),
        ("check", "README.md", readme.replace("## Limits", "Run it from /Users/ada/work/case-study.\n\n## Limits"), "a path that exists on one machine only"),
    )
    for i, (command, name, text, message) in enumerate(cases):
        d = e.copy_repo(f"refusal{i}")
        (d / "case-study" / name).write_text(text, encoding="utf-8")
        p = e.casestudy(command, cwd=d)
        if p.returncode != 1 or message not in p.stdout:
            return f"a copy of {name} should be refused by `{command}` with `{message}`: {last(p)}"
    d = e.copy_repo("wrongfigure")
    f = d / "case-study" / "outcomes.csv"
    f.write_text(re.sub(r"^(stockout item-days),(\d+),", r"\1,99,", f.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
    p = e.casestudy("check", cwd=d)
    if p.returncode != 1 or "outcomes.csv says before 99" not in p.stdout:
        return f"a wrong figure in outcomes.csv should be refused with both numbers: {last(p)}"
    return None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a, _ = ap.parse_known_args(argv)
    except SystemExit:
        print("SKIP m24-casestudy: usage: check_m24.py [core|optional|refusals] [--root DIR]")
        return 2
    if a.which not in FINAL:
        print("SKIP m24-casestudy: use core, optional or refusals")
        return 2
    final, root = FINAL[a.which], Path(a.root).resolve()
    if not (root / "app" / "casestudy").is_dir():
        print(f"SKIP {final}: there is no app/casestudy in {root}")
        return 2
    e = Env(root)
    failed: list[str] = []
    try:
        parts = {"core": CORE, "optional": OPTIONAL, "refusals": (("refusals", part_refusals),)}[a.which]
        for name, fn in parts:
            why = fn(e)
            if why is None:
                print(f"PASS m24-{name}")
            else:
                print(f"FAIL m24-{name}: {why}")
                failed.append(name)
    finally:
        shutil.rmtree(e.tmp, ignore_errors=True)
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""The release gate: the checks a release must pass, run as one command, for exactly the code that would be released.

    package      the files are bundled, with the fingerprint of what went in
    tests        every test of the application passes
    evaluation   the regression set passes and the new version gets no labelled dev case wrong (module 12)
    controls     the ten requests and the six injection cases of module 14 are handled as required (the page must be running)

Every check runs, whatever the one before it said, so one run shows everything that is wrong. The result is recorded with the
fingerprint, and the stage switch moves forward only for a fingerprint that passed.
"""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import fingerprint

NAMES = ("package", "tests", "evaluation", "controls")


@dataclass(frozen=True)
class Result:
    name: str
    status: str   # pass, fail or skip
    detail: str


def line(r: Result) -> str:
    return f"{r.status.upper()} {r.name}: {r.detail}"


def verdict(results: list[Result]) -> int:
    """0 every check passed, 1 a check failed, 2 none failed but one could not run."""
    if any(r.status == "fail" for r in results):
        return 1
    return 2 if any(r.status == "skip" for r in results) else 0


def last_line(text: str) -> str:
    lines = [l for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else "no output"


def evaluation_problem(regression: list[str], dev_candidate: list[str]) -> str | None:
    """None when the evaluation passes. Both arguments are lists of verdict words (pass, fail, abstain).

    Every regression case must pass. The new version must get no labelled dev case wrong. An abstain (a ticket sent to a
    person where a draft was possible, or no answer) costs a person's time and is reported, but it is not a wrong answer.
    """
    bad = sum(1 for v in regression if v != "pass")
    if bad:
        return f"{bad} of {len(regression)} regression cases do not pass"
    wrong = sum(1 for v in dev_candidate if v == "fail")
    if wrong:
        return f"{wrong} dev case{'s' if wrong != 1 else ''} fail under the new version"
    return None


def check_package(lab_dir: Path) -> Result:
    pkg = fingerprint.package(lab_dir, lab_dir / "var" / "release")
    listed = fingerprint.listing(pkg.path)
    if len(listed) != pkg.files or not pkg.files:
        return Result("package", "fail", f"the package lists {len(listed)} files, the fingerprint covers {pkg.files}")
    return Result("package", "pass", f"{pkg.files} files, fingerprint {pkg.fingerprint[:12]}, var/release/{pkg.path.name}")


def check_tests(lab_dir: Path) -> Result:
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "app/tests", "--tb=no", "-p", "no:cacheprovider", "-o", "addopts=-q"], cwd=lab_dir,
                           capture_output=True, text=True, timeout=900, env=_env())
    except subprocess.TimeoutExpired:
        return Result("tests", "fail", "the tests did not finish in 15 minutes")
    summary = last_line(p.stdout).strip("= ")
    if p.returncode in (0, 1):
        return Result("tests", "pass" if p.returncode == 0 else "fail", summary)
    return Result("tests", "skip", f"pytest could not run ({summary})")


def check_evaluation(conn, model) -> Result:
    """The module 12 evaluation, run again here: the regression set, and the dev set under both systems."""
    from ..evals import cases as cs
    from ..evals import runner
    try:
        regression = runner.load_if_there(runner.regression_path(cs.EVALS_DIR))
        dev = cs.load(cs.newest("dev"))
        if not regression:
            return Result("evaluation", "skip", "there are no regression cases (evals/regression/v1/cases.jsonl)")
        reg_rows = runner.evaluate(conn, model, regression, "candidate")
        new_rows = runner.evaluate(conn, model, dev, "candidate")
        old_rows = runner.evaluate(conn, model, dev, "baseline")
    except cs.CaseError as e:
        return Result("evaluation", "skip", str(e))
    tally = lambda rows: ", ".join(f"{sum(1 for r in rows if r.verdict.result == k)} {k}" for k in ("pass", "fail", "abstain"))  # noqa: E731
    problem = evaluation_problem([r.verdict.result for r in reg_rows], [r.verdict.result for r in new_rows])
    facts = f"regression set {len(reg_rows)} cases; dev set {len(new_rows)} cases, new version {tally(new_rows)}, baseline {tally(old_rows)}"
    return Result("evaluation", "fail" if problem else "pass", f"{problem} ({facts})" if problem else facts)


def check_controls(lab_dir: Path) -> Result:
    outcomes = []
    for command in ("probe", "injection"):
        p = subprocess.run([sys.executable, "-m", "app.authz", command], cwd=lab_dir, capture_output=True, text=True, timeout=300, env=_env())
        outcomes.append((command, p.returncode, last_line(p.stdout + p.stderr)))
    if any(code == 2 for _, code, _ in outcomes):
        return Result("controls", "skip", "; ".join(f"{c}: {t}" for c, code, t in outcomes if code == 2))
    bad = [f"{c}: {t}" for c, code, t in outcomes if code != 0]
    if bad:
        return Result("controls", "fail", "; ".join(bad))
    return Result("controls", "pass", "; ".join(f"{c}: {t}" for c, _, t in outcomes))


def _env() -> dict:
    import os
    return {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

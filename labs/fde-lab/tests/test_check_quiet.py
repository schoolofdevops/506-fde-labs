"""A check that reads a pytest summary line must not add -q: the project already sets it (pyproject addopts), and a second -q drops the summary line.

Module 23's contract part greps `6 passed` from the output of the six contract tests. Run from the lab folder (where pyproject.toml is), `-q` twice
prints dots and no summary, so the part reported the contract as failing while all six tests passed. Offline, nothing started.
"""
import ast
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def strings_of(script: str, function: str) -> list[str]:
    tree = ast.parse((ROOT / "scripts" / script).read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == function)
    return [n.value for n in ast.walk(fn) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def test_the_project_sets_quiet_itself():
    addopts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]["addopts"]
    assert "-q" in addopts.split()


def test_the_module_23_contract_part_does_not_repeat_it():
    args = strings_of("check_m23.py", "part_contract")
    assert "app/tests/test_practical_contract.py" in args and "-q" not in args, args

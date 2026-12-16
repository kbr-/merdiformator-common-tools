"""Receipts of test runs: which state of the code a passed run speaks for."""

import json
import os
from pathlib import Path
import subprocess

import pytest

from merdiformator_tools.receipts import code_hash, passed

PROGRAM = Path(__file__).resolve().parents[1] / ".venv" / "bin" / "merdiformator-tests"


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    git(tmp_path, "init", "-q", str(root))
    for name in ("src/a.py", "src/b ą.py", "Proof.lean", "README.md", "data.json"):
        (root / name).write_text(f"first {name}")
    (root / ".gitignore").write_text("out/\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "first")
    return root


def git(root: Path, *arguments: str) -> None:
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *arguments], check=True)


def run(root: Path, state: Path, *command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(PROGRAM), *command], cwd=root, capture_output=True, text=True,
                          env=dict(os.environ, MERDIFORMATOR_STATE=str(state)))


def test_the_code_is_its_content_committed_or_not(checkout: Path) -> None:
    seen = [code_hash(checkout)]

    def changes(expected: bool) -> None:
        now = code_hash(checkout / "src")
        assert now is not None and (now not in seen) == expected, (now, seen)
        seen.append(now)

    (checkout / "README.md").write_text("second")
    (checkout / "data.json").write_text("second")
    (checkout / "out").mkdir()
    (checkout / "out" / "ignored.py").write_text("x")
    changes(False)
    for path in ("src/a.py", "src/b ą.py", "Proof.lean", "new.py"):
        (checkout / path).write_text("second")
        changes(True)
        git(checkout, "add", "-A")
        changes(False)
        git(checkout, "commit", "-qm", "next")
        changes(False)
    (checkout / "new.py").rename(checkout / "newer.py")
    changes(True)
    (checkout / "newer.py").unlink()
    (checkout / "src/a.py").write_text("first src/a.py")
    changes(True)
    (checkout / "src/b ą.py").write_text("first src/b ą.py")
    (checkout / "Proof.lean").write_text("first Proof.lean")
    assert code_hash(checkout) == seen[0]  # as it was at first


def test_no_code_outside_a_checkout(tmp_path: Path) -> None:
    assert code_hash(tmp_path) is None and not passed(tmp_path, tmp_path)
    ran = run(tmp_path, tmp_path / "state", "sh", "-c", "exit 4", "pytest")
    assert ran.returncode == 4 and "no receipt" in ran.stderr and not (tmp_path / "state").exists()


def test_a_passed_run_speaks_for_the_code_it_ran_on(checkout: Path, tmp_path: Path) -> None:
    state = tmp_path / "state"
    assert not passed(checkout, state)
    failed = run(checkout, state, "sh", "-c", "echo out; echo err >&2; exit 3", "pytest")
    assert failed.returncode == 3 and failed.stdout == "out\n" and failed.stderr.startswith("err\n")
    assert not passed(checkout, state)
    assert run(checkout, state, "true").returncode == 0
    assert not passed(checkout, state)  # no test ran
    assert run(checkout, state, "sh", "-c", "exit 0", "pytest", "tests/test a.py").returncode == 0
    assert passed(checkout, state)
    (checkout / "README.md").write_text("second")
    assert passed(checkout, state)
    (checkout / "src/a.py").write_text("second")
    assert not passed(checkout, state)
    run(checkout, state, "sh", "-c", "echo third > src/a.py", "lake", "build")
    assert not passed(checkout, state)  # the code changed during the run
    (checkout / "src/a.py").write_text("first src/a.py")
    assert passed(checkout, state)  # back to the code that passed
    [receipts] = [p for p in (state / "tests").iterdir() if p.stem == code_hash(checkout)]
    assert [(json.loads(line)["command"], json.loads(line)["exit"]) for line in receipts.read_text().splitlines()] == [
        ("sh -c 'echo out; echo err >&2; exit 3' pytest", 3), ("true", 0), ("sh -c 'exit 0' pytest 'tests/test a.py'", 0)]


def test_the_command_runs_in_its_own_environment(checkout: Path, tmp_path: Path) -> None:
    own = PROGRAM.parent
    ran = subprocess.run([str(PROGRAM), "sh", "-c", 'echo "$PATH|$VIRTUAL_ENV"'], cwd=checkout, capture_output=True, text=True,
                         env=dict(os.environ, PATH=f"{own}:/usr/bin:/bin", VIRTUAL_ENV=str(own.parent),
                                  MERDIFORMATOR_STATE=str(tmp_path / "state")))
    assert ran.stdout == "/usr/bin:/bin|\n"
    killed = run(checkout, tmp_path / "state", "sh", "-c", "kill -9 $$", "pytest")
    assert killed.returncode == 137 and not passed(checkout, tmp_path / "state")

"""Receipts of test runs: ``merdiformator-tests COMMAND...`` runs the command and writes down what ran,
on what code, and how it ended. ``tests=done`` in a certificate (``merdiformator_tools.certificate``)
needs a receipt of a run that passed on the code as it is now.

The code is the content of the checkout's ``.py`` and ``.lean`` files, new ones included, ignored ones
not; committing them, or changing anything else, leaves it the same. The receipts of one state of the
code are lines of ``<state>/tests/<hash of the code>.jsonl``, appended. Which tests had to run is not
judged: the receipt shows which did.
"""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from merdiformator_tools.certificate import CODE, TESTS

STATE = Path(os.environ.get("MERDIFORMATOR_STATE") or Path.home() / ".local" / "state" / "merdiformator")


def code_hash(directory: Path) -> str | None:
    """The hash of the code in the git checkout around ``directory``; None outside a checkout."""
    def git(root: str | Path, *arguments: str) -> str:
        # Without optional locks, so as not to stand in the way of a commit under way.
        return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, check=True,
                              env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout
    try:
        root = Path(git(directory, "rev-parse", "--show-toplevel").rstrip("\n"))
        blobs = {}
        for entry in git(root, "ls-files", "--stage", "-z").split("\0"):
            about, _, path = entry.partition("\t")
            if path.endswith(CODE):
                blobs[path] = about.split()[1]
        changed = {p for p in git(root, "ls-files", "--modified", "--others", "--exclude-standard", "-z").split("\0")
                   if p.endswith(CODE)}
        there = sorted(p for p in changed if (root / p).is_file())
        for path in changed:
            blobs.pop(path, None)
        if there:
            blobs |= zip(there, git(root, "hash-object", "--", *there).split())
    except (subprocess.CalledProcessError, OSError):
        return None
    return hashlib.sha256(json.dumps(sorted(blobs.items())).encode()).hexdigest()


def passed(directory: Path, state: Path = STATE) -> bool:
    """Whether a test run passed on the code around ``directory`` as it is now."""
    code = code_hash(directory)
    if code is None:
        return False
    try:
        lines = (state / "tests" / f"{code}.jsonl").read_text().splitlines()
    except OSError:
        return False
    receipts = [json.loads(line) for line in lines]
    return any(r["exit"] == 0 and TESTS.search(r["command"]) for r in receipts)


def outside_this_environment() -> dict[str, str]:
    """The environment without this program's own virtual environment, which ``uv run --project``
    puts first: the tests belong to another."""
    own = str(Path(sys.prefix) / "bin")
    environment = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    environment["PATH"] = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if p != own)
    return environment


def main() -> None:
    """merdiformator-tests COMMAND...: run the command here, and write a receipt of it."""
    command = sys.argv[1:]
    if not command:
        sys.exit("merdiformator-tests COMMAND...: for instance merdiformator-tests uv run pytest tests/test_x.py")
    code = code_hash(Path.cwd())  # before the run: a change during it leaves the receipt behind
    try:
        ended = subprocess.run(command, env=outside_this_environment()).returncode
    except OSError as error:
        sys.exit(f"merdiformator-tests: {error}")
    ended = ended if ended >= 0 else 128 - ended  # killed by a signal, as the shell says it
    if code is None:
        print("merdiformator-tests: no git checkout here, no receipt", file=sys.stderr)
    else:
        path = STATE / "tests" / f"{code}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"at": datetime.now(timezone.utc).isoformat(), "directory": str(Path.cwd()),
                  "command": shlex.join(command), "code": code, "exit": ended}
        with path.open("a") as receipts:
            receipts.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"paragon: {record['command']}; kod {code[:12]}; wyjście {ended}", file=sys.stderr)
    sys.exit(ended)

"""The stop hook that keeps the session working while its background tasks run."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time
from types import ModuleType

from hypothesis import given, strategies as st

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "background_work.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("background_work", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hook = load()
ids = st.text("abcdef0123456789-", min_size=1, max_size=12)
SHELL = "bash -c source /home/u/.claude/shell-snapshots/snapshot-bash-1-x.sh 2>/dev/null || true && cmd"
BLOCK = {"decision": "block", "reason": hook.MESSAGE}


def state(session: str, tasks: int, kinds: list[str]) -> dict[str, object]:
    """A daemon session's state.json, as Claude Code 2.1.348 wrote it."""
    return {"state": "working", "sessionId": session,
            "inFlight": {"tasks": tasks, "queued": 0, "kinds": kinds, "drainableMonitors": 0},
            "fan": [{"id": f"todo:{i}", "kind": "todo"} for i in range(3)]}


@given(ids, ids, st.booleans(), st.integers(0, 3), st.booleans(), st.booleans())
def test_blocks_once_exactly_when_this_session_has_a_task_in_flight(
        session: str, other: str, active: bool, tasks: int, own_state: bool, shell_mine: bool) -> None:
    job = state(session if own_state else other, tasks, ["monitor"] * tasks)
    shells = [(SHELL, session if shell_mine else other), ("python3 -I hook.py", session)]
    in_flight = (tasks > 0 and (own_state or other == session)) or shell_mine or other == session
    expected = BLOCK if in_flight and not active else None
    assert hook.decision({"session_id": session, "stop_hook_active": active}, job, shells) == expected
    assert hook.decision({"stop_hook_active": False}, job, shells) is None


def test_todos_alone_are_not_tasks_in_flight() -> None:
    assert not hook.tasks_in_flight("s", state("s", 0, []))
    assert hook.tasks_in_flight("s", state("s", 1, ["monitor"]))
    assert not hook.tasks_in_flight("s", None)
    assert not hook.tasks_in_flight("s", {"sessionId": "s", "inFlight": None})


def tool_shell(tmp_path: Path, session: str, body: str = "sleep 30") -> subprocess.Popen[bytes]:
    """A process like the shell of a Monitor: it writes to a pipe, not to any task output file.

    Like Claude Code's own, the shell runs more after the command, so bash does not exec it.
    """
    snapshot = tmp_path / "shell-snapshots" / "snapshot-bash-1-x.sh"
    snapshot.parent.mkdir(exist_ok=True)
    snapshot.write_text("")
    env = dict(os.environ, CLAUDE_CODE_SESSION_ID=session)
    return subprocess.Popen(["bash", "-c", f"source {snapshot} 2>/dev/null || true && {body} && pwd -P >| /dev/null"], env=env,
                            stdout=subprocess.PIPE)


def seen(session: str) -> bool:
    return hook.decision({"session_id": session, "stop_hook_active": False}, None,
                         hook.shells_of(hook.descendants(os.getpid()))) is not None


def test_sees_a_running_monitor_of_this_session_only(tmp_path: Path) -> None:
    mine = tool_shell(tmp_path, "sess-m")
    theirs = tool_shell(tmp_path, "sess-o")
    try:
        time.sleep(0.3)
        assert seen("sess-m") and seen("sess-o") and not seen("sess-x")
    finally:
        for p in (mine, theirs):
            p.kill()
            p.wait()
    assert not seen("sess-m")


def test_parent_of_a_process_named_oddly(tmp_path: Path) -> None:
    script = tmp_path / "odd ) name"
    script.write_text("#!/bin/sh\nsleep 30\n")
    script.chmod(0o755)
    shell = tool_shell(tmp_path, "sess-g", f"'{script}'; true")
    try:
        time.sleep(0.5)
        children = [pid for pid in hook.descendants(os.getpid()) if hook.parent(pid) == shell.pid]
        assert children and shell.pid in hook.descendants(os.getpid())
    finally:
        for pid in children:
            os.kill(pid, 9)
        shell.kill()
        shell.wait()


def test_run_as_claude_code_runs_it_reads_the_job_state(tmp_path: Path) -> None:
    jobs = tmp_path / ".claude" / "jobs" / "7f8e0c1c"
    jobs.mkdir(parents=True)
    session = "7f8e0c1c-4ba1-4a18-8773-84b360730248"

    def run(hook_input: dict[str, object]) -> str:
        return subprocess.run(["python3", "-I", str(HOOK)], input=json.dumps(hook_input), capture_output=True,
                              text=True, check=True, env=dict(os.environ, HOME=str(tmp_path))).stdout

    stop = {"session_id": session, "stop_hook_active": False}
    (jobs / "state.json").write_text(json.dumps(state(session, 1, ["monitor"])))
    assert json.loads(run(stop)) == BLOCK
    assert run(dict(stop, stop_hook_active=True)) == ""
    (jobs / "state.json").write_text(json.dumps(state(session, 0, [])))
    assert run(stop) == ""

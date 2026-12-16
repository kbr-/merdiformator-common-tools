"""The stop hook that keeps the session working while its background tasks run."""

import importlib.util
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


@given(ids, ids, st.booleans())
def test_blocks_only_for_this_sessions_running_tasks_and_only_once(session: str, other: str, active: bool) -> None:
    mine = f"/tmp/claude-1000/project/{session}/tasks/b1.output"
    theirs = f"/tmp/claude-1000/project/{other}/tasks/b2.output"
    answer = hook.decision({"session_id": session, "stop_hook_active": active}, [mine, "/dev/null"])
    assert (answer is not None) == (not active)
    if answer is not None:
        assert answer == {"decision": "block", "reason": hook.MESSAGE}
    if other != session:
        assert hook.decision({"session_id": session, "stop_hook_active": False}, [theirs]) is None
    assert hook.decision({"stop_hook_active": False}, [mine]) is None


def test_sees_a_file_held_open_by_a_grandchild_named_oddly(tmp_path: Path) -> None:
    output = tmp_path / "sess-1" / "tasks" / "b9.output"
    output.parent.mkdir(parents=True)
    # A shell whose child holds the file open; the child's name has a space and a parenthesis.
    script = tmp_path / "odd ) name"
    script.write_text("#!/bin/sh\nsleep 30\n")
    script.chmod(0o755)
    with output.open("w") as out:
        holder = subprocess.Popen(["sh", "-c", f"'{script}'; true"], stdout=out)
    try:
        time.sleep(0.5)
        me = os.getpid()
        assert holder.pid in hook.descendants(me)
        grandchildren = [pid for pid in hook.descendants(me) if hook.parent(pid) == holder.pid]
        assert grandchildren
        assert hook.any_running("sess-1", hook.files_of(grandchildren))
    finally:
        holder.kill()
        subprocess.run(["pkill", "-f", str(script)], check=False)
        holder.wait()
    assert not hook.any_running("sess-1", hook.files_of(hook.descendants(os.getpid())))

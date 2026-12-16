"""The stop hook that keeps the session working while its background tasks run."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time
from types import ModuleType
from collections.abc import Iterator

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
    for idle in (False, True):
        expected = BLOCK if in_flight and not (active and idle) else None
        assert hook.decision({"session_id": session, "stop_hook_active": active}, job, shells,
                             idle=idle) == expected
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
    # stop_hook_active alone (no transcript to show nothing was done since the block): blocked.
    assert json.loads(run(dict(stop, stop_hook_active=True))) == BLOCK
    (jobs / "state.json").write_text(json.dumps(state(session, 0, [])))
    assert run(stop) == ""


AGENT = "acdb38258c34edbfd"


def notification(agent: str, when: str, status: bool = True) -> bytes:
    """A record as Claude Code 2.1.349 wrote one: a task's end (with a status) or a Monitor event."""
    content = (f"<task-notification>\n<task-id>{agent}</task-id>\n<tool-use-id>toolu_01</tool-use-id>\n"
               + ("<status>completed</status>\n<summary>Agent finished</summary>\n" if status
                  else "<summary>Monitor event: x</summary>\n<event>tick</event>\n")
               + "</task-notification>")
    return json.dumps({"type": "queue-operation", "operation": "enqueue", "timestamp": when,
                       "content": content}, separators=(",", ":")).encode()


def message(kind: str, when: str) -> bytes:
    return json.dumps({"type": kind, "timestamp": when, "message": {"role": kind, "content": "x"}},
                      separators=(",", ":")).encode()


@given(st.lists(st.sampled_from(["10", "20", "30", "40"]), max_size=3), st.sampled_from(["", "15", "25", "45"]))
def test_an_agent_is_in_flight_unless_it_ended_after_its_last_message(end_times: list[str], last: str) -> None:
    assert hook.in_flight(last, end_times) == all(end < last for end in end_times)


def test_ends_are_its_own_status_notifications_and_task_stops() -> None:
    records = [notification(AGENT, "T1"), notification(AGENT, "T2", status=False),
               notification("other0000000000000", "T3"),
               json.dumps({"type": "user", "timestamp": "T4",
                           "content": f"Successfully stopped task: {AGENT} (sleep)"}).encode(),
               json.dumps({"type": "user", "timestamp": "T5",
                           "content": f"Successfully stopped task: {AGENT}x"}).encode(),
               notification(AGENT, "T6").replace(b'"timestamp":"T6",', b""), b"not json " + AGENT.encode()]
    assert list(hook.ends(AGENT, records)) == ["T1", "T4"]


def test_last_turn_is_the_last_user_or_assistant_record() -> None:
    records = [message("assistant", "2026-01-01T00:00:01Z"), message("user", "2026-01-01T00:00:03Z"),
               json.dumps({"type": "api-request", "timestamp": "2026-01-01T00:00:09Z"}).encode()]
    assert hook.last_turn(records) == "2026-01-01T00:00:03Z"
    assert hook.last_turn([]) == ""


def agent_files(subagents: Path, agent: str, shape: str, finished: bool = False) -> None:
    subagents.mkdir(parents=True, exist_ok=True)
    meta: dict[str, object] = {"agentType": "general-purpose", "requestShape": shape}
    if finished:
        meta["finished"] = True
    (subagents / f"agent-{agent}.meta.json").write_text(json.dumps(meta))
    (subagents / f"agent-{agent}.jsonl").write_bytes(message("assistant", "2026-01-01T00:00:05Z") + b"\n")


def test_candidates_are_background_agents_of_this_process(tmp_path: Path) -> None:
    agent_files(tmp_path, AGENT, "background")
    agent_files(tmp_path, "fore0000000000000", "foreground")
    made = (tmp_path / f"agent-{AGENT}.meta.json").stat().st_mtime
    assert hook.candidate_agents(tmp_path, None) == [AGENT]
    assert hook.candidate_agents(tmp_path, made) == [AGENT]
    assert hook.candidate_agents(tmp_path, made + 1) == []
    assert hook.candidate_agents(tmp_path / "missing", None) == []
    agent_files(tmp_path, AGENT, "background", finished=True)  # ended its work
    assert hook.candidate_agents(tmp_path, None) == []
    agent_files(tmp_path, AGENT, "background")  # resumed: Claude Code drops the mark
    assert hook.candidate_agents(tmp_path, None) == [AGENT]


def test_run_as_claude_code_runs_it_sees_a_background_agent(tmp_path: Path) -> None:
    session = "6c7bb9d5-ed64-41e1-b15e-0b7ca7b9989e"
    transcript = tmp_path / f"{session}.jsonl"
    subagents = tmp_path / session / "subagents"
    agent_files(subagents, AGENT, "background")
    agent = subagents / f"agent-{AGENT}.jsonl"
    stop = {"session_id": session, "stop_hook_active": False, "transcript_path": str(transcript)}

    def run() -> str:
        return subprocess.run(["python3", "-I", str(HOOK)], input=json.dumps(stop), capture_output=True,
                              text=True, check=True, env=dict(os.environ, HOME=str(tmp_path))).stdout

    transcript.write_bytes(message("user", "2026-01-01T00:00:01Z") + b"\n")
    assert json.loads(run()) == BLOCK  # running: no end written down
    transcript.write_bytes(transcript.read_bytes() + notification(AGENT, "2026-01-01T00:00:06Z") + b"\n")
    assert run() == ""  # ended after its last message
    agent.write_bytes(agent.read_bytes() + message("user", "2026-01-01T00:00:09Z") + b"\n")
    assert json.loads(run()) == BLOCK  # resumed after that end
    (subagents / "agent-parent00000000000.jsonl").write_bytes(notification(AGENT, "2026-01-01T00:00:10Z"))
    assert run() == ""  # ended again, written down by the agent that started it
    (subagents / "agent-parent00000000000.jsonl").unlink()
    assert json.loads(run()) == BLOCK
    agent_files(subagents, AGENT, "background", finished=True)
    agent.write_bytes(agent.read_bytes() + message("user", "2026-01-01T00:00:09Z") + b"\n")
    assert run() == ""  # marked finished by Claude Code, with no end in any transcript


def block_record(command: str = 'python3 -I "$HOME"/dev/merdiformator-common-tools/hooks/background_work.py') -> bytes:
    """A Stop block as Claude Code 2.1.349 wrote it into the transcript."""
    return json.dumps({"isSidechain": False, "type": "attachment", "timestamp": "2026-12-16T15:59:52.502Z",
                       "attachment": {"type": "hook_blocking_error", "hookName": "Stop", "hookEvent": "Stop",
                                      "blockingError": {"blockingError": hook.MESSAGE, "command": command}}},
                      separators=(",", ":")).encode()


def tool_call(sidechain: bool = False) -> bytes:
    return json.dumps({"isSidechain": sidechain, "type": "assistant", "timestamp": "2026-12-16T15:59:55Z",
                       "message": {"role": "assistant", "content": [
                           {"type": "text", "text": "Adding it:"},
                           {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {"command": "true"}}]}},
                      separators=(",", ":")).encode()


TEXT = message("assistant", "2026-12-16T16:00:02Z")


def test_idle_only_with_no_tool_of_the_session_since_the_last_block() -> None:
    def idle(oldest_first: list[bytes]) -> bool:
        return bool(hook.idle_since_block(reversed(oldest_first)))

    assert idle([tool_call(), block_record(), TEXT])
    assert not idle([block_record(), tool_call(), TEXT])  # worked after the block
    assert idle([block_record(), tool_call(sidechain=True)])  # an agent's call
    assert not idle([block_record(), tool_call(), block_record().replace(b"Stop", b"PreToolUse")])
    assert not idle([block_record("other_hook.py"), TEXT])  # another hook's block
    assert not idle([TEXT])
    assert idle([block_record(), tool_call(), block_record()])


def test_run_as_claude_code_runs_it_blocks_again_after_work(tmp_path: Path) -> None:
    session = "7f8e0c1c-4ba1-4a18-8773-84b360730248"
    (tmp_path / ".claude" / "jobs" / "7f8e0c1c").mkdir(parents=True)
    (tmp_path / ".claude" / "jobs" / "7f8e0c1c" / "state.json").write_text(json.dumps(state(session, 1, ["monitor"])))
    transcript = tmp_path / f"{session}.jsonl"
    stop = {"session_id": session, "stop_hook_active": True, "transcript_path": str(transcript)}

    def run() -> str:
        return subprocess.run(["python3", "-I", str(HOOK)], input=json.dumps(stop), capture_output=True,
                              text=True, check=True, env=dict(os.environ, HOME=str(tmp_path))).stdout

    transcript.write_bytes(b"\n".join([TEXT, block_record(), TEXT]) + b"\n")
    assert run() == ""  # straight after the block, nothing done: let through
    transcript.write_bytes(b"\n".join([TEXT, block_record(), tool_call(), tool_call(), TEXT]) + b"\n")
    assert json.loads(run()) == BLOCK  # the session worked, the monitor still runs: blocked again


@given(st.lists(st.binary(min_size=0, max_size=40).map(lambda b: b.replace(b"\n", b"")), max_size=30),
       st.integers(1, 64), st.booleans())
def test_backwards_reads_the_records_from_the_last_back(records: list[bytes], chunk: int, final_newline: bool) -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "t.jsonl"
        path.write_bytes(b"\n".join(records) + (b"\n" if final_newline and records else b""))
        assert list(hook.backwards(path, chunk)) == [r for r in reversed(records) if r]
        assert list(hook.forwards(path)) == [r for r in records if r]


def test_the_search_for_the_last_block_stops_at_the_deciding_record() -> None:
    def newest_first(decisive: bytes) -> Iterator[bytes]:
        yield TEXT
        yield tool_call(sidechain=True)
        yield decisive
        raise AssertionError("read past the record that decides")

    assert hook.idle_since_block(newest_first(block_record()))
    assert not hook.idle_since_block(newest_first(tool_call()))


def test_a_missing_transcript_reads_as_empty(tmp_path: Path) -> None:
    assert list(hook.backwards(tmp_path / "missing.jsonl")) == []
    assert list(hook.forwards(tmp_path / "missing.jsonl")) == []


def test_latest_ends_takes_each_agents_last_end_in_one_pass() -> None:
    records = iter([notification(AGENT, "T1"), notification("b" * 17, "T2"), notification(AGENT, "T3"),
                    notification(AGENT, "T0")])
    assert hook.latest_ends([AGENT, "b" * 17, "c" * 17], records) == {AGENT: "T3", "b" * 17: "T2"}

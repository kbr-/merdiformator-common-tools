"""The stop hook that keeps the session working while its tasks are in flight, and its declarations."""

from collections.abc import Iterable, Iterator
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import threading
import time
from hypothesis import given, strategies as st
import pytest

from merdiformator_tools import inflight as hook
from merdiformator_tools.certificate import Seen, look

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "background_work.py"
ids = st.text("abcdef0123456789-", min_size=1, max_size=12)
SHELL = "bash -c source /home/u/.claude/shell-snapshots/snapshot-bash-1-x.sh 2>/dev/null || true && cmd"


def blocks(output: str) -> bool:
    return output != "" and json.loads(output)["decision"] == "block"


def state(session: str, tasks: int, kinds: list[str]) -> dict[str, object]:
    """A daemon session's state.json, as Claude Code 2.1.348 wrote it."""
    return {"state": "working", "sessionId": session,
            "inFlight": {"tasks": tasks, "queued": 0, "kinds": kinds, "drainableMonitors": 0},
            "fan": [{"id": f"todo:{i}", "kind": "todo"} for i in range(3)]}


@given(ids, ids, st.integers(0, 3), st.booleans(), st.booleans())
def test_every_stop_is_blocked_while_tasks_run_unless_declared_for_exactly_them(
        session: str, other: str, count: int, own_state: bool, shell_mine: bool) -> None:
    job = state(session if own_state else other, count, ["monitor"] * count)
    shells = [(41, SHELL, session if shell_mine else other), (42, "python3 -I hook.py", session)]
    tasks = frozenset(hook.daemon_tasks(session, job) | hook.tool_shell_tasks(session, shells))
    in_flight = (count > 0 and (own_state or other == session)) or shell_mine or other == session
    assert bool(tasks) == in_flight
    answer = hook.decision(tasks, None)
    assert (answer is not None) == in_flight  # no exception for a second stop, or for no tool since
    if answer is not None:
        assert answer["reason"].startswith(hook.MESSAGE) and "merdiformator-idle" in answer["reason"]
        assert all(task in answer["reason"] for task in tasks)
        assert hook.decision(tasks, hook.Declaration(tasks, "c")) is None  # declared for exactly these tasks
        overtaken = hook.decision(tasks, hook.Declaration(tasks, "c"), overtaken=True)
        assert overtaken is not None
        for blocked in (answer, overtaken):  # whenever it blocks, it asks for the entry if it was right
            assert "Jeśli stop hook miał rację, zanotuj to w dzienniczku" in blocked["reason"]
            assert "merdiformator-defects add --reasoning" in blocked["reason"]
        assert hook.decision(tasks, hook.Declaration(tasks | {"shell:1"}, "c")) is not None  # for other tasks: no
        assert hook.decision(tasks, hook.Declaration(frozenset(), "c")) is not None


def test_todos_alone_are_not_tasks_in_flight() -> None:
    assert hook.daemon_tasks("s", state("s", 0, [])) == set()
    assert hook.daemon_tasks("s", state("s", 1, ["monitor"])) == {"daemon:1 in flight"}
    running = state("s", 1, ["monitor"])
    running["fan"] = [{"id": "bd8swtva2", "kind": "monitor"}, {"id": "todo:1", "kind": "todo"}]
    assert hook.daemon_tasks("s", running) == {"daemon:bd8swtva2"}
    assert hook.daemon_tasks("s", None) == set()
    assert hook.daemon_tasks("s", {"sessionId": "s", "inFlight": None}) == set()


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
    return bool(hook.tool_shell_tasks(session, hook.shells_of(hook.descendants(os.getpid()))))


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


def run_hook(hook_input: dict[str, object], home: Path) -> str:
    return subprocess.run(["python3", "-I", str(HOOK)], input=json.dumps(hook_input), capture_output=True,
                          text=True, check=True, env=dict(os.environ, HOME=str(home),
                                                          MERDIFORMATOR_STATE=str(home / "state"))).stdout


def test_declarations_are_appended_and_the_last_unspent_one_counts(tmp_path: Path) -> None:
    first, second = hook.Declaration(frozenset({"shell:1"}), "c1"), hook.Declaration(frozenset({"shell:1", "agent:a"}), "c2")
    assert hook.declared("s", tmp_path) is None
    hook.declare("s", first, {"docs": "done"}, tmp_path)
    hook.declare("s", second, {"docs": "shell:1"}, tmp_path)
    log = hook.declarations("s", tmp_path).read_text().splitlines()
    assert [json.loads(line)["answers"]["docs"] for line in log] == ["done", "shell:1"]  # both kept, in order
    assert hook.declared("s", tmp_path) == second
    hook.spend("s", tmp_path)
    assert hook.declared("s", tmp_path) is None  # spent, and the one before it does not come back
    assert hook.declarations("s", tmp_path).read_text().splitlines()[:2] == log
    hook.declare("s", first, {}, tmp_path)
    assert hook.declared("s", tmp_path) == first


def test_waiting_for_its_call_the_program_reads_only_what_is_appended(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "t.jsonl"
    other = json.dumps({"type": "other"})
    own = json.dumps({"type": "call-started", "toolUseId": "own", "input": {"command": "merdiformator-idle docs=none"}})
    mention = json.dumps({"type": "other", "text": "merdiformator-idle"})
    path.write_text(f"{other}\n" * 3 + other[:5])  # the last record is still being written
    looks = []

    def counted(lines: Iterable[bytes], named: Iterable[str], files: Iterable[str]) -> Seen | None:
        looks.append(1)
        return look(lines, named, files)
    monkeypatch.setattr(hook, "look", counted)

    def append() -> None:
        half = own.index("docs")  # past the name of the program
        for piece in (other[5:] + "\n", f"{mention}\n", own[:half], own[half:] + "\n"):
            time.sleep(0.25)
            with path.open("a") as f:
                f.write(piece)
    writer = threading.Thread(target=append)
    writer.start()
    seen = hook.seen_by(str(path), [], [])
    writer.join()
    assert seen.call == "own" and len(looks) == 3  # at first, at the mention, and at the call


def test_the_wait_goes_on_from_the_line_it_found(tmp_path: Path) -> None:
    path = tmp_path / "t"
    path.write_bytes(b"word 0\nother\nword 1\nword 2\n")
    assert hook.wait_for(b"word", path, 0) == 7
    assert hook.wait_for(b"word", path, 7) == 20  # past the line without it
    assert hook.wait_for(b"word", path, 23) == 27  # from the middle of the line
    assert hook.wait_for(b"word", path, 20) == 27


def test_the_command_is_found_in_the_line_of_a_tool_shell(tmp_path: Path) -> None:
    line = ("/bin/bash -c source /h/.claude/shell-snapshots/snapshot-bash-1-x.sh 2>/dev/null || true && "
            "{ 'eval' 'case x in esac'; } && eval 'echo '\"'\"'a b'\"'\"' | cat' && pwd -P >| /tmp/claude-1-cwd")
    assert hook.command_of(line) == "'echo 'a b' | cat'"


def record(at: float, **fields: object) -> bytes:
    return json.dumps({"timestamp": datetime.fromtimestamp(at, timezone.utc).isoformat(), **fields}).encode()


def test_mcp_tasks_are_in_flight_until_their_end(tmp_path: Path) -> None:
    def ended(task: str, at: float) -> bytes:
        return record(at, type="queue-operation", operation="enqueue",
                      content=f"<task-notification>\n<task-id>{task}</task-id>\n<status>completed</status>")

    def read(*records: bytes, last: int = 0) -> Iterator[bytes]:
        """The records from the last back; reading past record ``last`` fails."""
        for i in range(len(records) - 1, -1, -1):
            assert i >= last, f"read record {i}"
            yield records[i]
    assert hook.mcp_tasks("s", read(b"", last=1), None, tmp_path) == set()  # none noted: nothing is read
    before = time.time()
    hook.note_mcp_task("s", "k1", tmp_path)
    hook.note_mcp_task("s", "k2", tmp_path)
    old = [record(before - 9, type="user"), record(before - 8, type="user")]
    later = [b'{"type": "mode"}', record(time.time() + 1, type="user", message={"content": "k1 k2"})]
    assert hook.mcp_tasks("s", read(*old, *later, last=1), None, tmp_path) == {"mcp:k1", "mcp:k2"}
    assert hook.mcp_tasks("other", read(), None, tmp_path) == set()
    assert hook.mcp_tasks("s", read(*old), time.time() + 1, tmp_path) == set()  # of a process that is gone
    late = [*old, *later, ended("k1", time.time() + 2), record(time.time() + 2, type="user")]  # more after the end
    assert hook.mcp_tasks("s", read(*late, last=1), None, tmp_path) == {"mcp:k2"}
    assert hook.mcp_tasks("s", read(*old, *later, last=1), None, tmp_path) == {"mcp:k2"}  # its end is noted
    # As TaskStop of Claude Code 2.1.350 says it of an MCP task.
    said = json.dumps({"message": "Task k2 (“slow/wait”) is stopped. Cancellations are fire and forget.", "task_id": "k2"}, ensure_ascii=False)
    other = record(time.time() + 3, type="user", message={"content": [{"type": "tool_result", "content": said.replace("k2", "k22")}]})
    assert hook.mcp_tasks("s", read(*late, other, last=1), None, tmp_path) == {"mcp:k2"}
    stopped = record(time.time() + 3, type="user", message={"content": [{"type": "tool_result", "content": said}]})
    assert hook.mcp_tasks("s", read(*late, stopped, last=len(late)), None, tmp_path) == set()


def test_the_end_of_an_mcp_task_is_found_before_the_note_of_another(tmp_path: Path) -> None:
    notes = tmp_path / "mcp" / "s.jsonl"
    notes.parent.mkdir()
    notes.write_text("".join(json.dumps({"at": json.loads(record(at))["timestamp"], "task": task}) + "\n"
                             for at, task in ((100, "k1"), (200, "k2"))))
    end = record(150, content="<task-notification><task-id>k1</task-id><status>completed</status>")
    records = [record(90), record(110), end, record(190), record(210)]
    assert hook.mcp_tasks("s", reversed(records), None, tmp_path) == {"mcp:k2"}


def test_a_stop_is_blocked_while_an_mcp_task_runs(tmp_path: Path) -> None:
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(json.dumps({"type": "mode"}) + "\n")
    stop: dict[str, object] = {"session_id": "s", "transcript_path": str(transcript)}
    assert run_hook(stop, tmp_path) == ""
    hook.note_mcp_task("s", "k70va9x2b", tmp_path / "state")
    assert "mcp:k70va9x2b" in json.loads(run_hook(stop, tmp_path))["reason"]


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
    assert hook.agent_in_flight(last, end_times) == all(end < last for end in end_times)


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
    session = "00000000-test-4000-8000-session00001"
    transcript = tmp_path / f"{session}.jsonl"
    subagents = tmp_path / session / "subagents"
    agent_files(subagents, AGENT, "background")
    agent = subagents / f"agent-{AGENT}.jsonl"
    stop = {"session_id": session, "stop_hook_active": False, "transcript_path": str(transcript)}

    def run() -> str:
        return subprocess.run(["python3", "-I", str(HOOK)], input=json.dumps(stop), capture_output=True,
                              text=True, check=True, env=dict(os.environ, HOME=str(tmp_path))).stdout

    transcript.write_bytes(message("user", "2026-01-01T00:00:01Z") + b"\n")
    assert blocks(run())  # running: no end written down
    transcript.write_bytes(transcript.read_bytes() + notification(AGENT, "2026-01-01T00:00:06Z") + b"\n")
    assert run() == ""  # ended after its last message
    agent.write_bytes(agent.read_bytes() + message("user", "2026-01-01T00:00:09Z") + b"\n")
    assert blocks(run())  # resumed after that end
    (subagents / "agent-parent00000000000.jsonl").write_bytes(notification(AGENT, "2026-01-01T00:00:10Z"))
    assert run() == ""  # ended again, written down by the agent that started it
    (subagents / "agent-parent00000000000.jsonl").unlink()
    assert blocks(run())
    agent_files(subagents, AGENT, "background", finished=True)
    agent.write_bytes(agent.read_bytes() + message("user", "2026-01-01T00:00:09Z") + b"\n")
    assert run() == ""  # marked finished by Claude Code, with no end in any transcript


@given(st.lists(st.binary(min_size=0, max_size=40).map(lambda b: b.replace(b"\n", b"")), max_size=30),
       st.booleans())
def test_forwards_reads_the_records(records: list[bytes], final_newline: bool) -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "t.jsonl"
        path.write_bytes(b"\n".join(records) + (b"\n" if final_newline and records else b""))
        assert list(hook.forwards(path)) == [r for r in records if r]
    assert list(hook.forwards(Path("/nonexistent/t.jsonl"))) == []


def test_latest_ends_takes_each_agents_last_end_in_one_pass() -> None:
    records = iter([notification(AGENT, "T1"), notification("b" * 17, "T2"), notification(AGENT, "T3"),
                    notification(AGENT, "T0")])
    assert hook.latest_ends([AGENT, "b" * 17, "c" * 17], records) == {AGENT: "T3", "b" * 17: "T2"}

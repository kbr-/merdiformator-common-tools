"""Stop hook: while a background task of this session is still in flight, keep working.

A task in flight is seen three ways, any one enough:

- Claude Code's own state of a session run by its daemon (``claude attach``, ``--bg``):
  ``~/.claude/jobs/<first 8 characters of the session id>/state.json`` counts every task in flight,
  of any kind (monitors, background commands, agents), under ``inFlight.tasks``.
- The processes of the session's tools: Claude Code runs each Bash command and each Monitor in a
  shell that sources one of its ``shell-snapshots`` and carries ``CLAUDE_CODE_SESSION_ID``. Such a
  shell among the descendants of the Claude Code process running the hook, other than the hook's own
  ancestors, is a tool of this session still running: at a stop no foreground tool is left, so it
  is a background one. Where it writes its output does not matter.
- A background agent: it runs inside the Claude Code process, with no process of its own, so it is
  seen from its files. Each agent of the session has ``subagents/agent-<id>.meta.json`` beside the
  session's transcript, with ``requestShape`` ``background`` for one run in the background, and
  ``"finished": true`` once it has ended its work (dropped when it is resumed). Such an agent, not
  finished, made since the Claude Code process started (an older one died with an older process) is in
  flight unless an end of it is written down at or after its own last message: the
  ``<task-notification>`` of task ``<id>`` with a ``<status>``, or ``Successfully stopped task: <id>``
  from TaskStop, in the session's transcript or in the transcript of the agent that started it. An
  agent resumed after an end (SendMessage) writes messages after that end, so it counts again.

The stop is blocked with the rule from AGENTS.md. A stop that comes straight after such a block, with
no tool used since, goes through, so a session with nothing left to do in parallel is not held in a
loop until its runs end; but once the session has used a tool after a block, its next stop with a
task in flight is blocked again. ``stop_hook_active`` alone cannot tell the two apart: Claude Code
keeps it true for the whole continuation after a block, work done in it included, so the hook reads
the transcript back to its last block.

Only the descendants of the Claude Code process running the hook are looked at, not the whole
machine: Theta(c) for its c descendants.
"""

from collections.abc import Iterable, Iterator
import json
import os
from pathlib import Path
import re
import sys

MESSAGE = ("Zgodnie z zasadami z agents.md, jesli masz rownolegle prace do wykonania, wykonujesz ja w tym "
           "momencie, mordo.")
SNAPSHOT = "/shell-snapshots/snapshot-"
JOBS = Path.home() / ".claude" / "jobs"

# A process as the hook sees it: its command line, and the session id in its environment (or None).
Shell = tuple[str, str | None]


def any_tool_shell(session: str, shells: Iterable[Shell]) -> bool:
    return bool(session) and any(SNAPSHOT in cmdline and owner == session for cmdline, owner in shells)


def tasks_in_flight(session: str, state: object) -> bool:
    """Whether a daemon session's ``state.json`` (parsed) shows a task of ``session`` in flight."""
    if not session or not isinstance(state, dict) or state.get("sessionId") != session:
        return False
    in_flight = state.get("inFlight")
    tasks = in_flight.get("tasks") if isinstance(in_flight, dict) else None
    return isinstance(tasks, int) and tasks > 0


def candidate_agents(subagents: Path, since: float | None) -> list[str]:
    """Ids of the background agents in ``subagents`` made (or resumed: the file is written again) at
    or after ``since`` (any, if None) and not marked ``finished``.

    Claude Code sets ``"finished": true`` when an agent ends its work and drops it when the agent is
    resumed; an agent stopped by TaskStop is not marked, its end is in the transcripts (``ends``)."""
    found = []
    for meta in subagents.glob("agent-*.meta.json"):
        try:
            made = meta.stat().st_mtime
            fields = json.loads(meta.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(fields, dict) or fields.get("finished") is True:
            continue
        if fields.get("requestShape") == "background" and (since is None or made >= since):
            found.append(meta.name[len("agent-"):-len(".meta.json")])
    return found


def end_time(agent: str, line: bytes) -> str | None:
    """The time of ``line`` if it is a record that writes down an end of task ``agent``."""
    if agent.encode() not in line:
        return None
    task = re.escape(agent.encode())
    marker = re.compile(rb"<task-id>" + task + rb"</task-id>(?:(?!</task-notification>).){0,4000}?<status>"
                        rb"|Successfully stopped task: " + task + rb"\b", re.S)
    return timestamp(line) if marker.search(line) else None


def ends(agent: str, transcript: Iterable[bytes]) -> Iterable[str]:
    """Times of the records of ``transcript`` (its lines) that write down an end of task ``agent``."""
    for line in transcript:
        when = end_time(agent, line)
        if when is not None:
            yield when


def latest_ends(agents: Iterable[str], transcript: Iterable[bytes]) -> dict[str, str]:
    """The latest end written down in ``transcript`` of each of ``agents`` that has one: one pass."""
    wanted = list(agents)
    latest: dict[str, str] = {}
    for line in transcript:
        for agent in wanted:
            when = end_time(agent, line)
            if when is not None and when > latest.get(agent, ""):
                latest[agent] = when
    return latest


def timestamp(line: bytes) -> str | None:
    try:
        record = json.loads(line)
    except ValueError:
        return None
    when = record.get("timestamp") if isinstance(record, dict) else None
    return when if isinstance(when, str) else None


def last_turn(agent_transcript: Iterable[bytes]) -> str:
    """Time of the agent's last message (``user`` or ``assistant`` record), "" if none."""
    last = ""
    for line in agent_transcript:
        if b'"type":"user"' in line or b'"type":"assistant"' in line:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and record.get("type") in ("user", "assistant"):
                when = record.get("timestamp")
                last = max(last, when) if isinstance(when, str) else last
    return last


def in_flight(last: str, end_times: Iterable[str]) -> bool:
    """An agent is in flight unless an end of it is written down at or after its last message:
    an agent resumed after an end (SendMessage) writes messages after it, and counts again."""
    return not any(end >= last for end in end_times)


def blocked(line: bytes) -> bool:
    """Whether a transcript record is a block of a stop by this hook."""
    if b'"hook_blocking_error"' not in line or b"background_work.py" not in line:
        return False
    try:
        record = json.loads(line)
    except ValueError:
        return False
    attachment = record.get("attachment") if isinstance(record, dict) else None
    return (isinstance(attachment, dict) and attachment.get("type") == "hook_blocking_error"
            and attachment.get("hookEvent") == "Stop" and "background_work.py" in json.dumps(attachment))


def used_a_tool(line: bytes) -> bool:
    """Whether a transcript record is the session's own (not an agent's) call of a tool."""
    if b'"tool_use"' not in line:
        return False
    try:
        record = json.loads(line)
    except ValueError:
        return False
    if not isinstance(record, dict) or record.get("type") != "assistant" or record.get("isSidechain") is True:
        return False
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_use" for b in content)


def idle_since_block(newest_first: Iterable[bytes]) -> bool:
    """Whether a transcript, given as its records from the last back, ends with a block by this hook
    and no tool used after it. It reads only back to the first record that decides."""
    for line in newest_first:
        if blocked(line):
            return True
        if used_a_tool(line):
            return False
    return False


def decision(hook_input: dict[str, object], job_state: object, shells: Iterable[Shell],
             agents: bool = False, idle: bool = False) -> dict[str, str] | None:
    """The hook's answer: a block with MESSAGE, or None to let the stop through.

    ``agents`` says whether a background agent of the session is in flight, ``idle`` whether the
    session has used no tool since this hook last blocked a stop."""
    if hook_input.get("stop_hook_active") is True and idle:
        return None
    session = hook_input.get("session_id")
    if not isinstance(session, str):
        return None
    if not agents and not tasks_in_flight(session, job_state) and not any_tool_shell(session, shells):
        return None
    return {"decision": "block", "reason": MESSAGE}


def job_state(session: str) -> object:
    """The parsed ``state.json`` of a daemon session, or None (no such session, or unreadable)."""
    try:
        return json.loads((JOBS / session[:8] / "state.json").read_text())
    except (OSError, ValueError):
        return None


def shells_of(pids: Iterable[int]) -> Iterable[Shell]:
    """Command line and ``CLAUDE_CODE_SESSION_ID`` of each of ``pids`` (unreadable ones skipped)."""
    for pid in pids:
        try:
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            environ = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
        except OSError:
            continue
        owner = next((v[len(b"CLAUDE_CODE_SESSION_ID="):].decode(errors="replace") for v in environ
                      if v.startswith(b"CLAUDE_CODE_SESSION_ID=")), None)
        yield cmdline, owner


def parent(pid: int) -> int | None:
    try:
        # The command name, in parentheses, may hold spaces: the fields after its ")" are fixed.
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        return None


def ancestors(pid: int) -> Iterable[int]:
    current = parent(pid)
    while current is not None and current > 1:
        yield current
        current = parent(current)


def claude_ancestor(pid: int) -> int | None:
    """The nearest ancestor of ``pid`` running Claude Code (its binary under ``.../claude/...``)."""
    for current in ancestors(pid):
        try:
            if "/claude/" in os.readlink(f"/proc/{current}/exe"):
                return current
        except OSError:
            pass
    return None


def descendants(root: int) -> Iterable[int]:
    """``root``'s descendants, breadth first, from the kernel's per-thread children lists."""
    queue = [root]
    while queue:
        pid = queue.pop(0)
        for children in Path(f"/proc/{pid}/task").glob("*/children"):
            try:
                found = [int(c) for c in children.read_text().split()]
            except OSError:
                continue
            yield from found
            queue.extend(found)


def started(pid: int) -> float | None:
    """When process ``pid`` started, in seconds since the epoch."""
    try:
        ticks = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
        boot = next(int(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines()
                    if line.startswith("btime "))
    except (OSError, IndexError, ValueError, StopIteration):
        return None
    return boot + ticks / os.sysconf("SC_CLK_TCK")


def backwards(path: Path, chunk: int = 1 << 20) -> Iterator[bytes]:
    """The records (non-empty lines) of a file from the last back, read ``chunk`` bytes at a time: memory for
    one chunk and the longest record, whatever the file's size."""
    try:
        f = path.open("rb")
    except OSError:
        return
    with f:
        position = f.seek(0, os.SEEK_END)
        rest = b""
        while position > 0:
            size = min(chunk, position)
            position -= size
            f.seek(position)
            pieces = (f.read(size) + rest).split(b"\n")
            rest = pieces[0]
            yield from (line for line in reversed(pieces[1:]) if line)
        if rest:
            yield rest


def forwards(path: Path) -> Iterator[bytes]:
    """The records (non-empty lines) of a file, one at a time."""
    try:
        f = path.open("rb")
    except OSError:
        return
    with f:
        for line in f:
            if line.rstrip(b"\n"):
                yield line.rstrip(b"\n")


def background_agents(transcript_path: str) -> bool:
    """Whether a background agent of the session with this transcript is in flight."""
    transcript = Path(transcript_path)
    subagents = transcript.with_suffix("") / "subagents"
    claude = claude_ancestor(os.getpid())
    candidates = candidate_agents(subagents, started(claude) if claude is not None else None)
    if not candidates:
        return False
    # An agent's end is written into the transcript of whoever started it: the session or an agent.
    records = (line for path in [transcript, *subagents.glob("agent-*.jsonl")] for line in forwards(path))
    latest = latest_ends(candidates, records)
    return any(in_flight(last_turn(forwards(subagents / f"agent-{agent}.jsonl")),
                         [latest[agent]] if agent in latest else [])
               for agent in candidates)


def tool_shells() -> Iterable[Shell]:
    """The descendants of the Claude Code process running the hook, but the hook's own ancestors."""
    me = os.getpid()
    claude = claude_ancestor(me)
    if claude is None:
        return ()
    mine = set(ancestors(me)) | {me}
    return shells_of(pid for pid in descendants(claude) if pid not in mine)


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    hook_input = hook_input if isinstance(hook_input, dict) else {}
    session = hook_input.get("session_id")
    state = job_state(session) if isinstance(session, str) and session else None
    transcript = hook_input.get("transcript_path")
    agents = isinstance(transcript, str) and bool(transcript) and background_agents(transcript)
    idle = (hook_input.get("stop_hook_active") is True and isinstance(transcript, str) and bool(transcript)
            and idle_since_block(backwards(Path(transcript))))
    answer = decision(hook_input, state, tool_shells(), agents, idle)
    if answer is not None:
        print(json.dumps(answer))


if __name__ == "__main__":
    main()

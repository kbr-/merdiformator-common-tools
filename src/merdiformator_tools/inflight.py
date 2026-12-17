"""The tasks of a Claude Code session still in flight, and the session's declarations of having
nothing to do meanwhile.

A task in flight is seen four ways, each giving its id:

- ``daemon:<id>``: Claude Code's own state of a session run by its daemon (``claude attach``,
  ``--bg``), ``~/.claude/jobs/<first 8 characters of the session id>/state.json``, which lists every
  task in flight (monitors, background commands, agents) under ``inFlight`` and ``fan``.
- ``shell:<pid>``: a process of the session's tools: Claude Code runs each Bash command and each
  Monitor in a shell that sources one of its ``shell-snapshots`` and carries
  ``CLAUDE_CODE_SESSION_ID``. Such a shell among the descendants of the Claude Code process, other
  than the asker's own ancestors, is a tool of the session still running.
- ``agent:<id>``: a background agent, seen from its files: ``subagents/agent-<id>.meta.json``
  beside the transcript asks for the background and is not marked ``finished``, it was written
  since the Claude Code process started, and no end of it (a task notification with a status, or
  TaskStop) is written down at or after its own last message.
- ``mcp:<id>``: an MCP call moved to the background, noted in ``<state>/mcp/<session>.jsonl`` by the
  hook that saw it moved (``hooks/moved_to_background.py``) since the Claude Code process started,
  with no end of it in the transcript since. The transcript is read from its end, no further back
  than the note; an end found is noted too, and not looked for again.

A declaration says, for one set of tasks in flight, that the session has nothing to do while they
run, with a certificate that ``merdiformator_tools.certificate`` has checked. It is appended to ``<state>/idle/<session>.jsonl`` (``<state>`` is
``$MERDIFORMATOR_STATE`` or ``~/.local/state/merdiformator``), never changed, so each one can be
checked afterwards. It lets one stop through, and only while the set of tasks in flight is the one it
names and nothing has happened since; that stop spends it, which is appended too, so the next stop
needs a declaration of its own.

Only the descendants of the Claude Code process are looked at, not the whole machine.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import NoReturn

from merdiformator_tools.certificate import PROGRAM, QUESTIONS, WAITS, Refusal, Seen, check, dirty, look, parse, when
from merdiformator_tools.defects import Inconsistent, add, default_paths
from merdiformator_tools.receipts import STATE, passed
from merdiformator_tools.transcript import backwards

MESSAGE = ("Zgodnie z zasadami z agents.md, jesli masz rownolegle prace do wykonania, wykonujesz ja w tym "
           "momencie, mordo.")
RECORD = ("Jeśli stop hook miał rację, zanotuj to w dzienniczku: `uv run --project ~/dev/merdiformator-common-tools "
          "merdiformator-defects add --reasoning --repo REPO TEXT`.")
DECLARE = "uv run --project ~/dev/merdiformator-common-tools merdiformator-idle"
USAGE = (f"`{DECLARE} {' '.join(f'{q}=…' for q in QUESTIONS)}`, osobnym wywołaniem; każda odpowiedź to `done`, `none` "
         f"(nie dotyczy) albo, dla {', '.join(WAITS)}, id zadania w locie, na które to czeka.")
SNAPSHOT = "/shell-snapshots/snapshot-"
JOBS = Path.home() / ".claude" / "jobs"

# A process as the hook sees it: its pid, its command line, and the session id in its environment.
Shell = tuple[int, str, str | None]


def tool_shell_tasks(session: str, shells: Iterable[Shell]) -> set[str]:
    """``shell:<pid>`` for each tool shell of ``session`` still running."""
    if not session:
        return set()
    return {f"shell:{pid}" for pid, cmdline, owner in shells if SNAPSHOT in cmdline and owner == session}


def daemon_tasks(session: str, state: object) -> set[str]:
    """``daemon:<id>`` for each task a daemon session's ``state.json`` (parsed) shows in flight."""
    if not session or not isinstance(state, dict) or state.get("sessionId") != session:
        return set()
    in_flight = state.get("inFlight")
    count = in_flight.get("tasks") if isinstance(in_flight, dict) else None
    if not isinstance(count, int) or count <= 0:
        return set()
    fan = state.get("fan")
    ids = {f"daemon:{t['id']}" for t in fan if isinstance(t, dict) and t.get("kind") != "todo"
           and isinstance(t.get("id"), str)} if isinstance(fan, list) else set()
    return ids or {f"daemon:{count} in flight"}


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
                        rb"|Successfully stopped task: " + task + rb"\b"
                        rb"|Task " + task + rb" \([^)]*\) is stopped", re.S)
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


def agent_in_flight(last: str, end_times: Iterable[str]) -> bool:
    """An agent is in flight unless an end of it is written down at or after its last message:
    an agent resumed after an end (SendMessage) writes messages after it, and counts again."""
    return not any(end >= last for end in end_times)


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
        yield pid, cmdline, owner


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


def background_agents(transcript_path: str) -> set[str]:
    """``agent:<id>`` for each background agent of the session with this transcript in flight."""
    transcript = Path(transcript_path)
    subagents = transcript.with_suffix("") / "subagents"
    claude = claude_ancestor(os.getpid())
    candidates = candidate_agents(subagents, started(claude) if claude is not None else None)
    if not candidates:
        return set()
    # An agent's end is written into the transcript of whoever started it: the session or an agent.
    records = (line for path in [transcript, *subagents.glob("agent-*.jsonl")] for line in forwards(path))
    latest = latest_ends(candidates, records)
    return {f"agent:{agent}" for agent in candidates
            if agent_in_flight(last_turn(forwards(subagents / f"agent-{agent}.jsonl")),
                               [latest[agent]] if agent in latest else [])}


def tool_shells() -> Iterable[Shell]:
    """The descendants of the Claude Code process running the hook, but the hook's own ancestors."""
    me = os.getpid()
    claude = claude_ancestor(me)
    if claude is None:
        return ()
    mine = set(ancestors(me)) | {me}
    return shells_of(pid for pid in descendants(claude) if pid not in mine)


def mcp_notes(session: str, state: Path) -> Path:
    return state / "mcp" / f"{session}.jsonl"


def note_mcp_task(session: str, task: str, state: Path = STATE) -> None:
    """Append that an MCP call of ``session`` went on in the background as ``task``."""
    append(mcp_notes(session, state), {"task": task})


def mcp_tasks(session: str, records: Iterable[bytes], since: float | None, state: Path = STATE) -> set[str]:
    """``mcp:<id>`` for each MCP task noted at or after ``since`` (any, if None) and not ended, from
    the transcript's ``records``, the last first."""
    noted: dict[str, float] = {}
    for line in forwards(mcp_notes(session, state)):
        note = json.loads(line)
        if "ended" in note:
            noted.pop(note["ended"], None)
        elif since is None or when(note, "at") >= since:
            noted[note["task"]] = when(note, "at")
    if not noted:
        return set()
    earliest = min(noted.values())
    for line in records:
        for task in list(noted):
            if end_time(task, line) is not None:
                del noted[task]
                append(mcp_notes(session, state), {"ended": task})
        at = timestamp(line)
        if not noted or (at is not None and datetime.fromisoformat(at).timestamp() < earliest):
            break
    return {f"mcp:{task}" for task in noted}


def tasks_in_flight(session: str, transcript: str | None) -> frozenset[str]:
    """Every task of ``session`` in flight, by its id."""
    tasks = daemon_tasks(session, job_state(session)) | tool_shell_tasks(session, tool_shells())
    if transcript:
        claude = claude_ancestor(os.getpid())
        tasks |= background_agents(transcript) | mcp_tasks(session, backwards(Path(transcript)),
                                                           started(claude) if claude is not None else None)
    return frozenset(tasks)


def declarations(session: str, state: Path = STATE) -> Path:
    return state / "idle" / f"{session}.jsonl"


@dataclass(frozen=True)
class Declaration:
    tasks: frozenset[str]
    call: str  # the id of the call that made it


def append(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as log:
        log.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), **record}, ensure_ascii=False) + "\n")


def declare(session: str, declaration: Declaration, answers: dict[str, str], state: Path = STATE) -> None:
    """Append a declaration: nothing to do while exactly its tasks are in flight, with its certificate."""
    append(declarations(session, state), {"tasks": sorted(declaration.tasks), "call": declaration.call, "answers": answers})


def spend(session: str, state: Path = STATE) -> None:
    """Append that the session's last declaration has let its one stop through."""
    append(declarations(session, state), {"spent": True})


def declared(session: str, state: Path = STATE) -> Declaration | None:
    """The session's last declaration, or None if it made none or a stop has spent it."""
    last = None
    for line in forwards(declarations(session, state)):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        if isinstance(record.get("tasks"), list) and isinstance(record.get("call"), str):
            last = Declaration(frozenset(str(t) for t in record["tasks"]), record["call"])
        elif record.get("spent") is True:
            last = None
    return last


def command_of(cmdline: str) -> str:
    """The command a tool shell runs, out of the line Claude Code wraps it in."""
    return " ".join(cmdline.partition("&& eval ")[2].rpartition("&& pwd -P")[0].replace("'\"'\"'", "'").split())


def listing(tasks: frozenset[str]) -> str:
    """The tasks in flight, a line each, a shell with its command."""
    commands = {f"shell:{pid}": command_of(cmdline) for pid, cmdline, _ in
                shells_of(int(t.partition(":")[2]) for t in tasks if t.startswith("shell:"))}
    return "\n".join(f"  {t}  {commands.get(t, '')[:120]}".rstrip() for t in sorted(tasks))


def decision(tasks: frozenset[str], declaration: Declaration | None, overtaken: bool = False) -> dict[str, str] | None:
    """Block every stop while tasks are in flight, unless the session declared, for exactly these
    tasks, that it has nothing to do, and nothing has happened since (``overtaken``)."""
    if not tasks or (declaration is not None and declaration.tasks == tasks and not overtaken):
        return None
    void = " Twoja deklaracja jest nieważna: po niej skończyło się zadanie albo poszło inne wywołanie." if overtaken else ""
    return {"decision": "block",
            "reason": f"{MESSAGE}{void} {RECORD} Jeśli naprawdę nie masz nic do zrobienia równolegle, powiedz to formalnie: "
                      f"{USAGE} Deklaracja przepuszcza jeden stop. Zadania w locie:\n{listing(tasks)}"}


def transcript_of(session: str) -> str | None:
    found = sorted((Path.home() / ".claude" / "projects").glob(f"*/{session}.jsonl"))
    return str(found[0]) if found else None


def wait_for(word: bytes, path: Path, start: int) -> int:
    """Wait for a whole line with ``word`` after byte ``start`` of the file, reading only what comes
    after it, and the line it may stand in the middle of; where that line ends."""
    with path.open("rb") as f:
        while start > 0:
            f.seek(start - 1)
            if f.read(1) == b"\n":
                break
            start -= 1
        while True:
            f.seek(start)
            line = f.readline()
            if not line.endswith(b"\n"):
                time.sleep(0.1)
            elif word in line:
                return f.tell()
            else:
                start = f.tell()


def seen_by(transcript: str, named: Iterable[str], files: Iterable[str]) -> Seen:
    """``look``, once the declaring call is in the transcript, which may take it seconds."""
    path = Path(transcript)
    end = path.stat().st_size
    while (seen := look(backwards(path), named, files)) is None:
        end = wait_for(PROGRAM.encode(), path, end)
    return seen


def refuse(refusals: list[Refusal], tasks: frozenset[str]) -> NoReturn:
    """Say each error, record those that are defects, and end."""
    lines = []
    for r in refusals:
        line = f"SPIERDALAJ. {r.name}: {r.todo}."
        if r.defect is not None:
            try:
                line += f" Zapisane jako {add(default_paths(), 'merdiformator-common-tools', r.defect, reasoning=True)}."
            except (Inconsistent, ValueError, OSError) as error:
                line += f" Nie dało się zapisać defektu: {error}."
        lines.append(line)
    sys.exit("\n".join([*lines, "Zadania w locie:", listing(tasks)]))


def main_idle() -> None:
    """merdiformator-idle QUESTION=ANSWER...: declare, for the next stop only, that this session has
    nothing to do while its current tasks run."""
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    transcript = transcript_of(session) if session else None
    if transcript is None:
        sys.exit("merdiformator-idle: run it from a Claude Code session (no session id, or no transcript)")
    tasks = tasks_in_flight(session, transcript)
    if not tasks:
        print("nothing in flight: no declaration needed")
        return
    answers = parse(sys.argv[1:])
    if answers is None:
        refuse([Refusal("To nie jest certyfikat", USAGE.rstrip("."))], tasks)
    uncommitted = dirty(Path.cwd())
    seen = seen_by(transcript, answers.values(), uncommitted)
    refusals = check(answers, tasks, seen, uncommitted, passed(Path.cwd()))
    if refusals:
        refuse(refusals, tasks)
    declare(session, Declaration(tasks, seen.call), answers)
    print(f"declared for:\n{listing(tasks)}")

"""Stop hook: while a background task of this session is still in flight, keep working.

A task in flight is seen two ways, either one enough:

- Claude Code's own state of a session run by its daemon (``claude attach``, ``--bg``):
  ``~/.claude/jobs/<first 8 characters of the session id>/state.json`` counts every task in flight,
  of any kind (monitors, background commands, agents), under ``inFlight.tasks``.
- The processes of the session's tools: Claude Code runs each Bash command and each Monitor in a
  shell that sources one of its ``shell-snapshots`` and carries ``CLAUDE_CODE_SESSION_ID``. Such a
  shell among the descendants of the Claude Code process running the hook, other than the hook's own
  ancestors, is a tool of this session still running: at a stop no foreground tool is left, so it
  is a background one. Where it writes its output does not matter.

The stop is blocked once with the rule from AGENTS.md; a stop that comes after that block
(``stop_hook_active``) goes through, so a session with nothing left to do in parallel is not held
in a loop until its runs end.

Only the descendants of the Claude Code process running the hook are looked at, not the whole
machine: Theta(c) for its c descendants.
"""

from collections.abc import Iterable
import json
import os
from pathlib import Path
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


def decision(hook_input: dict[str, object], job_state: object, shells: Iterable[Shell]) -> dict[str, str] | None:
    """The hook's answer: a block with MESSAGE, or None to let the stop through."""
    if hook_input.get("stop_hook_active") is True:
        return None
    session = hook_input.get("session_id")
    if not isinstance(session, str):
        return None
    if not tasks_in_flight(session, job_state) and not any_tool_shell(session, shells):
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
    answer = decision(hook_input, state, tool_shells())
    if answer is not None:
        print(json.dumps(answer))


if __name__ == "__main__":
    main()

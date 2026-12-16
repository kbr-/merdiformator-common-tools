"""Stop hook: while a background shell or monitor of this session is still running, keep working.

Claude Code writes each background task's output to ``.../<session_id>/tasks/<id>.output``, and the
task's processes hold that file open while they run. When some process holds one of this
session's task files open, the stop is blocked once with the rule from AGENTS.md; a stop that
comes after that block (``stop_hook_active``) goes through, so a session with nothing left to do in
parallel is not held in a loop until its runs end.

Only the Claude Code process running the hook and its descendants are looked at (the session's
shells are its children), stopping at the first task file found: Theta(c + f) for c descendants
and their f open files, not the whole machine.
"""

from collections.abc import Iterable
import json
import os
from pathlib import Path
import sys

MESSAGE = ("Zgodnie z zasadami z agents.md, jesli masz rownolegle prace do wykonania, wykonujesz ja w tym "
           "momencie, mordo.")


def any_running(session_id: str, open_files: Iterable[str]) -> bool:
    marker = f"/{session_id}/tasks/"
    return bool(session_id) and any(marker in path and path.endswith(".output") for path in open_files)


def decision(hook_input: dict[str, object], open_files: Iterable[str]) -> dict[str, str] | None:
    """The hook's answer: a block with MESSAGE, or None to let the stop through."""
    if hook_input.get("stop_hook_active") is True:
        return None
    session = hook_input.get("session_id")
    if not isinstance(session, str) or not any_running(session, open_files):
        return None
    return {"decision": "block", "reason": MESSAGE}


def files_of(pids: Iterable[int]) -> Iterable[str]:
    """Targets of the open file descriptors of ``pids`` (unreadable ones skipped)."""
    for pid in pids:
        try:
            for fd in Path(f"/proc/{pid}/fd").iterdir():
                yield os.readlink(fd)
        except OSError:
            continue


def parent(pid: int) -> int | None:
    try:
        # The command name, in parentheses, may hold spaces: the fields after its ")" are fixed.
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        return None


def claude_ancestor(pid: int) -> int | None:
    """The nearest ancestor of ``pid`` running Claude Code (its binary under ``.../claude/...``)."""
    current = parent(pid)
    while current is not None and current > 1:
        try:
            if "/claude/" in os.readlink(f"/proc/{current}/exe"):
                return current
        except OSError:
            pass
        current = parent(current)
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


def open_files() -> Iterable[str]:
    """Open files of the descendants of the Claude Code process running the hook."""
    claude = claude_ancestor(os.getpid())
    return files_of(descendants(claude)) if claude is not None else ()


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    answer = decision(hook_input if isinstance(hook_input, dict) else {}, open_files())
    if answer is not None:
        print(json.dumps(answer))


if __name__ == "__main__":
    main()

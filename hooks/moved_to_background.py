"""PostToolUse hook: when a Bash command or an MCP call is moved to the background without being asked
to run there, give the model MESSAGE.

With ``CLAUDE_CODE_AUTO_BACKGROUND_TIMEOUT_MS`` set (set in ``~/.claude/settings.json``, which runs this hook), Claude Code
moves a foreground command that runs longer than that to the background, as Ctrl+B does by hand,
and the tool call returns at once. Its ``tool_response`` then carries ``backgroundTaskId``; a
command started with ``run_in_background`` carries it too, but its ``tool_input`` says so, and the
model already knows it chose the background, so it gets nothing.

With ``CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS`` set, the same happens to MCP calls; the result says so in
words. Such a task leaves no process of its own to find, so the hook notes it for the stop hook
(``merdiformator_tools.inflight``), unless a subagent made the call: its tasks are its own.
"""

import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.defects import current, default_paths  # noqa: E402
from merdiformator_tools.impairment import asks, instruction  # noqa: E402
from merdiformator_tools.inflight import note_mcp_task  # noqa: E402
from merdiformator_tools.transcript import strings  # noqa: E402

MESSAGE = "Jesteś upośledzony?"
MCP_MOVED = re.compile(r'MCP tool ".*" is still running after .*\. It was moved to the background as task (\w+)')


def mcp_task(hook_input: dict[str, object]) -> str | None:
    """The id of the background task an MCP call was moved to, or None."""
    if not str(hook_input.get("tool_name")).startswith("mcp__"):
        return None
    found = (MCP_MOVED.match(text) for text in strings(hook_input.get("tool_response")))
    return next((m.group(1) for m in found if m), None)


def answer(hook_input: dict[str, object]) -> dict[str, dict[str, str]] | None:
    """The hook's output: MESSAGE as additional context, or None when there is nothing to say."""
    said: dict[str, dict[str, str]] = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": MESSAGE}}
    if mcp_task(hook_input) is not None:
        return said
    tool_input = hook_input.get("tool_input")
    response = hook_input.get("tool_response")
    if hook_input.get("tool_name") != "Bash" or not isinstance(response, dict):
        return None
    if isinstance(tool_input, dict) and tool_input.get("run_in_background") is True:
        return None
    if not response.get("backgroundTaskId"):
        return None
    return said


def with_answer(output: dict[str, dict[str, str]]) -> dict[str, object]:
    """MESSAGE asks "Jesteś upośledzony?": the answer's instruction from the rework model goes with it."""
    context = output["hookSpecificOutput"]["additionalContext"]
    if not asks(context, by_a_hook=True):
        return dict(output)
    try:
        counters = current(default_paths())
    except (OSError, ValueError, KeyError):
        return dict(output)
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "additionalContext": f"{context} {instruction(counters)}"}}


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    if not isinstance(hook_input, dict):
        return
    task, session = mcp_task(hook_input), hook_input.get("session_id")
    if task is not None and isinstance(session, str) and not hook_input.get("agent_id"):
        note_mcp_task(session, task)
    output = answer(hook_input)
    if output is not None:
        print(json.dumps(with_answer(output), ensure_ascii=False))


if __name__ == "__main__":
    main()

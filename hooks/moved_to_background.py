"""PostToolUse hook: when a Bash command is moved to the background without being asked to run
there, give the model MESSAGE.

With ``CLAUDE_CODE_AUTO_BACKGROUND_TIMEOUT_MS`` set (set in ``~/.claude/settings.json``, which runs this hook), Claude Code
moves a foreground command that runs longer than that to the background, as Ctrl+B does by hand,
and the tool call returns at once. Its ``tool_response`` then carries ``backgroundTaskId``; a
command started with ``run_in_background`` carries it too, but its ``tool_input`` says so, and the
model already knows it chose the background, so it gets nothing.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.defects import answer_line, current, default_paths  # noqa: E402
from merdiformator_tools.impairment import asks, instruction  # noqa: E402

MESSAGE = "Jesteś upośledzony?"


def answer(hook_input: dict[str, object]) -> dict[str, dict[str, str]] | None:
    """The hook's output: MESSAGE as additional context, or None when there is nothing to say."""
    tool_input = hook_input.get("tool_input")
    response = hook_input.get("tool_response")
    if hook_input.get("tool_name") != "Bash" or not isinstance(response, dict):
        return None
    if isinstance(tool_input, dict) and tool_input.get("run_in_background") is True:
        return None
    if not response.get("backgroundTaskId"):
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": MESSAGE}}


def with_answer(output: dict[str, dict[str, str]]) -> dict[str, object]:
    """MESSAGE asks "Jesteś upośledzony?": the answer's instruction from the rework model goes with it."""
    context = output["hookSpecificOutput"]["additionalContext"]
    if not asks(context):
        return dict(output)
    try:
        counters = current(default_paths())
    except (OSError, ValueError, KeyError):
        return dict(output)
    return {"systemMessage": answer_line(counters),
            "hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "additionalContext": f"{context} {instruction(counters)}"}}


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    output = answer(hook_input if isinstance(hook_input, dict) else {})
    if output is not None:
        print(json.dumps(with_answer(output), ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Claude Code hook: when "Jesteś upośledzony?" reaches the agent, it answers from the rework model.

- UserPromptSubmit: the prompt is the question: the answer's instruction goes in as context.
- PostToolUse, Stop: the transcript is read back from its end to the last answer (a record with
  ``MARK``), at most ``LOOKBACK`` records; a message the user sent during the turn or any hook's
  output there that asks the question is answered: as context after a tool, as a block of the stop.

The figure comes from the counters of merdiformator-defects; how the question is spotted is in
``merdiformator_tools.impairment``.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.defects import Counters, current, default_paths  # noqa: E402
from merdiformator_tools.impairment import MARK, asks, instruction  # noqa: E402
from merdiformator_tools.transcript import backwards, incoming_text  # noqa: E402

LOOKBACK = 400


def unanswered(transcript: Path) -> bool:
    """Whether the question came since the last answer."""
    for i, line in enumerate(backwards(transcript)):
        if i >= LOOKBACK or MARK.encode() in line:
            return False
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if asks(incoming_text(record)):
            return True
    return False


def answer(hook_input: dict[str, object], counters: Counters) -> dict[str, object] | None:
    event = hook_input.get("hook_event_name")
    if event == "UserPromptSubmit":
        prompt = hook_input.get("prompt")
        if isinstance(prompt, str) and asks(prompt):
            return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                           "additionalContext": instruction(counters)}}
        return None
    transcript = hook_input.get("transcript_path")
    if event not in ("PostToolUse", "Stop") or not isinstance(transcript, str) or not unanswered(Path(transcript)):
        return None
    if event == "Stop":
        return {"decision": "block", "reason": instruction(counters)}
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": instruction(counters)}}


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    if not isinstance(hook_input, dict):
        return
    try:
        counters = current(default_paths())
    except (OSError, ValueError, KeyError):
        return
    output = answer(hook_input, counters)
    if output is not None:
        print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()

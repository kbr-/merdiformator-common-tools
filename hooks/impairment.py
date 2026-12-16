"""Claude Code hook: when "Jesteś upośledzony?" reaches the agent, the answer from the rework model reaches the user.

What code can guarantee (docs/guarantees.md) is done by code: every output of this hook carries the
sentence "Mam X% pewności, że jestem upośledzony." as a ``systemMessage``, which Claude Code shows
the user whatever the model does. The model is also told to say it, and the stop is checked after:

- UserPromptSubmit: the prompt is the question: the instruction goes in as context.
- PostToolUse: the transcript is read back from its end (at most ``LOOKBACK`` records, and never
  past an answer the agent already gave); a question there from the user during the turn or from
  any hook, not yet followed by this hook's instruction, gets it.
- Stop: a question not followed by the agent saying the sentence blocks the stop, once per
  question, so that a model which refuses does not hold the session in a loop. The final message
  is taken from ``last_assistant_message``: the transcript may not hold it yet when the hook runs.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.defects import Counters, answer_line, current, default_paths  # noqa: E402
from merdiformator_tools.impairment import MARK, answered, asks, instruction  # noqa: E402
from merdiformator_tools.transcript import backwards, incoming_text  # noqa: E402

LOOKBACK = 400


def said(record: dict[str, object]) -> bool:
    """Whether a record is the session's own message saying the answer."""
    if record.get("type") != "assistant" or record.get("isSidechain") is True:
        return False
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return False
    return any(isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
               and answered(b["text"]) for b in content)


def pending(transcript: Path) -> tuple[bool, bool, bool]:
    """(a question is pending, this hook's instruction came after it, this hook blocked a stop after it)."""
    told = blocked = False
    for i, line in enumerate(backwards(transcript)):
        if i >= LOOKBACK:
            break
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        if said(record):
            return False, told, blocked
        if MARK.encode() in line:
            attachment = record.get("attachment")
            if isinstance(attachment, dict) and attachment.get("type") == "hook_blocking_error":
                blocked = True
            else:
                told = True
            continue
        if asks(incoming_text(record)):
            return True, told, blocked
    return False, told, blocked


def answer(hook_input: dict[str, object], counters: Counters) -> dict[str, object] | None:
    event = hook_input.get("hook_event_name")
    shown = answer_line(counters)
    if event == "UserPromptSubmit":
        prompt = hook_input.get("prompt")
        if isinstance(prompt, str) and asks(prompt):
            return {"systemMessage": shown, "hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                                   "additionalContext": instruction(counters)}}
        return None
    transcript = hook_input.get("transcript_path")
    if event not in ("PostToolUse", "Stop") or not isinstance(transcript, str):
        return None
    if event == "Stop":
        last = hook_input.get("last_assistant_message")
        if isinstance(last, str) and answered(last):
            return None  # the final message says it; the transcript may not hold it yet
    question, told, blocked = pending(Path(transcript))
    if event == "PostToolUse" and question and not told:
        return {"systemMessage": shown, "hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                               "additionalContext": instruction(counters)}}
    if event == "Stop" and question and not blocked:
        return {"systemMessage": shown, "decision": "block", "reason": instruction(counters)}
    return None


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

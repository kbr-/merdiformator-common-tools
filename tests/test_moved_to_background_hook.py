"""The PostToolUse hook that tells the model when its command was moved to the background."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
from types import ModuleType

from hypothesis import given, strategies as st

from merdiformator_tools.defects import Paths, answer_line, current, init
from merdiformator_tools.impairment import instruction

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "moved_to_background.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("moved_to_background", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hook = load()
EXPECTED = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": hook.MESSAGE}}

# The tool_response Claude Code 2.1.349 gave for a command moved at a 5 s limit.
MOVED: dict[str, object] = {
    "stdout": "", "stderr": "", "interrupted": False, "isImage": False, "noOutputExpected": False,
    "backgroundTaskId": "b2gbmbeuz", "backgroundOutputPath": "/tmp/x/tasks/b2gbmbeuz.output",
    "timedOutAfterMs": 5000, "mainAgentCapApplied": True,
}
FINISHED: dict[str, object] = {"stdout": "done\n", "stderr": "", "interrupted": False, "isImage": False}


def event(tool: str, tool_input: dict[str, object], response: dict[str, object]) -> dict[str, object]:
    return {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": tool_input,
            "tool_response": response}


@given(st.sampled_from([None, False, True]), st.booleans(), st.sampled_from(["Bash", "Read", "Monitor"]))
def test_speaks_exactly_when_bash_was_moved_without_asking(asked: bool | None, moved: bool, tool: str) -> None:
    tool_input: dict[str, object] = {"command": "sleep 30"}
    if asked is not None:
        tool_input["run_in_background"] = asked
    response = dict(MOVED) if moved else dict(FINISHED)
    if asked is True and moved:
        response.pop("timedOutAfterMs")
    expected = EXPECTED if (tool == "Bash" and moved and asked is not True) else None
    assert hook.answer(event(tool, tool_input, response)) == expected


def test_moved_by_hand_without_a_timeout_also_counts() -> None:
    response = {k: v for k, v in MOVED.items() if k not in ("timedOutAfterMs", "mainAgentCapApplied")}
    assert hook.answer(event("Bash", {"command": "sleep 30"}, response)) == EXPECTED


def test_run_as_claude_code_runs_it(tmp_path: Path) -> None:
    def run(stdin: str) -> str:
        return subprocess.run(["python3", "-I", str(HOOK)], input=stdin, capture_output=True, text=True,
                              check=True, env=dict(os.environ, MERDIFORMATOR_TOOLS_ROOT=str(tmp_path))).stdout

    moved = json.dumps(event("Bash", {"command": "sleep 30"}, MOVED))
    assert json.loads(run(moved)) == EXPECTED  # no counters: the message alone
    assert run(json.dumps(event("Bash", {"command": "true"}, FINISHED))) == ""
    assert run("") == ""
    paths = Paths(tmp_path)
    paths.log.parent.mkdir(parents=True)
    paths.log.write_text("# Defects log\n")
    init(paths, 15, 8, "a tally")
    out = json.loads(run(moved))
    assert out["hookSpecificOutput"]["additionalContext"] == f"{hook.MESSAGE} {instruction(current(paths))}"
    assert out["systemMessage"] == answer_line(current(paths))  # shown to the user by code

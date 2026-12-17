"""Claude Code Stop hook: puts the round marked on the last line of the agent's message on record, commits
it and pushes it (``merdiformator_tools.refusals``). It says nothing to the agent; a round that could
not be recorded or pushed is shown to the user."""

import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.defects import default_paths  # noqa: E402
from merdiformator_tools.refusals import add_round, marked_round  # noqa: E402


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    message = hook_input.get("last_assistant_message") if isinstance(hook_input, dict) else None
    marked = marked_round(message) if isinstance(message, str) else None
    if marked is None:
        return
    try:
        add_round(default_paths().root, *marked)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({"systemMessage": f"Runda niezapisana albo niewypchnięta: {error}"}, ensure_ascii=False))


if __name__ == "__main__":
    main()

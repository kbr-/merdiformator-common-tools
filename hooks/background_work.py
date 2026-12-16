"""Claude Code Stop hook: while a task of this session is in flight, every stop is blocked, unless the
session declared, through merdiformator-idle, that it has nothing to do while exactly these tasks
run. A declaration lets one stop through. How tasks are seen and declarations kept: ``merdiformator_tools.inflight``.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.inflight import declared, decision, spend, tasks_in_flight  # noqa: E402


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    if not isinstance(hook_input, dict):
        return
    session = hook_input.get("session_id")
    if not isinstance(session, str) or not session:
        return
    transcript = hook_input.get("transcript_path")
    tasks = tasks_in_flight(session, transcript if isinstance(transcript, str) else None)
    answer = decision(tasks, declared(session))
    if answer is not None:
        print(json.dumps(answer, ensure_ascii=False))
    elif tasks:
        spend(session)


if __name__ == "__main__":
    main()

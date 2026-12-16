"""Claude Code Stop hook: while a task of this session is in flight, every stop is blocked, unless the
session declared, through merdiformator-idle, that it has nothing to do while exactly these tasks
run. A declaration lets one stop through, and none once a task has ended or another call was made
after it. How tasks are seen and declarations kept: ``merdiformator_tools.inflight``.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.certificate import overtaken  # noqa: E402
from merdiformator_tools.inflight import declared, decision, spend, tasks_in_flight  # noqa: E402
from merdiformator_tools.transcript import backwards  # noqa: E402


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    if not isinstance(hook_input, dict):
        return
    session = hook_input.get("session_id")
    if not isinstance(session, str) or not session:
        return
    given = hook_input.get("transcript_path")
    transcript = given if isinstance(given, str) else None
    tasks = tasks_in_flight(session, transcript)
    declaration = declared(session) if tasks else None
    late = declaration is not None and (transcript is None
                                        or overtaken(backwards(Path(transcript)), declaration.call))
    answer = decision(tasks, declaration, late)
    if answer is not None:
        print(json.dumps(answer, ensure_ascii=False))
    elif tasks:
        spend(session)


if __name__ == "__main__":
    main()

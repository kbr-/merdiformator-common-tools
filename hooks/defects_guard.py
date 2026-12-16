"""Claude Code hook: the defects log and its counters change only through merdiformator-defects.

- PreToolUse: a call that would change them around the CLI (``merdiformator_tools.guard``) is
  denied, recorded as a defect of reasoning through the CLI, and the agent is sent to the CLI.
- PostToolUse: the log, the ledger and the counters must agree (``merdiformator-defects check``);
  when they do not, something changed them around the CLI, and the agent is told to restore them
  from git and record the defect through the CLI.

Both messages ask "Jesteś upośledzony?", so they carry the answer's instruction too.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.defects import Inconsistent, add, current, default_paths, problems  # noqa: E402
from merdiformator_tools.guard import violation  # noqa: E402
from merdiformator_tools.impairment import instruction  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLI = f"uv run --project {ROOT} merdiformator-defects"
SCOLD = "SPIERDALAJ. Jesteś upośledzony? Kolejny defekt BTW."


def denial(what: str, recorded: str) -> str:
    return (f"{SCOLD} Dziennik defektów i jego liczniki zmienia tylko CLI: `{CLI} add --repo REPO "
            f"[--reasoning] [--fixed NOTE] TEXT`, `{CLI} fix ID NOTE`, `{CLI} deliver TEXT`. "
            f"Zablokowane: {what}. {recorded}")


def main() -> None:
    hook_input = json.loads(sys.stdin.read() or "{}")
    if not isinstance(hook_input, dict):
        return
    paths = default_paths()
    event = hook_input.get("hook_event_name")
    if event == "PreToolUse":
        tool = hook_input.get("tool_name")
        tool_input = hook_input.get("tool_input")
        if not isinstance(tool, str) or not isinstance(tool_input, dict):
            return
        what = violation(tool, tool_input, paths)
        if what is None:
            return
        try:
            ident = add(paths, "merdiformator-common-tools",
                        f"Tried to change the defects log or its counters around merdiformator-defects: {what}",
                        reasoning=True, fixed="denied by the defects guard hook before it ran")
            recorded = f"Zapisane jako {ident}."
        except (Inconsistent, ValueError, OSError) as error:
            recorded = f"Nie dało się zapisać defektu: {error}."
        reason = denial(what, recorded)
        try:
            reason += " " + instruction(current(paths))
        except (OSError, ValueError, KeyError):
            pass
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}, ensure_ascii=False))
    elif event == "PostToolUse":
        found = problems(paths)
        if not found:
            return
        files = " ".join(str(p.relative_to(paths.root)) for p in paths.protected())
        message = (f"{SCOLD} Dziennik defektów albo liczniki zmieniono z pominięciem CLI: {'; '.join(found)}. "
                   f"Przywróć je: `git -C {paths.root} checkout -- {files}`, potem zapisz ten defekt przez "
                   f"`{CLI} add --repo REPO --reasoning TEXT`.")
        try:
            message += " " + instruction(current(paths))
        except (OSError, ValueError, KeyError):
            pass
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()

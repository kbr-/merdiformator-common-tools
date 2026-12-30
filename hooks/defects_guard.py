"""Claude Code hook: the defects log and its counters change only through merdiformator-defects.

- PreToolUse: a file tool that would change them (``merdiformator_tools.guard``) is denied, recorded
  as a defect of reasoning through the CLI, and the agent is sent to the CLI.
- PostToolUse: the log, the ledger and the counters must agree (``merdiformator-defects check``);
  when they do not, something replaced them around the CLI (into them nothing can write: they are
  read-only), and the agent is told what disagrees. While the CLI is writing the guard leaves at once:
  a change around the CLI stays, and is found after the next call.

Both messages ask "Jesteś upośledzony?", so they carry the answer's instruction too.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merdiformator_tools.defects import README_LAGS, Inconsistent, add, current, default_paths, locked, problems  # noqa: E402
from merdiformator_tools.guard import violation  # noqa: E402
from merdiformator_tools.impairment import instruction  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLI = f"uv run --project {ROOT} merdiformator-defects"
SCOLD = "SPIERDALAJ. Jesteś upośledzony? Kolejny defekt BTW."


def denial(what: str, recorded: str) -> str:
    return (f"{SCOLD} Dziennik defektów i jego liczniki zmienia tylko CLI: `{CLI} add --repo REPO "
            f"[--reasoning] [--fixed NOTE] TEXT`, `{CLI} fix ID NOTE`, `{CLI} deliver TEXT`, "
            f"`{CLI} undeliver SELECTOR NOTE`. "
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
        output: dict[str, object] = {}
        try:
            counters = current(paths)
            reason += " " + instruction(counters)
        except (OSError, ValueError, KeyError):
            pass
        output["hookSpecificOutput"] = {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                        "permissionDecisionReason": reason}
        print(json.dumps(output, ensure_ascii=False))
    elif event == "PostToolUse":
        try:
            with locked(paths, exclusive=False, wait=False):
                found = problems(paths)
        except BlockingIOError:
            return  # the CLI is writing; a change around it stays, and is found after the next call
        if not found:
            return
        if found == [README_LAGS]:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext":
                  f"The README's generated blocks lag the counters: `{CLI} render`."}}, ensure_ascii=False))
            return
        message = (f"{SCOLD} Dziennik defektów albo liczniki zmieniono z pominięciem CLI: {'; '.join(found)}. "
                   f"Zobacz, co się zmieniło: `git -C {paths.root} diff`.")
        after: dict[str, object] = {}
        try:
            counters = current(paths)
            message += " " + instruction(counters)
        except (OSError, ValueError, KeyError):
            pass
        after["hookSpecificOutput"] = {"hookEventName": "PostToolUse", "additionalContext": message}
        print(json.dumps(after, ensure_ascii=False))


if __name__ == "__main__":
    main()

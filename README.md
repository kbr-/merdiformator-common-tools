# merdiformator-common-tools

Tools shared by all projects.

## Hooks

- `hooks/moved_to_background.py`: a Claude Code `PostToolUse` hook. When a Bash command is moved to
  the background without being asked to run there (after `CLAUDE_CODE_AUTO_BACKGROUND_TIMEOUT_MS`,
  or by Ctrl+B), it gives the model its own message. `~/.claude/settings.json` runs it from this
  checkout and sets the limit:

  ```json
  "env": { "CLAUDE_CODE_AUTO_BACKGROUND_TIMEOUT_MS": "5000" },
  "hooks": { "PostToolUse": [ { "matcher": "Bash", "hooks": [ { "type": "command",
    "command": "python3 -I \"$HOME\"/dev/merdiformator-common-tools/hooks/moved_to_background.py",
    "timeout": 10 } ] } ] }
  ```

- `hooks/background_work.py`: a Claude Code `Stop` hook. While a background task of the session
  still runs, it blocks the stop once, with a reminder to do the parallel work now; a stop right
  after that goes through. `~/.claude/settings.json` runs it from this checkout:

  ```json
  "hooks": { "Stop": [ { "hooks": [ { "type": "command",
    "command": "python3 -I \"$HOME\"/dev/merdiformator-common-tools/hooks/background_work.py",
    "timeout": 10 } ] } ] }
  ```

## Checks

`uv run mypy` and `uv run pytest` pass before every commit.

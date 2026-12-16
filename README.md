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

- `hooks/background_work.py`: a Claude Code `Stop` hook. While a task of the session is still in
  flight in the background (a command, a Monitor, an agent; in an ordinary or a daemon session), it
  blocks the stop once, with a reminder to do the parallel work now; a stop right after that goes
  through. How each kind is seen is in the module's docstring. `~/.claude/settings.json` runs it from this checkout:

  ```json
  "hooks": { "Stop": [ { "hooks": [ { "type": "command",
    "command": "python3 -I \"$HOME\"/dev/merdiformator-common-tools/hooks/background_work.py",
    "timeout": 10 } ] } ] }
  ```

## Programs

- `uv run defect-posterior --deliveries N --breaks K [--prior NAME=SHAPE,RATE ...] [--level L]
  [--rounds R] [--tail-rounds M]`:
  a model of the rework loop. The agent delivers but breaks things on the way; each break costs a
  correction, which is more delivered work with breaks of its own. With r breaks per delivery, a
  task costs 1/(1 - r) deliveries in all, without end once r >= 1. K breaks in N deliveries are
  Poisson(N r), the prior on r is Gamma (by default vague 0.5, 0.001), and for each prior the
  program prints, before and after: the mean of r and its credible interval holding L (0.95 by
  default), the work per task at those values, and the answer to "is the agent impaired?" by
  four criteria, each P(r > t): breaks-most (most deliveries carry a break, t = ln 2), rounds R (a
  task costs R+ rounds on average, t = 1 - 1/R), endless (the loop does not close, t = 1) and
  long-tail M (the median task takes more than M rounds; rounds per task are Borel(r)).

## Checks

`uv run mypy` and `uv run pytest` pass before every commit.

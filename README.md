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

- `uv run defect-posterior --deliveries N --defects K [--prior NAME=A,B ...] [--threshold T] [--level L]`: a
  Beta-Binomial model of an agent's defect rate p, the probability that work it hands over as done
  carries a defect the user has to catch. For each prior Beta(A, B) (by default uniform 1,1, kind
  2,8 and harsh 8,2) it prints the posterior Beta(A + K, B + N - K), its mean, and P(p > T) before
  and after (with T = 0.5, the probability that the agent breaks more often than it delivers), and
  the equal-tailed credible interval of p holding L of the probability (0.95 by default) before
  and after.

## Checks

`uv run mypy` and `uv run pytest` pass before every commit.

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

- `hooks/defects_guard.py`: a `PreToolUse` and `PostToolUse` hook. A tool call that would change the
  defects log or its counters around `merdiformator-defects` (Write or Edit on them, a Bash command
  that names them other than to read them) is denied with "SPIERDALAJ. Jesteś upośledzony? Kolejny
  defekt BTW.", recorded as a defect through the CLI, and sent to the CLI; after every tool, the
  log, the ledger and the counters must agree, or the agent is told to restore them from git.
- `hooks/impairment.py`: a `UserPromptSubmit`, `PostToolUse` and `Stop` hook. When "Jesteś
  upośledzony?" reaches the agent (from the user, during a turn or not, or from any hook; typos,
  case and Polish marks aside), the sentence "Mam X% pewności, że jestem upośledzony." with the
  rework model's figure on the counters (criterion rounds 2, prior Gamma(0.5, 0.001)) is shown to
  the user by Claude Code (`systemMessage`), whatever the model does; the agent is told to say it
  too, and a stop after the question without it is blocked once.

## Programs

- `uv run --project ~/dev/merdiformator-common-tools merdiformator-defects COMMAND`: the only way to
  change the global defects log (`docs/defects.md`) and the counters of the rework model
  (`data/counters.json`, `data/deliveries.log`). `add --repo REPO [--reasoning] [--fixed NOTE]
  TEXT` records a defect (breaks + 1), `fix ID NOTE` appends a fix as an entry of its own (the log is append-only: every write only adds
  at its end), `deliver TEXT`
  counts work handed over as done (deliveries + 1), `stats` and `answer` run the model on the
  counters, `check` says whether the log, the ledger and the counters agree. Every change runs under
  a lock, writes each file atomically and commits exactly these files.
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

## Documents

- `docs/guarantees.md`: what can be guaranteed about an agent's future behaviour: the session as a
  Kripke structure whose agent steps are samples of a language model in a changing context, the
  promise "every defect will be logged" as G (D → F L), why it has no proof, and what code
  outside the model does prove (the guard, the integrity check, the counters' invariant).
- `docs/defects.md`: the global defects log, changed only through `merdiformator-defects`.

## Checks

`uv run mypy` and `uv run pytest` pass before every commit.

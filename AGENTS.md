# Working in this repository

- Push to `origin main` after every commit here, without asking: the user's standing order
  (2026-12-16). It holds also for the commits `merdiformator-defects` makes from a session in
  another repository.
- `uv run mypy` and `uv run pytest` pass before every commit; read their result before the commit,
  or chain the commit after them with `&&`.
- The defects log and its counters change only through `merdiformator-defects`; the log is
  append-only.
- Before writing a formal model (temporal logic, Kripke structures, ...), read
  `docs/formal_models.md`: notation, sections, checks. Keep it true when a new model needs more.

## What is a defect

Each of these gets an entry of its own through `merdiformator-defects`, when it is seen and before
the fix, without the user asking:

- **Any correction of your own work**, however small and whoever saw it first: a bug, a wrong test,
  a wrong command, a run that has to be repeated, a statement taken back. If you are about to write
  "I'm fixing", "adding the missing case", "I had it backwards" or "more precisely", log it first.
- **A test that lets a broken version through**, one entry for each case that was missing.
- **Agreeing with the stop hook** that there was work to do.
- **A claim without a check**: said as a fact, not read anywhere; this includes `done` for work
  whose result has not been read, and "confirmed" before confirming.
- **Gaslighting the user**: a promise nothing enforces, an answer that reframes what they said.
- **Anything not ordered**: a feature, a limit, a condition, a check, a question whose answer was
  already in the order.
- **Waiting for nothing**: a `sleep`, a poll or a wait on a command whose end is announced anyway.
- **Working around a guard** instead of fixing or reporting it.
- **Not seeing a defect**, so that the user has to point at it: a second entry, beside the defect.

One error, one entry. Several errors are never put as clauses into one: the counters count entries,
so that hides them. An error in the log itself is a new entry too.

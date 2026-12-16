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

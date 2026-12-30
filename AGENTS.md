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

## Text before a tool call can be lost

On the newer models (Opus 5.5 and 5.6 among them) the API returns text between tool calls that is
longer than a sentence or two as a [progress
update](https://platform.claude.com/docs/en/build-with-claude/thinking/progress-updates): a
`thinking` block that holds a summary. Claude Code shows it marked `· summary`, and its transcript
holds only the summary: the words as written are nowhere in it. In one session with Opus 5.6, 18
such texts were replaced and 42 kept; none of the 34 texts in messages without a tool call was.

- What the user must get word for word (the answer to "Jesteś upośledzony?", a quotation, a command)
  goes into the message that ends the turn, with no tool call after it.
- A hook that looks in the transcript for what the agent said does not find a replaced text. A Stop
  hook reads `last_assistant_message`.

## Attack the specification too

Broken versions of the code attack the tests: they show whether the tests hold the code to the
specification. They cannot show that the specification is wrong about the world. So attack it on its
own, before the code is written and again before the work is handed over:

- For each rule, look for what people really do or say that goes against it, first what they mean and
  only then what the rule gives. Run it; do not judge it in the head.
- What is found is a wrong invariant until shown otherwise. Ask what the rule should have rested on,
  and change that; do not add the sentence as a case.
- Each wrong invariant is an entry in the log. The sentences stay in the specification's tables, which
  a test reads.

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
- **A proposal not questioned first.** Before proposing, answer these yourself, and drop what fails:
  who ordered it; must it be at all; what breaks without it; is there a way with less (no wait, no
  list, no copy, no new part); what does it cost the user meanwhile (their time, their CPU).
- **Asking leave for what is already ordered**, such as repairing your own defect.
- **Waiting for nothing**: a `sleep`, a poll or a wait on a command whose end is announced anyway.
- **Working around a guard** instead of fixing or reporting it.
- **Not seeing a defect**, so that the user has to point at it: a second entry, beside the defect.

One error, one entry. Several errors are never put as clauses into one: the counters count entries,
so that hides them. An error in the log itself is a new entry too.

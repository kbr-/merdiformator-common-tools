# How to write a formal model here

Enough to write one without reading the others first. Each model is a file of its own in `docs/`,
named after its subject (`clock.md`, `declarations.md`), in English, about a page or two.

## Which kind of model

| The question | The model |
|---|---|
| Code did something else than it should have | two LTL formulas, the wanted and the built, and their difference |
| A promise or a rule: will it hold? | a Kripke structure; a proof if code forces it, a path that breaks it if not |
| Two things drift apart (a copy and its source) | state variables per step, and which steps change which |
| What can the agent know? | the sequence of its observations, and partial functions on them |
| Was a statement true, and was it known? | K over contexts, a table of the claims, then the errors (`claims.md`) |

Take the smallest that shows the error. A symbol no formula uses goes.

## Notation

One step is one event (a tool call and its result, a message, a stop, a commit); say which in the
model. Time is discrete, and is not wall-clock time.

| Written | Read |
|---|---|
| ¬ ∧ ∨ → ↔ | as usual; ¬ and the one-place operators bind tightest |
| G a, F a, X a | always, some day, at the next step |
| F≤k a | within k steps |
| G F a | infinitely often |
| Y a | one step ago (false at the first step) |
| a S b | since: b held at some step up to now, and a at every step after it |
| M = (S, I, R, λ) | Kripke structure: states, initial states, steps, labels |
| M ⊨ φ | φ holds on every path from every initial state |
| M ⊨ E φ | φ holds on some path |
| K a | the agent knows a: a holds in every course of events that gives the same context |
| Says a | the agent states a as a fact |
| ⊬ | does not prove |
| xₜ | the value of x at step t |
| #a | how many steps so far a held at |
| ∎ | end of a proof |

- Use the past operators (Y, S) for a rule on what the code may do now given what has happened;
  the future ones (G, F, X) for what must come.
- Letters are local to a file: D is a defect in `guarantees.md` and a declaration in
  `declarations.md`. Define every letter in "The model", in words, before its first formula.
  S is both "since" and the set of states: do not use both in one file.
- Formulas are indented by four spaces, in Unicode, no LaTeX.
- State what is left implicit: w ≠ ∅, "over the steps that are CLI writes".

## The sections

1. **Title**, the finding in a few words, and one paragraph: written after what, the date, the
   defect's id (D-n).
2. **The model**: what a step is, then each letter.
3. **What should have been**: the wanted behaviour as a formula, taken from what was asked, not
   from what the code does.
4. **What was built**: the same formula as the code has it, in the same letters, so the two can be
   laid side by side. Name the difference.
5. **What follows**: what the difference leads to, as a formula, with its proof. Then a witness: the
   real events, with times read from the transcript or the log.
6. **What holds now**: the property after the fix, its proof, and the assumptions it needs. The
   standing ones are in `guarantees.md`: A1 (Claude Code runs the hooks), A2 (SHA-256), A3 (the
   lock).
7. **What does not**: what stays open, as a formula, M ⊨ E F (...), with a witness if there is one.

A model not about a bug drops 3 and 4; the rest stays.

## What can be proven about what

- **Code at fixed events** (a hook, the CLI): G properties, by induction over steps or from the
  code's own check, under named assumptions.
- **The agent's own steps**: no G and no F. Each is a sample from a language model, so every path it
  gives non-zero probability is in R. A rule in a file makes some paths likelier and removes none.
  What can be shown is M ⊨ E F (...), and the witness shows it.

Never write as proven what only instructions ask for: that is a gaslighting, and a defect.

## Before the commit

- Read the code the "built" formula describes; do not write it from memory.
- Replay the witness on both formulas: the built one allows it, the wanted one forbids it.
- Try the smallest cases: no event yet, one event, the same event twice, an empty set.
- Of each claim modelled, keep apart: true, false, not settled by the record; and known or not.
- Check that each proof uses the assumptions it names, and only those.
- Give every time from a timestamp read, and show the tasks or files in the state claimed at that
  moment.
- Add to the README, under "Proof", the link and one formula, nothing more.

# What can be guaranteed about an agent's future behaviour

Written after the agent promised the user (2026-12-16) that "from now on every defect will be
logged", and the user asked for the mechanism that makes it so, as a formula and a proof.

## The model

Take one Claude Code session as a Kripke structure M = (S, I, R, λ):

- a state s ∈ S is everything that decides the next step: the context window (instructions, the
  transcript as far as it is kept, tool results, hook outputs), the files on disk, the processes
  running;
- a step s → s' ∈ R is one event: a tool call and its result, a message, the end of a turn;
- λ labels each state with the atomic propositions true in it.

The transition relation of the agent's own steps is not a program. Each step is a sample from a
language model's distribution over continuations, given a context that keeps changing: older parts
fall out of attention ("context rot"), compaction replaces the transcript with a summary that may
drop an instruction, and a rule in CLAUDE.md, AGENTS.md or a skill is only text in that context,
which the sample may or may not follow. So R contains, from any state, every continuation the
model assigns non-zero probability: nothing in the structure removes the paths on which a rule is
ignored.

## The promise as a formula

With, at each step,

- D: a defect happens (in the user's sense: the agent fixes a bug of its own, agrees with the stop
  hook that work was left, gaslights the user, ...),
- L: that defect has an entry in the defects log,

the promise "every defect will be logged" is the LTL formula

    φ = G (D → F L)

(a bounded form, G (D → F≤k L), says "within k steps").

## Why there is no proof

M ⊨ φ needs φ on every path from every initial state. But R holds paths on which D happens and the
agent's next samples never write the entry: nothing outside the model forces L. What can be shown
is the negation, on some path:

    M ⊨ E F (D ∧ G ¬L)

A witness, from the session of 2026-12-16 (CET): at 17:38 a fixed defect was filed under "Open"
(D); its own entry was written only after the user pointed at it. On the path where the user stays
silent, F L does not hold. The promise was a statement with nothing to back it: a gaslighting of
the user, and itself a defect.

The same holds for any promise about the agent's future conduct ("I will check X", "I will not do
Y again"): it is a property of R, and R is the model's sampling. A loaded rule raises the
probability of some paths; it removes none.

## What can be proven: properties of code outside the model

Code run by Claude Code at fixed events is part of R that the model cannot sample around. Under
the assumptions

- A1: Claude Code runs the configured hooks at every event they are configured for, and a
  PreToolUse "deny" stops the call before it runs;
- A2: SHA-256 has no collision in practice;
- A3: only processes on this machine write the files, and every write of the CLI holds its lock;

these hold, each with its proof in the code and its tests:

1. The guard. A file tool (Write, Edit) on the log, the ledger or the counters is denied before it
   runs (A1) and recorded through the CLI (`hooks/defects_guard.py`, `merdiformator_tools.guard`):

       G (FileToolOnThem → X (Denied ∧ L))

   Any other program finds the files read-only, which every write of the CLI leaves them:

       G (Closed ∧ WriteInto → X (PermissionDenied ∧ Unchanged))

   This is kept by the kernel, for a process without root, and does not look at what a command says.
   It does not cover what replaces a file whole (`sed -i`, `mv`, `git checkout`) or takes the right
   to write back (`chmod`); a file so replaced may be open to writing until the CLI writes again.
   That is why (2) exists, and (2) comes after the damage, not before it.

2. Integrity (`merdiformator-defects check`, run by the guard after every tool, but not while the CLI
   holds the lock to write: then after the next one):

       G (WriteAroundTheCli → X Alarm)

   The counters store the log's SHA-256; any change made without the CLI changes the hash (A2), and
   the next PostToolUse reports it.

3. The counters' invariant:

       G (breaks − seed.breaks = number of ids [D-n] in the log
          ∧ deliveries − seed.deliveries = deliveries standing in the ledger)

   A delivery stands from its line on, until a later line withdraws it (`undeliver`), naming the
   line's number; a line that withdraws anything else fails `check`. So each withdrawal takes away
   one delivery, each delivery is taken away at most once, and deliveries ≥ seed.deliveries.

   By induction: `init` establishes it (no ids, an empty ledger); each `add`, `fix`, `deliver` and
   `undeliver` runs under the lock (A3), checks the invariant first and refuses if it fails, and
   writes the log, the ledger and the counters so that it holds again; any other write breaks the
   hash and falls under (2).

4. Append-only:

       G (log_t is a prefix of log_{t+1}), over the steps that are CLI writes

   Every write of the CLI goes through one function that refuses, before writing anything, a new
   log that does not start with the old one: an entry, a fix (its own entry, "[F-n] fixes D-m"),
   never a change to what is there. Between CLI writes, (2) holds the log fixed. So the log is a
   graveyard: an error once written is never corrected, only followed by more.

## Closing part of φ with code

φ itself can be made to hold only for the kinds of D that code can detect. Agreeing with the stop
hook is one: it is a block by `background_work.py` followed by a tool call of the session before
the next stop, both written in the transcript. If the hook records that through the CLI when it
sees it, then under A1

    G (D_stop → X L)

holds by the code, not by the agent. A fix of the agent's own bug ("poprawiam") has no such
detector: heuristics like "a test failed, then the code changed" are guesses, not proofs. For those
kinds of D the honest statement is the one above: no guarantee exists; what is offered is a hint in
the instructions, and the user's review.

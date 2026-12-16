# One declaration, one stop

Written after the stop hook went quiet on a session with work in flight (2026-12-16, D-0103). The
session may declare, with `merdiformator-idle`, that it has nothing to do while its tasks run. What
that declaration was to do, and what was built instead.

## The model

A step is one event of the session. At each step, let

- W be the set of tasks in flight;
- stop hold when the session tries to end its turn;
- D(T) hold when the session declares it has nothing to do while exactly the tasks T run, and D when
  it makes any declaration;
- P hold when the hook lets a stop through with work in flight: stop ∧ W ≠ ∅, and no block.

Beside G (always) and X (next), two operators look back: Y a, "a held one step ago", and a S b,
"b held at some step up to now, and a at every step after it".

## What should have been

A declaration answers one block. A stop passes on a declaration for the present tasks that no other
stop has used:

    G (stop ∧ W ≠ ∅ → (P ↔ Y (¬(D ∨ P) S D(W))))

## What was built

A stop passes when the last declaration names the present tasks:

    G (stop ∧ W ≠ ∅ → (P ↔ Y (¬D S D(W))))

The difference is one letter: the P under the negation. Without it, letting a stop through changes
nothing, so the same declaration is there for the next one.

## What follows from the missing P

Let the session declare once for w, and let the same tasks run on:

    D(w) ∧ X G (¬D ∧ W = w)  →  X G (stop → P)        (w ≠ ∅)

Proof: ¬D S D(w) holds at the step of the declaration, and at each later step, since ¬D does; so
Y (¬D S D(W)) holds at every later stop. ∎

One sentence, said once, turns the hook off for as long as the tasks run. The longer the work, the
longer the silence: the hook fails where it is needed most.

The witness, from the session of 2026-12-16 (CET), four tool shells running throughout:

    21:00:07  D(w)
    21:00:08  P
    21:00:11  P   21:00:50  P   21:02:18  P   21:02:39  P
    21:03:14  P   21:03:32  P   21:04:12  P

One declaration, eight stops. The first was answered for.

## What holds now

The hook appends that the declaration is spent when it lets a stop through, and a spent declaration
is none. So, in every prefix of a session,

    #P ≤ #D

Proof: send each P to the last D before it. If two went to the same D, the later P would have the
earlier one between itself and that D, and ¬(D ∨ P) S D(W) would be false there. So no two do. ∎

This needs Claude Code to run the hook at every stop (A1 of [`guarantees.md`](guarantees.md)), and
the hook to see every task.

## What does not

With R, "the reason given is true":

    M ⊨ E F (D ∧ ¬R)

Nothing checks R. The witness is D-0102. The session now has to say it again for every stop; it
does not have to mean it.

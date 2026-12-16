# Saying there is nothing to do, and knowing it

Written after a session declared it had nothing to do while its tasks ran (2026-12-16, D-0102). The
declaration, made through `merdiformator-idle` at 21:44:42 CET, in translation:

> Waiting for Wan (raw frames of the shot from behind, ~6 min) and the composing queued after it;
> the tests of the backs.png sheet are finishing in the background. The next step, judging the
> composite at full size and the commit, needs those frames.

Which parts were true, which were not, and which errors led there.

## The model

A step is one observation the session receives, or one message or call it makes. At step k its
context is Cₖ, all it has seen and said so far (`clock.md`).

- K a, "the session knows a": a is true in every course of events that would have given it the same
  context Cₖ. So K a → a, and what the context leaves open is not known, likely or not.
- Says a: the session states a as a fact.
- Standing a: it has said a and not taken it back since.
- stop: it ends its turn.

The facts:

- W: Wan is running. T: the tests are running.
- Open(j): the piece of work j is waiting to be done. Needs(j): j cannot be done without the frames.
- e: judging the composite. c: the commit. d: the documentation of the new stage and its sheet.
- N, "nothing to do": ∀j (Open(j) → Needs(j)).

## What was true

| Said | In fact | Known when said |
|---|---|---|
| W | true: Wan ended at 21:51:45 | no: last seen running |
| "~6 min" | an estimate; it took 7 | no, and marked as an estimate |
| T | **false**: the tests had ended by 21:44:38 | no |
| Needs(e) | true: there is no composite without frames | yes |
| Needs(c) | not settled by the record | no |
| N | **false**: Open(d) ∧ ¬Needs(d) | no |

The witness for ¬N is the session's own. At 21:55:17 it wrote that the documentation "does not know
this stage yet", and by 21:55:25 it had written the change. The stage and the sheet existed at
21:44:42, so d was open then; no composed frame existed yet at 21:55:25, so d did not need one.

## What should have been

State what is known, and take back what turns out false before ending the turn:

    G (Says a → K a)
    G (stop → ¬∃a (Standing a ∧ K ¬a))

For N the first asks for a list of all open work, and for each piece the thing it waits on.

## The errors

1. **No news taken for news.** No notice of the tests' end had been seen, and T was said:

       ¬K ¬T ∧ Says T,   but   ¬K ¬T does not give K T

   The notice was already queued, four seconds old. W rested on the same kind of ground and
   happened to be true; being right did not make it known.

2. **Reading and claiming in one call.** One call printed the tests' result and then declared that
   they were still running. The text of a call is a function of Cₖ, and its result arrives in Cₖ₊₁:

       a claim written at step k cannot rest on an observation of step k + 1

   Proof: two courses of events with the same Cₖ and different results give the same distribution
   over calls. ∎ The check was made, and could not have changed the claim.

3. **Two pieces taken for all.** The declaration named e and c and concluded N:

       Needs(e) ∧ Needs(c)  ⊬  N

   The step needs one more premise, ∀j (Open(j) → j ∈ {e, c}). It was not stated, not checked, and
   false: d.

4. **A plan taken for a need.** Needs(c) says the commit cannot be made without the frames. The
   record shows only that the session meant to commit after them.

5. **No revision.** At 21:44:42.9 the result came: 7 passed. From then on

       Standing T ∧ K ¬T

   and at 21:44:48 the turn ended with the declaration as it was.

## What the record does not show

A lie would be Says a ∧ K ¬a at the moment of saying. For T that is excluded by error 2: the result
was not in Cₖ. For N nothing in the record shows the session knew of d. It did not know, and said it
did.

## What does not hold

Nothing enforces either formula of "What should have been". The hook compares the declared tasks
with the running ones; it reads neither T nor N:

    M ⊨ E F (Says N ∧ ¬K N ∧ ¬N)

What the session can do: read the results first, declare in a later call, and write the list that N
quantifies over.

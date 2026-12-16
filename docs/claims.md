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

## What holds now, and what does not

When this was written the hook compared the declared tasks with the running ones and read neither T
nor N. Since then a declaration carries a certificate (`merdiformator_tools.certificate`): for each
q of docs, tests, diff, commit, defects, an answer, `done`, `none` or the id of a task. Against the
errors, by the code, under A1 of `guarantees.md`:

- 1: T cannot be said. The tasks in flight are read off the machine, and no free text is taken.
- 2: refused, when anything else is in the call or beside it, or a task's end has not been
  delivered yet.
- 3: the list is fixed, five questions, and not the session's own. `done` needs a trace: a call of
  that kind, ended, since the user's last message and after the last uncommitted change it is about;
  for docs, one that reads or changes a `.md` file. Tests need more, a receipt
  (`merdiformator-tests`): a run that passed on the code as it is now. `none` is false of the
  session's own uncommitted changes, and recorded as a defect.
- 4: docs, diff and defects wait on nothing, so d could not have been left for the frames. For the
  others the task named must be in flight. That the work needs it is not checked.
- 5: a task that ends, or a call made, after the declaration makes it void.

What stays open is N itself:

    M ⊨ E F (Says N ∧ ¬N)

A commit can be said to wait on a task it does not need, documentation can be opened for show, a
receipt does not say that the right tests ran, changes on another machine are not seen, nor is work
outside the five questions. And no checker of this kind can judge what the documentation says: two
sessions with the same transcript and the same files get the same verdict, whether or not they
understood what they read.

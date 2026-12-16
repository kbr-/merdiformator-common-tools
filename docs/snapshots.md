# Why a number copied into a document goes stale

Written after the README's snapshots of the counters were fixed by writing newer snapshots
(2026-12-16, D-0086, D-0091), which brought back the problem they fixed.

## The model

A step t is one change in the repository. Let

- cₜ be the counters at t (deliveries, breaks, and with them n, x and q of the answer);
- Rₜ be the numbers written in the README at t;
- Aₜ hold when at step t the CLI appends a defect or a delivery, so that cₜ₊₁ ≠ cₜ;
- Eₜ hold when at step t someone rewrites the README's numbers by hand.

The README changes only when it is edited:

    G (Aₜ ∧ ¬Eₜ → Rₜ₊₁ = Rₜ)

and the log keeps growing (on 2026-12-16: 102 breaks in 28 deliveries):

    G F A

## What follows

A fix at t₀ sets Rₜ₀ = cₜ₀, and the next A breaks it:

    G F (R ≠ c)

The README disagrees with the counters infinitely often. What is wanted, G (R = c), cannot hold for
a static snapshot: each hand fix restores R = c only until the next A, which comes within minutes.

A snapshot with its date ("2026-12-16, 28 deliveries in") is a statement about that day; as such it
stays true. It goes wrong only when read as the present.

## What does hold

1. The README is rewritten by the CLI in the same atomic change as the counters, so the counters'
   invariant takes it in:

       G (R = c)

   holds by the code, not by hand.
2. The README shows the commands and not their output: there is no R to disagree with c.

# The clock an agent runs on

Written after the agent said "my sense of time was off" (2026-12-16, D-0065): it has no sense of
time, and the claim was a defect.

## The model

A session is a sequence of observations o₀, o₁, o₂, ... (messages, tool results, hook outputs,
notifications), arriving at wall-clock times t₀ < t₁ < t₂ < ... that the agent does not see.

- The agent's state at step k is its context Cₖ = (o₀, ..., oₖ, its own messages). Its next step is
  a sample from a language model given Cₖ. Nothing in it measures how long passed between steps or
  while it generated.
- Its only order is position in the context, k: a logical clock in Lamport's sense, a → b when a
  stands before b in Cₖ. It tells what came first, never when.
- Wall-clock readings are a partial function τ: observation → timestamp, defined only on
  observations that carry one: the date in the system prompt (the day only), the output of `date`,
  `ps -o etime`, file modification times, timestamps in the session's transcript. What the agent
  knows of time at step k is Tₖ = { τ(oᵢ) : i ≤ k, τ(oᵢ) defined }.
- A duration tⱼ − tᵢ is known only when τ(oᵢ) and τ(oⱼ) are both defined. Every other statement of
  how long something took is a guess.
- Compaction replaces C with a summary: observations go, readings of τ with them, and even the
  logical clock suffers, since a summary may merge and reorder events.

## The defect

"The tests should have finished by now" was inferred from the number of the agent's own steps, a
difference k − j on the logical clock, taken for wall-clock time. Nothing licenses it: ten steps can
take ten seconds or ten minutes. The truth came from a reading of τ (`ps`: 01:05).

## The rule

A statement about time rests on readings in Tₖ: a duration needs two of them (`date` before and
after, `ps -o etime`), never an impression.

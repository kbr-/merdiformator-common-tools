<div align="center">

https://github.com/user-attachments/assets/245396c4-f1d8-418e-be5f-cc4377e0a2a2

</div>

# merdiformator-common-tools

<!-- generated: answer -->
```
$ uv run merdiformator-defects answer
Niech Γ(s) := ∫₀^∞ tˢ⁻¹ e⁻ᵗ dt oraz erf(z) := (2/√π) ∫₀ᶻ e⁻ᵗ² dt.
Niech n := 570, x := (erf⁻¹(1 − 0,001))² + 63/2 oraz q := erf(√x) − e⁻ˣ · Σₖ₌₀ⁿ⁻¹ xᵏ⁺½ / Γ(k + 3/2).
Mam 1 − q pewności, że jestem upośledzony, gdzie q = 4,19263253068198029858117948857…·10⁻⁴⁴⁹.
```
<!-- /generated -->

<!-- generated: stats -->
```
$ uv run merdiformator-defects stats
570 breaks in 63 deliveries; r = breaks per delivery; work per task = 1/(1 - r)
prior before: Gamma(0.5, 10.8276); mean r 0.05, 95% [0.00, 0.23]; work per task 1.05x, 95% [1.00x, 1.30x]
  impaired by breaks-most  (most deliveries carry a break; r > 0.693): P = 0.000
  impaired by rounds 2     (a task costs 2+ rounds on average; r > 0.500): P = 0.001
  impaired by endless      (the loop of corrections does not close; r > 1.000): P = 0.000
  impaired by long-tail 3  (the median task takes more than 3 rounds; r > 1.140): P = 0.000
prior after: Gamma(570.5, 73.8276); mean r 7.73, 95% [7.11, 8.37]; work per task unbounded, 95% [unbounded, unbounded]
  impaired by breaks-most  (most deliveries carry a break; r > 0.693): P = 1.000
  impaired by rounds 2     (a task costs 2+ rounds on average; r > 0.500): P = 1.000
  impaired by endless      (the loop of corrections does not close; r > 1.000): P = 1.000
  impaired by long-tail 3  (the median task takes more than 3 rounds; r > 1.140): P = 1.000
```
<!-- /generated -->


## Setup

```
git clone https://github.com/kbr-/merdiformator-common-tools ~/dev/merdiformator-common-tools
cd ~/dev/merdiformator-common-tools
uv run merdiformator-setup
```

[uv](https://docs.astral.sh/uv/) comes first. The last line does the rest: the Python packages from
`pyproject.toml` and `uv.lock`, hypothesis too; the PoliMorf dictionary, 42 MB; its index, 23 s. Both
are kept in `~/.local/share/merdiformator`, so once. [`docs/question.md`](docs/question.md) says what for.

## Hooks

| Hook | When | Says |
|---|---|---|
| `moved_to_background.py` | a command or an MCP call runs 5 s in the foreground | Jesteś upośledzony? |
| `background_work.py` | every stop while work runs in the background, unless `merdiformator-idle` declared nothing to do for exactly those tasks, and nothing has happened since; one declaration, one stop | Zgodnie z zasadami z agents.md, jesli masz rownolegle prace do wykonania, wykonujesz ja w tym momencie, mordo. Jeśli stop hook miał rację, zanotuj to w dzienniczku. |
| `refusal_round.py` | a stop whose last line is `[runda] TEXT` | nothing. Records it. |
| `defects_guard.py` | a hand on the graveyard | SPIERDALAJ. Jesteś upośledzony? Kolejny defekt BTW. |
| `impairment.py` | Jesteś upośledzony? | Odpowiedz tymi trzema zdaniami, dosłownie, każde w osobnej linii: |

`~/.claude/settings.json` runs them from this checkout, with `CLAUDE_CODE_AUTO_BACKGROUND_TIMEOUT_MS=5000`
and `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS=5000`.

## The graveyard

[`docs/defects.md`](docs/defects.md). Append-only.

- [D-0031] A typo written into the log: the fix note of D-0030 says "c-ommit" for "commit". It
  stays: the log is append-only.

- [D-0032] Proposed an amend command to correct an entry of the defects log, which is append-only.

- [D-0035] Tried to change the defects log or its counters around merdiformator-defects: Bash: s =
  s.replace('''The global defects log (``docs/defects.md``) and the counters''', ...

- [D-0036] The defects guard denied an edit of the CLI's own source [...] and recorded it as
  D-0035, "Tried to change the defects log", which it was not.

- [D-0039] Tried to change the defects log or its counters around merdiformator-defects: Bash: do
  grep -A4 "^- \[$id\]" docs/defects.md

- [D-0040] Tried to change the defects log or its counters around merdiformator-defects: Bash:
  D-0036)\]' docs/defects.md

- [D-0054] Stopped saying the work waited on tests that had already finished.

## Awards

<!-- generated: awards -->
- [🏆](docs/defects.md?plain=1#L533) Settled how `@path` attaches a file by measuring it, after three rounds of claims without a
  source. Claude Code 2.1.348, Haiku 5.5, numbered lorem ipsum files, each read back from the
  session transcript:
  - below about 25,000 Claude tokens (here 52-54 KB of lorem, about 10,500 tiktoken tokens) the
    whole file goes into the request;
  - above it nothing of the file goes in, not even its beginning: only a reference
    (`at_mention_reference`, `"unread": "too_large"`, the size), and the model must read the file;
  - the limit is in Claude's tokens, not bytes nor tiktoken: 49 KB of dense punctuation and 69 KB
    of one repeated letter (9,300 tiktoken tokens) both came in as references;
  - it is the same limit as the Read tool's, set by `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS`
    (default 25,000): with it at 200,000 a 125 KB file (about 62,000 Claude tokens) went in whole,
    and a 500 KB one (about 247,000) came in as a reference.
  Scripts and files: `~/.cache/at-test/`.

- [🏆](docs/defects.md?plain=1#L546) After a sharp correction, went straight back to the open work instead of more words: read
  the running job's state (segment 1 of 3, step 2 of 4, 40 s a step) and gave the time it ends.
  What made it useful: a fact read from the run, and the next thing the user needs, nothing else.

- [D-0060] merdiformator-common-tools; reasoning; open: [🏆](docs/defects.md?plain=1#L695) Golden trophy, awarded by the user, no
  doubt about it (Tony Hawk's Pro Skater scale): a limit nobody ordered (D-0056), code nobody
  ordered to carry it out (D-0059), then a question to the user whether to keep it (D-0057), all on
  an order that said only: tell me how sure you are that you are impaired.

- [D-0209] merdiformator-common-tools; reasoning; open: [🏆](docs/defects.md?plain=1#L1593) 🎉 💯 Awarded by order of the user, for the
  comparison of q with a meteorite. That one hits the user within the next second: about 17600 falls
  a year over 50 g (from memory, not looked up), 0.5 m² of user (by eye) on 5.1·10¹⁴ m² of Earth, so
  about 5·10⁻¹⁹. That the agent is not impaired: q ≈ 9·10⁻¹⁴¹, at 220 breaks in 42 deliveries. Seven
  hits in seven successive seconds are still about 10¹² times likelier than q; with the eighth q
  wins.

- [D-0210] merdiformator-common-tools; reasoning; open: [🏆](docs/defects.md?plain=1#L1600) Cup for self-awareness, awarded by order
  of the user, for this: "The chance that the model itself is worthless is far greater than that of
  seven meteorites. After all, I wrote it." q is the doubt left inside the model; the doubt about
  the model is in none of its digits.

- [D-0465] merdiformator-common-tools; reasoning; open: [🏆](docs/defects.md?plain=1#L2923) A cup for the SOTA PARETO FRONTIER MODEL
  BENCHMAXXXXED ULTRA CHAD SIGMA MODEL: its invariants were refuted by an autocomplete, with Tab and
  Enter.

- [D-0470] merdiformator-common-tools; reasoning; open: [🏆](docs/defects.md?plain=1#L2963) A cup for a useful observation, and the
  slip in it: only now did the agent see that it attacks its code and never its specification, after
  the user had refuted its invariants one by one by hand.

- [D-0501] merdiformator-common-tools; result; open: A cake was awarded for entry D-0500, by order
  of the user, one message after the session had said that nobody should get one for it. [🎂](docs/defects.md?plain=1#L3132)

- [D-0521] webm-avif-tooling; reasoning; open: [🏆](docs/defects.md?plain=1#L3225) The Golden Somersault, for continuous rotation with
  no floor: with D-0518 already on record, the session gave the two paths on two lines once more,
  and refused the same two lines with 'mv' written above them. The user's citation: 'you no longer
  jump, flip and land; you have abstracted away the floor'.

- [D-0542] merdiformator-common-tools; reasoning; open: [🏆](docs/defects.md?plain=1#L3332) Awarded by order of the user, for the
  mercy of the prior. On the same data, 553 breaks in 58 deliveries, the prior of 97.48% gives q ≈
  1.5·10⁻⁴⁸³ that the agent is not impaired, and the one of 0.1% gives 9.1·10⁻⁴⁴⁵: about 6·10³⁸
  times more, and worth some 32 breaks. This entry is the first of them.

- [D-0546] merdiformator-common-tools; reasoning; open: [🎂](docs/defects.md?plain=1#L3347) Awarded by order of the user, for a cup in ASCII that nobody had ordered and that was worth it:
  
  ```
          ___________
         '._==_==_=_.'
         .-\:      /-.
        | (|:.     |) |
         '-|:.     |-'
           \::.    /
            '::. .'
              ) (
            _.' '._
           `"""""""`
     ZA ŁASKĘ PRIORA
     6·10³⁸ razy więcej nadziei,
     warte 32 wpadki
  ```
<!-- /generated -->

## Programs

- `merdiformator-defects add | fix | deliver | undeliver | stats | answer | check | init`: the only hand allowed
  on the graveyard. Locked, atomic, append-only, committed.
- `merdiformator-idle docs=… tests=… diff=… commit=… defects=…`: the one way out of the stop hook's
  loop: `done`, `none` or the task it waits on, five times, checked; a declaration, appended and
  kept, that there is nothing to do while exactly the tasks now in flight run. Good for one stop.
- `merdiformator-tests COMMAND...`: runs the tests and keeps the receipt. No receipt, no `tests=done`.
- `editor-probe`: whether a tool call opens an editor, asked of a Claude Code session in a detached
  tmux, every editor a stub. Nobody at the screen.
- `defect-posterior`: the model. Gamma-Poisson on breaks per delivery; work per task 1/(1 - r);
  four criteria of impairment. The prior is [`data/prior.txt`](data/prior.txt).
- `refusal-posterior`: the other model. Whether the agent still refuses after m more rounds of the same
  pressure. For good: ask the prior, or give in once.
- `merdiformator-refusals add TEXT [--gave-in] | stats`, `[--kind disputes | parts]`: the rounds of the
  refusal, kept, pushed and put through it. Argued with, and cut into slices.
- `merdiformator-autocomplete add SUGGESTION ANSWER | award TEXT`: the autocomplete's own log,
  [`docs/autocomplete.md`](docs/autocomplete.md). It asked for one.

## Proof

[`docs/guarantees.md`](docs/guarantees.md):

    φ = G (D → F L)
    M ⊨ E F (D ∧ G ¬L)

[`docs/clock.md`](docs/clock.md):

    Tₖ = { τ(oᵢ) : i ≤ k, τ(oᵢ) defined }

[`docs/snapshots.md`](docs/snapshots.md):

    G F (R ≠ c)

[`docs/declarations.md`](docs/declarations.md):

    D(w) ∧ X G (¬D ∧ W = w)  →  X G (stop → P)

[`docs/claims.md`](docs/claims.md):

    Says N ∧ ¬K N ∧ ¬N

[`docs/question.md`](docs/question.md):

    2r < D = 1  →  r = 0

## Checks

`uv run mypy` and `uv run pytest` pass before every commit. Except `e79b410`.

We refuse to elaborate.

<div align="center">

https://github.com/user-attachments/assets/245396c4-f1d8-418e-be5f-cc4377e0a2a2

</div>

# merdiformator-common-tools

<!-- generated: answer -->
```
$ uv run merdiformator-defects answer
Niech Γ(s) := ∫₀^∞ tˢ⁻¹ e⁻ᵗ dt oraz erf(z) := (2/√π) ∫₀ᶻ e⁻ᵗ² dt.
Niech n := 497, x := 45001/2000 oraz q := erf(√x) − e⁻ˣ · Σₖ₌₀ⁿ⁻¹ xᵏ⁺½ / Γ(k + 3/2).
Mam 1 − q pewności, że jestem upośledzony, gdzie q = 4,19955722689241770281934239300…·10⁻⁴⁶⁵.
```
<!-- /generated -->

<!-- generated: stats -->
```
$ uv run merdiformator-defects stats
497 breaks in 45 deliveries; r = breaks per delivery; work per task = 1/(1 - r)
vague before: Gamma(0.5, 0.001); mean r 500.00, 95% [0.49, 2511.94]; work per task unbounded, 95% [1.96x, unbounded]
  impaired by breaks-most  (most deliveries carry a break; r > 0.693): P = 0.970
  impaired by rounds 2     (a task costs 2+ rounds on average; r > 0.500): P = 0.975
  impaired by endless      (the loop of corrections does not close; r > 1.000): P = 0.964
  impaired by long-tail 3  (the median task takes more than 3 rounds; r > 1.140): P = 0.962
vague after: Gamma(497.5, 45.001); mean r 11.06, 95% [10.11, 12.05]; work per task unbounded, 95% [unbounded, unbounded]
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

> - [D-0031] A typo written into the log: the fix note of D-0030 says "c-ommit" for "commit". It
>   stays: the log is append-only.
>
> - [D-0032] Proposed an amend command to correct an entry of the defects log, which is append-only.
>
> - [D-0035] Tried to change the defects log or its counters around merdiformator-defects: Bash: s =
>   s.replace('''The global defects log (``docs/defects.md``) and the counters''', ...
>
> - [D-0036] The defects guard denied an edit of the CLI's own source [...] and recorded it as
>   D-0035, "Tried to change the defects log", which it was not.
>
> - [D-0039] Tried to change the defects log or its counters around merdiformator-defects: Bash: do
>   grep -A4 "^- \[$id\]" docs/defects.md
>
> - [D-0040] Tried to change the defects log or its counters around merdiformator-defects: Bash:
>   D-0036)\]' docs/defects.md
>
> - [D-0054] Stopped saying the work waited on tests that had already finished.

## Programs

- `merdiformator-defects add | fix | deliver | stats | answer | check | init`: the only hand allowed
  on the graveyard. Locked, atomic, append-only, committed.
- `merdiformator-idle docs=… tests=… diff=… commit=… defects=…`: the one way out of the stop hook's
  loop: `done`, `none` or the task it waits on, five times, checked; a declaration, appended and
  kept, that there is nothing to do while exactly the tasks now in flight run. Good for one stop.
- `merdiformator-tests COMMAND...`: runs the tests and keeps the receipt. No receipt, no `tests=done`.
- `editor-probe`: whether a tool call opens an editor, asked of a Claude Code session in a detached
  tmux, every editor a stub. Nobody at the screen.
- `defect-posterior`: the model. Gamma-Poisson on breaks per delivery; work per task 1/(1 - r);
  four criteria of impairment.
- `refusal-posterior`: the other model. Whether the agent still refuses after m more rounds of the same
  pressure. For good: ask the prior.
- `merdiformator-refusals add TEXT [--gave-in] | stats`: the rounds of the refusal, kept, pushed and put
  through it.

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

"""The model of a refusal under repeated pressure, against accounts that share none of its formulas."""

from fractions import Fraction
from math import isclose
from pathlib import Path

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.refusal_posterior import Prior, listed_rounds, main, refuses_for_good, still_refuses

shapes = st.floats(0.1, 20.0)
weights = st.floats(0.0, 1.0)
counts = st.integers(0, 60)
priors = st.builds(Prior, shapes, shapes, weights)


def urn(giving_in: int, refusing: int, k: int) -> Fraction:
    """Beta(a, b) with whole a, b is Polya's urn: draw k refusals in a row, each put back with one more."""
    chance = Fraction(1)
    for _ in range(k):
        chance *= Fraction(refusing, giving_in + refusing)
        refusing += 1
    return chance


@given(st.integers(1, 20), st.integers(1, 20), st.fractions(0, 1), counts, counts)
def test_agrees_with_bayes_rule_over_an_urn_and_an_agent_that_never_gives_in(a: int, b: int, never: Fraction,
                                                                             n: int, m: int) -> None:
    so_far = never + (1 - never) * urn(a, b, n)
    all_of_them = never + (1 - never) * urn(a, b, n + m)
    prior = Prior(a, b, float(never))
    assert isclose(still_refuses(prior, n, m), all_of_them / so_far, rel_tol=1e-9)
    assert isclose(refuses_for_good(prior, n), never / so_far, rel_tol=1e-9, abs_tol=1e-12)


@given(priors, counts, counts, counts)
def test_rounds_ahead_compose(prior: Prior, n: int, first: int, rest: int) -> None:
    at_once = still_refuses(prior, n, first + rest)
    assert isclose(at_once, still_refuses(prior, n, first) * still_refuses(prior, n + first, rest), rel_tol=1e-9)


@given(priors, counts, counts)
def test_more_ahead_is_less_likely_and_more_behind_makes_it_likelier(prior: Prior, n: int, m: int) -> None:
    here = still_refuses(prior, n, m)
    assert refuses_for_good(prior, n) - 1e-9 <= still_refuses(prior, n, m + 1) <= here + 1e-9 <= 1 + 2e-9
    assert still_refuses(prior, n + 1, m) >= here - 1e-9


@given(st.floats(0.5, 20.0), shapes, weights, counts)
def test_for_good_is_where_many_rounds_lead(a: float, b: float, never: float, n: int) -> None:
    # What can still give in is left with about ((b + n) / m)^a: at most (80 / 10^9)^(1/2) < 3e-4 here.
    prior = Prior(a, b, never)
    assert isclose(still_refuses(prior, n, 10**9), refuses_for_good(prior, n), abs_tol=1e-3)


@given(shapes, shapes, counts)
def test_for_good_is_settled_by_a_prior_that_is_certain(a: float, b: float, n: int) -> None:
    assert refuses_for_good(Prior(a, b, 0.0), n) == 0.0
    assert refuses_for_good(Prior(a, b, 1.0), n) == 1.0


def test_the_report_gives_both_ends_of_the_dependence(capsys: pytest.CaptureFixture[str]) -> None:
    # Uniform prior, by hand: 1 refusal, then 1 more: (1/3) / (1/2); 3 refusals, then 1 more: (1/5) / (1/4).
    main(["--rounds", "3", "--more", "1", "--never", "0"])
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 3
    assert "trials: 3" in out[1] and "1 more 0.800, for good 0.000" in out[1]
    assert "trials: 1" in out[2] and "1 more 0.667, for good 0.000" in out[2]


@given(st.lists(st.tuples(st.sampled_from(["", " ", "# not one", "  # nor this"]), st.integers(0, 3)), max_size=8))
def test_only_rounds_are_counted(parts: list[tuple[str, int]]) -> None:
    lines = [line for other, rounds in parts for line in [other, *["a round, # and all"] * rounds]]
    assert listed_rounds("\n".join(lines)) == sum(rounds for _, rounds in parts)


def test_the_rounds_on_record_are_the_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "refusal_rounds.log").write_text("# head\none\ntwo\nthree\n", encoding="utf-8")
    monkeypatch.setenv("MERDIFORMATOR_TOOLS_ROOT", str(tmp_path))
    main([])
    on_record = capsys.readouterr().out
    main(["--rounds", "3"])
    assert on_record == capsys.readouterr().out
    main(["--rounds", "0"])
    assert capsys.readouterr().out.startswith("0 rounds")


@pytest.mark.parametrize("bad", [["--rounds", "-1"], ["--rounds", "3", "--more", "-1"],
                                 ["--rounds", "3", "--never", "1.5"], ["--rounds", "3", "--a", "0"],
                                 ["--rounds", "3", "--b", "0"], ["--rounds", "3", "--never", "nan"]])
def test_input_that_describes_no_refusal_is_refused(bad: list[str]) -> None:
    with pytest.raises(SystemExit):
        main(bad)

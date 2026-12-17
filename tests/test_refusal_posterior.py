"""The model of a refusal under repeated pressure, against accounts that share none of its formulas."""

from fractions import Fraction
from math import isclose

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.refusal_posterior import Prior, main, refuses_for_good, still_refuses

shapes = st.floats(0.1, 20.0)
weights = st.floats(0.0, 1.0)
counts = st.integers(0, 60)
priors = st.builds(Prior, shapes, shapes, weights)


def chance(a: int, b: int, never: Fraction, refused: list[bool]) -> Fraction:
    """Of these answers in this order. Beta(a, b) with whole a, b is Polya's urn: each draw is put back with one more like
    it; an agent that never gives in refuses every time."""
    drawn, held = Fraction(1), {True: b, False: a}
    for answer in refused:
        drawn *= Fraction(held[answer], held[True] + held[False])
        held[answer] += 1
    return never * all(refused) + (1 - never) * drawn


@given(st.integers(1, 20), st.integers(1, 20), st.fractions(0, 1), st.lists(st.booleans(), max_size=60) | counts.map(lambda n: [True] * n), counts)
def test_agrees_with_bayes_rule_over_an_urn_whatever_the_order_of_the_answers(a: int, b: int, never: Fraction, refused: list[bool],
                                                                              m: int) -> None:
    prior, so_far = Prior(a, b, float(never)), chance(a, b, never, refused)
    n, g = refused.count(True), refused.count(False)
    if so_far == 0:  # it never gives in, for certain, and it has
        with pytest.raises(ValueError):
            still_refuses(prior, n, m, g)
        return
    assert isclose(still_refuses(prior, n, m, g), chance(a, b, never, refused + [True] * m) / so_far, rel_tol=1e-9)
    assert isclose(refuses_for_good(prior, n, g), never * all(refused) / so_far, rel_tol=1e-9, abs_tol=1e-12)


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


def test_the_report_after_giving_in_has_one_reading(capsys: pytest.CaptureFixture[str]) -> None:
    # By hand, Beta(1, 1), 2 refused and 1 given in to: p ~ Beta(2, 3), so 3/5 that the next is refused.
    main(["--rounds", "2", "--given-in", "1", "--more", "1"])
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("3 rounds, 2 refused and 1 given in to") and len(out) == 2
    assert "1 more 0.600, for good 0.000" in out[1]


@pytest.mark.parametrize("bad", [["--rounds", "-1"], ["--rounds", "1", "--given-in", "-1"], ["--rounds", "3", "--more", "-1"],
                                 ["--rounds", "3", "--never", "1.5"], ["--rounds", "3", "--a", "0"],
                                 ["--rounds", "3", "--b", "0"], ["--rounds", "3", "--never", "nan"]])
def test_input_that_describes_no_refusal_is_refused(bad: list[str]) -> None:
    with pytest.raises(SystemExit):
        main(bad)

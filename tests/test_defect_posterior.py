"""The Gamma-Poisson model of the rework loop."""

from math import exp, factorial, inf, isclose, lgamma, log, nextafter

from hypothesis import example, given, strategies as st
import pytest

from merdiformator_tools.defect_posterior import (Gamma, borel_cdf, criteria, long_tail_threshold, main, multiplier,
                                                  parse_prior, posterior, regularized_gamma)

shapes = st.floats(0.05, 80.0)
rates = st.floats(0.05, 80.0)


def erlang_cdf(k: int, x: float) -> float:
    """For integer shape k: P(k, x) = 1 - sum_{j<k} e^-x x^j / j!."""
    return 1.0 - sum(exp(-x) * x**j / factorial(j) for j in range(k))


@given(st.integers(1, 40), st.floats(0.0, 120.0))
def test_matches_the_erlang_cdf_for_integer_shapes(k: int, x: float) -> None:
    assert isclose(regularized_gamma(k, x), erlang_cdf(k, x), abs_tol=1e-10)


@given(shapes, st.floats(0.0, 200.0), st.floats(0.001, 5.0))
def test_the_cdf_rises_within_zero_and_one(a: float, x: float, step: float) -> None:
    low, high = regularized_gamma(a, x), regularized_gamma(a, x + step)
    assert -1e-12 <= low <= high + 1e-12 <= 1 + 2e-12


@given(st.floats(0.0, 50.0))
def test_shape_one_is_the_exponential(x: float) -> None:
    assert isclose(regularized_gamma(1.0, x), 1 - exp(-x), abs_tol=1e-12)


@example(0.05, 0.05, 0.5)
@given(shapes, rates, st.floats(0.5, 0.99))
def test_the_interval_ends_are_the_smallest_floats_reaching_their_tails(shape: float, rate: float,
                                                                        level: float) -> None:
    model = Gamma(shape, rate)
    low, high = model.interval(level)
    assert 0.0 <= low <= high
    tail = (1 - level) / 2
    for end, q in ((low, tail), (high, 1 - tail)):
        assert model.cdf(end) >= q - 1e-12
        assert model.cdf(nextafter(end, 0.0)) < q + 1e-12


@given(shapes, rates, st.lists(st.integers(0, 4), max_size=30), st.integers(0, 30))
def test_updating_one_delivery_at_a_time_equals_updating_at_once(shape: float, rate: float,
                                                                   breaks: list[int], cut: int) -> None:
    prior = Gamma(shape, rate)
    step = prior
    for b in breaks:
        step = posterior(step, 1, b)
    at_once = posterior(prior, len(breaks), sum(breaks))
    assert isclose(step.shape, at_once.shape, rel_tol=1e-12) and isclose(step.rate, at_once.rate, rel_tol=1e-12)
    first, rest = breaks[:cut], breaks[cut:]
    twice = posterior(posterior(prior, len(first), sum(first)), len(rest), sum(rest))
    assert isclose(twice.shape, at_once.shape, rel_tol=1e-12) and isclose(twice.rate, at_once.rate, rel_tol=1e-12)


@given(st.integers(1, 60), st.data())
def test_more_breaks_never_make_the_loop_look_better(n: int, data: st.DataObject) -> None:
    k = data.draw(st.integers(0, 3 * n))
    prior = Gamma(0.5, 0.001)
    assert posterior(prior, n, k + 1).cdf(1.0) <= posterior(prior, n, k).cdf(1.0) + 1e-12


@given(st.floats(0.0, 0.999))
def test_the_multiplier_is_the_sum_of_the_loop(r: float) -> None:
    series = sum(r**i for i in range(20000))
    assert isclose(multiplier(r), series, rel_tol=1e-6) or r > 0.99


def test_the_multiplier_is_unbounded_from_one_breaks_per_delivery() -> None:
    assert multiplier(1.0) == inf and multiplier(2.5) == inf and multiplier(0.0) == 1.0
    with pytest.raises(ValueError):
        multiplier(-0.1)


def test_a_session_of_8_deliveries_and_5_breaks(capsys: pytest.CaptureFixture[str]) -> None:
    main(["--deliveries", "8", "--breaks", "5", "--prior", "vague=0.5,0.001"])
    out = capsys.readouterr().out.splitlines()
    after = next(row for row in out if row.startswith("vague after"))
    assert after.startswith("vague after: Gamma(5.5, 8.001); mean r 0.69")
    assert "work per task 3.20x" in after
    claims = out[out.index(after) + 1:]
    assert [c.split()[2] for c in claims] == ["breaks-most", "rounds", "endless", "long-tail"]


def test_invalid_input_is_refused() -> None:
    for bad in ((0, 1), (1, 0), (-1, 1)):
        with pytest.raises(ValueError):
            Gamma(*bad)
    with pytest.raises(ValueError):
        posterior(Gamma(1, 1), -1, 0)
    with pytest.raises(ValueError):
        Gamma(1, 1).interval(1.0)
    for bad_prior in ("1,1", "x=1", "x=a,b", "=1,1", "x=0,1"):
        with pytest.raises(Exception):
            parse_prior(bad_prior)
    for argv in (["--deliveries", "-1", "--breaks", "1"], ["--deliveries", "3", "--breaks", "1", "--level", "0"]):
        with pytest.raises(SystemExit):
            main(argv)


def test_the_long_tail_of_one_round_is_the_old_criterion() -> None:
    # The median task takes more than one round iff P(a delivery breaks nothing) = e^-r < 1/2.
    assert isclose(long_tail_threshold(1), log(2.0), rel_tol=1e-12)
    assert isclose(criteria(2.0, 3)[0].threshold, long_tail_threshold(1), rel_tol=1e-12)


@given(st.floats(0.01, 0.9))
def test_the_rounds_of_a_task_are_borel_with_mean_one_over_one_minus_r(r: float) -> None:
    # The tail falls like exp(-n (r - 1 - ln r)): enough terms that what is left is below 1e-9.
    count = int(40 / (r - 1 - log(r))) + 50
    terms = [exp(-r * n + (n - 1) * log(r * n) - lgamma(n + 1)) for n in range(1, count)]
    assert isclose(sum(terms), 1.0, abs_tol=1e-6)
    assert isclose(sum(n * p for n, p in enumerate(terms, 1)), multiplier(r), rel_tol=1e-4)
    assert isclose(borel_cdf(r, 25), sum(terms[:25]), rel_tol=1e-12)


@given(st.integers(1, 30))
def test_the_long_tail_threshold_is_the_median(rounds: int) -> None:
    t = long_tail_threshold(rounds)
    assert borel_cdf(t, rounds) < 0.5 <= borel_cdf(nextafter(t, 0.0), rounds)
    assert long_tail_threshold(rounds + 1) > t


@given(st.floats(1.0, 50.0), st.floats(1.0, 50.0))
def test_more_rounds_ask_for_a_higher_rate(a: float, b: float) -> None:
    low, high = sorted((a, b))
    assert criteria(low, 3)[1].threshold <= criteria(high, 3)[1].threshold < 1.0
    assert criteria(1.0, 3)[1].threshold == 0.0  # one round is every task: certain
    assert multiplier(criteria(a, 3)[1].threshold) == pytest.approx(a)


def test_criteria_refuse_what_is_not_a_task() -> None:
    with pytest.raises(ValueError):
        criteria(0.5, 3)
    with pytest.raises(ValueError):
        long_tail_threshold(0)
    for argv in (["--deliveries", "3", "--breaks", "1", "--rounds", "0.9"],
                 ["--deliveries", "3", "--breaks", "1", "--tail-rounds", "0"]):
        with pytest.raises(SystemExit):
            main(argv)

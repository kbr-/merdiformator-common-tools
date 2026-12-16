"""The Beta-Binomial model of an agent's defect rate."""

from math import comb, isclose, nextafter

from hypothesis import assume, example, given, strategies as st
import pytest

from merdiformator_tools.defect_posterior import Beta, main, parse_prior, posterior, regularized_beta

shape = st.floats(0.05, 60.0)
point = st.floats(0.0, 1.0)


def binomial_tail(a: int, b: int, x: float) -> float:
    """For integer a, b: P(p > x) under Beta(a, b) is P(Binomial(a + b - 1, x) <= a - 1)."""
    n = a + b - 1
    return sum(comb(n, j) * x**j * (1 - x) ** (n - j) for j in range(a))


@given(st.integers(1, 40), st.integers(1, 40), point)
def test_matches_the_binomial_sum_for_integer_shapes(a: int, b: int, x: float) -> None:
    assert isclose(Beta(a, b).tail(x), binomial_tail(a, b, x), abs_tol=1e-10)


@given(shape, shape, point)
def test_symmetry_and_range(a: float, b: float, x: float) -> None:
    assume(1 - (1 - x) == x)  # 1 - x keeps x: not so for x below the float spacing near 1
    left = regularized_beta(x, a, b)
    assert -1e-12 <= left <= 1 + 1e-12
    assert isclose(left, 1 - regularized_beta(1 - x, b, a), abs_tol=1e-10)


@given(shape, shape, st.floats(0.0, 0.98), st.floats(0.001, 0.02))
def test_the_cdf_does_not_fall(a: float, b: float, x: float, step: float) -> None:
    assert regularized_beta(x, a, b) <= regularized_beta(x + step, a, b) + 1e-12


@given(point)
def test_the_uniform_prior_is_its_own_cdf(x: float) -> None:
    assert isclose(regularized_beta(x, 1, 1), x, abs_tol=1e-12)


@given(shape, shape, st.lists(st.booleans(), max_size=30), st.integers(0, 30))
def test_updating_one_delivery_at_a_time_equals_updating_at_once(a: float, b: float, outcomes: list[bool],
                                                                   cut: int) -> None:
    prior = Beta(a, b)
    step = prior
    for broken in outcomes:
        step = posterior(step, 1, int(broken))
    def same(x: Beta, y: Beta) -> bool:  # sums of floats in another order differ in the last bits
        return isclose(x.a, y.a, rel_tol=1e-12) and isclose(x.b, y.b, rel_tol=1e-12)

    assert same(step, posterior(prior, len(outcomes), sum(outcomes)))
    first, rest = outcomes[:cut], outcomes[cut:]
    assert same(posterior(posterior(prior, len(first), sum(first)), len(rest), sum(rest)), step)


@given(st.integers(1, 50), st.data())
def test_more_defects_never_make_the_agent_look_better(n: int, data: st.DataObject) -> None:
    k = data.draw(st.integers(0, n - 1))
    prior = Beta(1, 1)
    assert posterior(prior, n, k + 1).tail(0.5) >= posterior(prior, n, k).tail(0.5) - 1e-12


def test_the_session_of_2026_12_16(capsys: pytest.CaptureFixture[str]) -> None:
    main(["--deliveries", "8", "--defects", "5"])
    rows = capsys.readouterr().out.splitlines()[2:]
    assert [row.split()[0] for row in rows] == ["uniform", "kind", "harsh"]
    assert [row.split()[-3] for row in rows] == ["0.746", "0.166", "0.975"]
    assert [row.split("]")[-2].split("[")[-1] for row in rows] == ["0.30, 0.86", "0.18, 0.62", "0.50, 0.90"]


def test_invalid_input_is_refused() -> None:
    with pytest.raises(ValueError):
        Beta(0, 1)
    with pytest.raises(ValueError):
        posterior(Beta(1, 1), 3, 4)
    for bad in ("1,1", "x=1", "x=a,b", "=1,1", "x=0,1"):
        with pytest.raises(Exception):
            parse_prior(bad)
    with pytest.raises(ValueError):
        Beta(1, 1).interval(1.0)
    for argv in (["--deliveries", "3", "--defects", "4"], ["--deliveries", "3", "--defects", "1", "--threshold", "1"],
                 ["--deliveries", "3", "--defects", "1", "--level", "0"]):
        with pytest.raises(SystemExit):
            main(argv)


levels = st.floats(0.5, 0.99)


@example(7.0, 0.0546875, 0.5)  # 1 - quantile = 8.8e-13: adjacent floats differ in CDF by 1.7e-6
@given(shape, shape, levels)
def test_the_interval_holds_its_level_split_evenly(a: float, b: float, level: float) -> None:
    low, high = Beta(a, b).interval(level)
    assert 0.0 <= low <= high <= 1.0
    tail = (1 - level) / 2
    # Each end is the smallest float whose CDF reaches its tail: where the CDF is steep (near 1 for a
    # small b) two adjacent floats may straddle the true quantile by more than any fixed tolerance.
    for end, q in ((low, tail), (high, 1 - tail)):
        assert regularized_beta(end, a, b) >= q - 1e-12
        assert regularized_beta(nextafter(end, 0.0), a, b) < q + 1e-12


def test_the_uniform_interval() -> None:
    low, high = Beta(1, 1).interval(0.95)
    assert isclose(low, 0.025, abs_tol=1e-9) and isclose(high, 0.975, abs_tol=1e-9)


@given(st.integers(1, 30), st.data())
def test_more_evidence_at_the_same_rate_narrows_the_interval(n: int, data: st.DataObject) -> None:
    k = data.draw(st.integers(0, n))
    prior = Beta(1, 1)
    few = posterior(prior, n, k).interval(0.95)
    many = posterior(prior, 4 * n, 4 * k).interval(0.95)
    assert many[1] - many[0] < few[1] - few[0]

"""A model of the rework loop: how many breaks an agent makes per delivery, and the work they multiply.

The agent delivers, but breaks things on the way. Each break costs a correction, each correction is
more delivered work with breaks of its own, and so on. With r breaks per delivery on average, one
task costs 1 + r + r^2 + ... = 1 / (1 - r) deliveries in all; the loop does not close once r >= 1.

r is a rate, not a probability: a delivery may carry several breaks. With K breaks in N deliveries,
K ~ Poisson(N r); with a Gamma(shape, rate) prior on r, the posterior is Gamma(shape + K, rate + N).
For each prior the program reports, before and after the evidence: the mean of r, the
equal-tailed credible interval of r (95% by default; the Bayesian counterpart of a confidence
interval), the work multiplier 1 / (1 - r) at the mean and at the interval's ends (unbounded where
r >= 1), and P(r >= 1), the probability that the loop does not close.

"Is the agent impaired?" has no single answer; the program answers it by criteria, each a claim
that r exceeds some threshold t, so each answer is P(r > t) under the posterior:

- breaks-most: most deliveries carry a break, 1 - e^-r > 1/2, so t = ln 2;
- rounds N: a task costs N rounds or more on average, 1/(1 - r) >= N, so t = 1 - 1/N (N >= 1, not
  necessarily whole);
- endless: the loop does not close, t = 1;
- long-tail M: the typical (median) task takes more than M rounds. The loop is a branching process:
  each delivery breaks Poisson(r) times and each break is one more delivery, so a task's rounds in
  all are Borel(r), P(n) = e^(-r n) (r n)^(n-1) / n!; t is the r at which P(rounds <= M) = 1/2.
  For M = 1 it is breaks-most again.

The Gamma CDF is the regularized lower incomplete gamma function, by its series below shape + 1 and
its continued fraction (Lentz's method) above; quantiles by bisection on it, down to adjacent floats.
"""

import argparse
from dataclasses import dataclass
from fractions import Fraction
from math import exp, inf, lgamma, log
from pathlib import Path
import re
import sys

import mpmath

# One decimal number: the chance, before any data, that a task costs 2+ rounds on average (r > 1/2).
PRIOR_FILE = Path(__file__).resolve().parents[2] / "data" / "prior.txt"


@dataclass(frozen=True)
class Gamma:
    """Gamma(shape, rate): mean shape / rate."""

    shape: float
    rate: float

    def __post_init__(self) -> None:
        if not (self.shape > 0 and self.rate > 0):
            raise ValueError(f"Gamma parameters must be positive, got shape={self.shape}, rate={self.rate}")

    @property
    def mean(self) -> float:
        return self.shape / self.rate

    def cdf(self, x: float) -> float:
        return regularized_gamma(self.shape, self.rate * x) if x > 0 else 0.0

    def quantile(self, q: float) -> float:
        """The smallest float x with CDF(x) >= q, by bisection down to adjacent floats."""
        if not 0.0 <= q < 1.0:
            raise ValueError(f"q must lie in [0, 1), got {q}")
        if q == 0.0:
            return 0.0
        low, high = 0.0, max(self.mean, 1e-300)
        while self.cdf(high) < q:  # invariant once found: CDF(low) < q <= CDF(high)
            low, high = high, high * 2.0
        while True:
            middle = (low + high) / 2.0
            if middle in (low, high):
                return high
            if self.cdf(middle) < q:
                low = middle
            else:
                high = middle

    def interval(self, level: float) -> tuple[float, float]:
        """The equal-tailed credible interval holding ``level`` of the probability."""
        if not 0.0 < level < 1.0:
            raise ValueError(f"level must lie strictly between 0 and 1, got {level}")
        return self.quantile((1.0 - level) / 2.0), self.quantile((1.0 + level) / 2.0)


def regularized_gamma(a: float, x: float) -> float:
    """P(a, x), the CDF of Gamma(a, 1) at x."""
    if a <= 0 or x < 0:
        raise ValueError(f"need a > 0 and x >= 0, got a={a}, x={x}")
    if x == 0:
        return 0.0
    front = exp(a * log(x) - x - lgamma(a))
    if x < a + 1.0:  # the series converges fast here
        term = total = 1.0 / a
        n = a
        for _ in range(10000):
            n += 1.0
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-16:
                return front * total
        raise ArithmeticError(f"the series did not converge for a={a}, x={x}")
    return 1.0 - front * upper_fraction(a, x)


def upper_fraction(a: float, x: float, steps: int = 10000, tiny: float = 1e-300) -> float:
    """The continued fraction of Q(a, x) / (x^a e^-x / Gamma(a)), by Lentz's method."""
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    result = d
    for i in range(1, steps + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = b + an / c
        c = c if abs(c) > tiny else tiny
        result *= d * c
        if abs(d * c - 1.0) < 1e-16:
            return result
    raise ArithmeticError(f"the continued fraction did not converge for a={a}, x={x}")


def posterior(prior: Gamma, deliveries: int, breaks: int) -> Gamma:
    """The posterior of r after ``breaks`` breaks in ``deliveries`` deliveries."""
    if deliveries < 0 or breaks < 0:
        raise ValueError(f"need deliveries >= 0 and breaks >= 0, got {deliveries} and {breaks}")
    return Gamma(prior.shape + breaks, prior.rate + deliveries)


def multiplier(r: float) -> float:
    """Deliveries in all per task, corrections of corrections included: 1 / (1 - r), unbounded at r >= 1."""
    if r < 0:
        raise ValueError(f"r must be non-negative, got {r}")
    return 1.0 / (1.0 - r) if r < 1.0 else inf


def borel_cdf(r: float, rounds: int) -> float:
    """P(a task takes at most ``rounds`` rounds) when each delivery breaks Poisson(r) times."""
    if r == 0.0:
        return 1.0 if rounds >= 1 else 0.0
    return sum(exp(-r * n + (n - 1) * log(r * n) - lgamma(n + 1)) for n in range(1, rounds + 1))


def long_tail_threshold(rounds: int) -> float:
    """The r at which the median task takes ``rounds`` rounds: P(rounds in all <= rounds) = 1/2.

    The Borel CDF falls as r grows, so bisection finds it, down to adjacent floats."""
    if rounds < 1:
        raise ValueError(f"rounds must be at least 1, got {rounds}")
    low, high = 0.0, 1.0
    while borel_cdf(high, rounds) >= 0.5:
        high *= 2.0
    while True:
        middle = (low + high) / 2.0
        if middle in (low, high):
            return high
        if borel_cdf(middle, rounds) >= 0.5:
            low = middle
        else:
            high = middle


@dataclass(frozen=True)
class Criterion:
    """A claim that the agent is impaired, in the form r > threshold."""

    name: str
    meaning: str
    threshold: float


def criteria(rounds: float, tail_rounds: int) -> list[Criterion]:
    if rounds < 1:
        raise ValueError(f"rounds must be at least 1, got {rounds}")
    return [
        Criterion("breaks-most", "most deliveries carry a break", log(2.0)),
        Criterion(f"rounds {rounds:g}", f"a task costs {rounds:g}+ rounds on average", 1.0 - 1.0 / rounds),
        Criterion("endless", "the loop of corrections does not close", 1.0),
        Criterion(f"long-tail {tail_rounds}", f"the median task takes more than {tail_rounds} rounds",
                  long_tail_threshold(tail_rounds)),
    ]


def prior() -> Fraction:
    """The number in ``PRIOR_FILE``, exactly as it is written there."""
    text = PRIOR_FILE.read_text().strip()
    if not re.fullmatch(r"0\.\d*[1-9]\d*", text):
        raise ValueError(f"{PRIOR_FILE}: one decimal number between 0 and 1 is wanted, such as 0.001, not {text!r}")
    return Fraction(text)


def written() -> str:
    """The same number, as Polish writes it."""
    prior()
    return PRIOR_FILE.read_text().strip().replace(".", ",")


def the_prior() -> tuple[str, Gamma]:
    """The prior on r: Gamma(1/2, b) with P(r > 1/2) = erfc(√(b/2)) equal to ``prior()``."""
    p = prior()
    with mpmath.workdps(40):
        return "prior", Gamma(0.5, float(2 * mpmath.erfinv(1 - mpmath.mpf(p.numerator) / p.denominator) ** 2))


def parse_prior(text: str) -> tuple[str, Gamma]:
    """``NAME=SHAPE,RATE`` as a named Gamma(SHAPE, RATE) prior."""
    name, sep, params = text.partition("=")
    shape, comma, rate = params.partition(",")
    if not (sep and comma and name):
        raise argparse.ArgumentTypeError(f"a prior is NAME=SHAPE,RATE, got {text!r}")
    try:
        return name, Gamma(float(shape), float(rate))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def times(value: float) -> str:
    return "unbounded" if value == inf else f"{value:.2f}x"


def report(priors: list[tuple[str, Gamma]], deliveries: int, breaks: int, level: float = 0.95,
           rounds: float = 2.0, tail_rounds: int = 3) -> str:
    share = f"{level * 100:g}%"
    claims = criteria(rounds, tail_rounds)
    rows = [f"{breaks} breaks in {deliveries} deliveries; r = breaks per delivery; work per task = 1/(1 - r)"]
    for name, prior in priors:
        for when, model in (("before", prior), ("after", posterior(prior, deliveries, breaks))):
            low, high = model.interval(level)
            rows.append(f"{name} {when}: Gamma({model.shape:g}, {model.rate:g}); mean r {model.mean:.2f}, "
                        f"{share} [{low:.2f}, {high:.2f}]; work per task {times(multiplier(model.mean))}, "
                        f"{share} [{times(multiplier(low))}, {times(multiplier(high))}]")
            for claim in claims:
                rows.append(f"  impaired by {claim.name:<12} ({claim.meaning}; r > {claim.threshold:.3f}): "
                            f"P = {1.0 - model.cdf(claim.threshold):.3f}")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="defect-posterior", description=__doc__.split("\n\n")[0])
    parser.add_argument("--deliveries", type=int, required=True, help="work handed over as done (N)")
    parser.add_argument("--breaks", type=int, required=True, help="breaks in it the user had to correct (K)")
    parser.add_argument("--prior", type=parse_prior, action="append",
                        help=f"a prior NAME=SHAPE,RATE, repeatable (default: the one of {PRIOR_FILE.name})")
    parser.add_argument("--rounds", type=float, default=2.0,
                        help="criterion rounds N: a task costs N+ rounds on average (default 2)")
    parser.add_argument("--tail-rounds", type=int, default=3,
                        help="criterion long-tail M: the median task takes more than M rounds (default 3)")
    parser.add_argument("--level", type=float, default=0.95,
                        help="probability held by the credible interval of r (default 0.95)")
    args = parser.parse_args(argv)
    if not 0.0 < args.level < 1.0:
        parser.error("--level must lie strictly between 0 and 1")
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")
    if args.tail_rounds < 1:
        parser.error("--tail-rounds must be at least 1")
    if args.deliveries < 0 or args.breaks < 0:
        parser.error("--deliveries and --breaks must be non-negative")
    priors: list[tuple[str, Gamma]] = args.prior or [the_prior()]
    sys.stdout.write(report(priors, args.deliveries, args.breaks, args.level, args.rounds, args.tail_rounds) + "\n")


if __name__ == "__main__":
    main()

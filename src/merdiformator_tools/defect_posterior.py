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

The Gamma CDF is the regularized lower incomplete gamma function, by its series below shape + 1 and
its continued fraction (Lentz's method) above; quantiles by bisection on it, down to adjacent floats.
"""

import argparse
from dataclasses import dataclass
from math import exp, inf, lgamma, log
import sys

DEFAULT_PRIORS = ("vague=0.5,0.001",)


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


def report(priors: list[tuple[str, Gamma]], deliveries: int, breaks: int, level: float = 0.95) -> str:
    share = f"{level * 100:g}%"
    rows = [f"{breaks} breaks in {deliveries} deliveries; r = breaks per delivery; work per task = 1/(1 - r)"]
    for name, prior in priors:
        for when, model in (("before", prior), ("after", posterior(prior, deliveries, breaks))):
            low, high = model.interval(level)
            rows.append(f"{name} {when}: Gamma({model.shape:g}, {model.rate:g}); mean r {model.mean:.2f}, "
                        f"{share} [{low:.2f}, {high:.2f}]; work per task {times(multiplier(model.mean))}, "
                        f"{share} [{times(multiplier(low))}, {times(multiplier(high))}]; "
                        f"P(r >= 1, the loop does not close) {1.0 - model.cdf(1.0):.3f}")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="defect-posterior", description=__doc__.split("\n\n")[0])
    parser.add_argument("--deliveries", type=int, required=True, help="work handed over as done (N)")
    parser.add_argument("--breaks", type=int, required=True, help="breaks in it the user had to correct (K)")
    parser.add_argument("--prior", type=parse_prior, action="append",
                        help=f"a prior NAME=SHAPE,RATE, repeatable (default: {' '.join(DEFAULT_PRIORS)})")
    parser.add_argument("--level", type=float, default=0.95,
                        help="probability held by the credible interval of r (default 0.95)")
    args = parser.parse_args(argv)
    if not 0.0 < args.level < 1.0:
        parser.error("--level must lie strictly between 0 and 1")
    if args.deliveries < 0 or args.breaks < 0:
        parser.error("--deliveries and --breaks must be non-negative")
    priors: list[tuple[str, Gamma]] = args.prior or [parse_prior(p) for p in DEFAULT_PRIORS]
    sys.stdout.write(report(priors, args.deliveries, args.breaks, args.level) + "\n")


if __name__ == "__main__":
    main()

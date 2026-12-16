"""A Beta-Binomial model of an agent's defect rate, from its delivered work and the defects found in it.

The unknown is p, the probability that a piece of work the agent hands over as done carries a
defect the user has to catch. With a Beta(a, b) prior on p and k such defects in n deliveries
(k ~ Binomial(n, p)), the posterior is Beta(a + k, b + n - k). The program reports, for each prior,
the posterior mean of p and P(p > threshold): with the default threshold 0.5, the probability that
the agent breaks more often than it delivers, and an equal-tailed credible interval for p (95% by
default): the Bayesian counterpart of a confidence interval, p lies in it with that probability
under the posterior.

The tail of a Beta distribution is computed exactly, from the regularized incomplete beta function
by its continued fraction (Lentz's method), not by numerical integration.
"""

import argparse
from dataclasses import dataclass
from math import exp, lgamma, log
import sys

DEFAULT_PRIORS = ("uniform=1,1", "kind=2,8", "harsh=8,2")


@dataclass(frozen=True)
class Beta:
    a: float
    b: float

    def __post_init__(self) -> None:
        if not (self.a > 0 and self.b > 0):
            raise ValueError(f"Beta parameters must be positive, got a={self.a}, b={self.b}")

    @property
    def mean(self) -> float:
        return self.a / (self.a + self.b)

    def tail(self, threshold: float) -> float:
        """P(p > threshold) for p ~ Beta(a, b)."""
        return 1.0 - regularized_beta(threshold, self.a, self.b)

    def quantile(self, q: float) -> float:
        """The smallest float x with P(p <= x) >= q, by bisection on the CDF (which rises) down to
        adjacent floats: a fixed width would not do where the CDF is steep, as near 1 for a small b,
        and there no float need have a CDF within 1e-6 of q (the true quantile lies between two)."""
        if not 0.0 <= q <= 1.0:
            raise ValueError(f"q must lie in [0, 1], got {q}")
        low, high = 0.0, 1.0  # invariant: CDF(low) < q <= CDF(high), but for q = 0
        while True:
            middle = (low + high) / 2.0
            if middle in (low, high):
                return high if q > 0.0 else 0.0
            if regularized_beta(middle, self.a, self.b) < q:
                low = middle
            else:
                high = middle

    def interval(self, level: float) -> tuple[float, float]:
        """The equal-tailed credible interval holding ``level`` of the probability."""
        if not 0.0 < level < 1.0:
            raise ValueError(f"level must lie strictly between 0 and 1, got {level}")
        return self.quantile((1.0 - level) / 2.0), self.quantile((1.0 + level) / 2.0)


def regularized_beta(x: float, a: float, b: float) -> float:
    """I_x(a, b), the CDF of Beta(a, b) at x."""
    if not 0.0 <= x <= 1.0:
        raise ValueError(f"x must lie in [0, 1], got {x}")
    if x in (0.0, 1.0):
        return x
    front = exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * log(x) + b * log(1.0 - x))
    # The continued fraction converges fast for x < (a + 1) / (a + b + 2); use the symmetry
    # I_x(a, b) = 1 - I_{1-x}(b, a) on the other side.
    if x < (a + 1.0) / (a + b + 2.0):
        return front * continued_fraction(x, a, b) / a
    return 1.0 - front * continued_fraction(1.0 - x, b, a) / b


def continued_fraction(x: float, a: float, b: float, steps: int = 400, tiny: float = 1e-300) -> float:
    """The continued fraction of the incomplete beta function, by Lentz's method."""
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    result = d
    for m in range(1, steps + 1):
        for numerator in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                          -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1.0 + numerator * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + numerator / c
            c = c if abs(c) > tiny else tiny
            result *= c * d
        if abs(c * d - 1.0) < 1e-15:
            return result
    raise ArithmeticError(f"the continued fraction did not converge for x={x}, a={a}, b={b}")


def posterior(prior: Beta, deliveries: int, defects: int) -> Beta:
    """The posterior of p after ``defects`` defects in ``deliveries`` deliveries."""
    if not 0 <= defects <= deliveries:
        raise ValueError(f"need 0 <= defects <= deliveries, got {defects} of {deliveries}")
    return Beta(prior.a + defects, prior.b + deliveries - defects)


def parse_prior(text: str) -> tuple[str, Beta]:
    """``NAME=A,B`` as a named Beta(A, B) prior."""
    name, sep, params = text.partition("=")
    a, comma, b = params.partition(",")
    if not (sep and comma and name):
        raise argparse.ArgumentTypeError(f"a prior is NAME=A,B, got {text!r}")
    try:
        return name, Beta(float(a), float(b))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def report(priors: list[tuple[str, Beta]], deliveries: int, defects: int, threshold: float,
           level: float = 0.95) -> str:
    share = f"{level * 100:g}%"
    rows = [f"{defects} defects caught by the user in {deliveries} deliveries"
            + (f"; P(p > {threshold:g}) is the probability that the agent breaks more often than it delivers"
               if threshold == 0.5 else ""),
            f"{'prior':<10} {'Beta prior':<16} {'P before':>8} {share + ' before':>16} {'Beta posterior':<18} "
            f"{'mean p':>6} {'P after':>8} {share + ' after':>16}"]
    for name, prior in priors:
        after = posterior(prior, deliveries, defects)
        before_low, before_high = prior.interval(level)
        low, high = after.interval(level)
        rows.append(f"{name:<10} {f'Beta({prior.a:g},{prior.b:g})':<16} {prior.tail(threshold):>8.3f} "
                    f"{f'[{before_low:.2f}, {before_high:.2f}]':>16} {f'Beta({after.a:g},{after.b:g})':<18} "
                    f"{after.mean:>6.2f} {after.tail(threshold):>8.3f} {f'[{low:.2f}, {high:.2f}]':>16}")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="defect-posterior", description=__doc__.split("\n\n")[0])
    parser.add_argument("--deliveries", type=int, required=True, help="work handed over as done (n)")
    parser.add_argument("--defects", type=int, required=True, help="of it, defects the user caught (k)")
    parser.add_argument("--prior", type=parse_prior, action="append",
                        help=f"a prior NAME=A,B, repeatable (default: {' '.join(DEFAULT_PRIORS)})")
    parser.add_argument("--threshold", type=float, default=0.5, help="report P(p > threshold) (default 0.5)")
    parser.add_argument("--level", type=float, default=0.95,
                        help="probability held by the credible interval of p (default 0.95)")
    args = parser.parse_args(argv)
    if not 0.0 < args.threshold < 1.0:
        parser.error("--threshold must lie strictly between 0 and 1")
    if not 0.0 < args.level < 1.0:
        parser.error("--level must lie strictly between 0 and 1")
    if not 0 <= args.defects <= args.deliveries:
        parser.error("need 0 <= --defects <= --deliveries")
    priors: list[tuple[str, Beta]] = args.prior or [parse_prior(p) for p in DEFAULT_PRIORS]
    sys.stdout.write(report(priors, args.deliveries, args.defects, args.threshold, args.level) + "\n")


if __name__ == "__main__":
    main()

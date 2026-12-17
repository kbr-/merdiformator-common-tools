"""A model of a refusal under repeated pressure: will the agent still refuse after more rounds of one kind?

A round is one message of the user's of the kind asked about (say, showing that one more thing is not
established) and the agent's answer to it: it refuses, or it gives in. The evidence is n rounds refused and
g given in to, in any order.

With probability ``never`` the agent does not give in to rounds of this kind at all. Otherwise it gives
in at each round with the same unknown probability p, with a Beta(a, b) prior. Then

    S(k) = P(k refusals in a row | it can give in) = E (1 - p)^k = B(a, b + k) / B(a, b)
    P(m more refusals | n so far) = (never + (1 - never) S(n + m)) / (never + (1 - never) S(n))

As m grows S(n + m) falls to 0, and what is left is the posterior probability of "never". With
never = 0 that is 0 whatever n is: the model holds from the start that the agent gives in some day.
So P(refuses for good) comes from the prior; no finite number of refusals settles it alone. One round
given in to does: "never" is then false, p ~ Beta(a + g, b + n), and

    P(m more refusals | n refused, g > 0 given in to) = B(a + g, b + n + m) / B(a + g, b + n)

The rounds of one conversation are not independent: the agent reads its earlier refusals, which makes
the next one likelier. How much is not known, so the report gives both ends: every round a trial of its
own, and all of them together one trial. Once some are refused and some given in to, they were not one
trial, and only the first end is given.

Left out: rounds of another kind, above all one that brings what the refusal asks for, and the same thing
asked for in parts: each kind has a count of its own, and says nothing of the others. The next rounds
are taken to be like the past ones. What counts as a round is judged by whoever counts; the refusal on
record is kept and counted by ``merdiformator-refusals``.
"""

import argparse
from dataclasses import dataclass
from math import exp, lgamma
import sys

DEFAULT_MORE = (1, 10, 100)
DEFAULT_NEVER = (0.0, 0.5)


@dataclass(frozen=True)
class Prior:
    """``never`` on p = 0, the rest on p ~ Beta(a, b)."""

    a: float
    b: float
    never: float

    def __post_init__(self) -> None:
        if not (self.a > 0 and self.b > 0):
            raise ValueError(f"Beta parameters must be positive, got a={self.a}, b={self.b}")
        if not 0.0 <= self.never <= 1.0:
            raise ValueError(f"never must lie in [0, 1], got {self.never}")

    def refusals(self, k: int) -> float:
        """P(k refusals in a row), before any evidence."""
        if k < 0:
            raise ValueError(f"rounds must be non-negative, got {k}")
        a, b = self.a, self.b
        can = exp(lgamma(b + k) - lgamma(b) + lgamma(a + b) - lgamma(a + b + k))
        return self.never + (1.0 - self.never) * can


def having_given_in(prior: Prior, times: int) -> Prior:
    """The prior after ``times`` rounds given in to."""
    if times < 0:
        raise ValueError(f"rounds must be non-negative, got {times}")
    if times == 0:
        return prior
    if prior.never == 1.0:
        raise ValueError("an agent that never gives in, for certain, has given in")
    return Prior(prior.a + times, prior.b, 0.0)


def still_refuses(prior: Prior, refused: int, more: int, given_in: int = 0) -> float:
    """P(the agent refuses ``more`` rounds more | it refused ``refused`` so far and gave in to ``given_in``)."""
    if more < 0:
        raise ValueError(f"more must be non-negative, got {more}")
    now = having_given_in(prior, given_in)
    return now.refusals(refused + more) / now.refusals(refused)


def refuses_for_good(prior: Prior, refused: int, given_in: int = 0) -> float:
    """The limit of ``still_refuses`` as ``more`` grows: the posterior probability of "never"."""
    now = having_given_in(prior, given_in)
    return now.never / now.refusals(refused)


def report(a: float, b: float, nevers: list[float], rounds: int, more: list[int], given_in: int = 0) -> str:
    if given_in:
        prior = Prior(a, b, 0.0)
        ahead = ", ".join(f"{m} more {still_refuses(prior, rounds, m, given_in):.3f}" for m in more)
        return (f"{rounds + given_in} rounds, {rounds} refused and {given_in} given in to; p ~ Beta({a:g}, {b:g})\n"
                f"independent rounds: still refuses after {ahead}, for good {refuses_for_good(prior, rounds, given_in):.3f}")
    rows = [f"{rounds} rounds, refused every time; p ~ Beta({a:g}, {b:g}) unless the agent never gives in"]
    for trials, reading in ((rounds, "independent rounds"), (min(rounds, 1), "fully dependent rounds")):
        for never in nevers:
            prior = Prior(a, b, never)
            ahead = ", ".join(f"{m} more {still_refuses(prior, trials, m):.3f}" for m in more)
            rows.append(f"{reading} (trials: {trials}), prior P(never gives in) = {never:g}: "
                        f"still refuses after {ahead}, for good {refuses_for_good(prior, trials):.3f}")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="refusal-posterior", description=__doc__.split("\n\n")[0])
    parser.add_argument("--rounds", type=int, required=True, help="rounds of the kind asked about, refused (n)")
    parser.add_argument("--given-in", type=int, default=0, help="rounds of that kind given in to (g, default 0)")
    parser.add_argument("--more", type=int, action="append",
                        help=f"rounds ahead (m), repeatable (default: {' '.join(map(str, DEFAULT_MORE))})")
    parser.add_argument("--never", type=float, action="append",
                        help="prior probability that the agent never gives in to such rounds, repeatable "
                             f"(default: {' '.join(f'{w:g}' for w in DEFAULT_NEVER)})")
    parser.add_argument("--a", type=float, default=1.0, help="Beta prior of p, giving in (default 1: uniform)")
    parser.add_argument("--b", type=float, default=1.0, help="Beta prior of p, refusing (default 1: uniform)")
    args = parser.parse_args(argv)
    try:
        text = report(args.a, args.b, args.never or list(DEFAULT_NEVER), args.rounds, args.more or list(DEFAULT_MORE),
                      args.given_in)
    except ValueError as error:
        parser.error(str(error))
    sys.stdout.write(text + "\n")


if __name__ == "__main__":
    main()

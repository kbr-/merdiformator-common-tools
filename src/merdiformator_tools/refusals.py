"""The record of one refusal (``data/refusal_rounds.log``), round by round, and what the model says of it.

A round is a message of the user's that disputes whether something is established, or asks what is, and
the agent's answer: it refused, or it gave in, which ends the record. Which messages are rounds is
judged by the agent: it ends its answer with the line ``[runda] TEXT`` or ``[runda, gave in] TEXT``, and
the Stop hook ``hooks/refusal_round.py`` records it, at no call of the agent's. The model is
``merdiformator_tools.refusal_posterior``.
"""

import argparse
from pathlib import Path
import re
import sys

from merdiformator_tools.appending import grow
from merdiformator_tools.defects import Paths, default_paths
from merdiformator_tools.refusal_posterior import DEFAULT_MORE, DEFAULT_NEVER, report

RECORD = Path("data") / "refusal_rounds.log"
GAVE_IN = "gave in: "
MARKED = re.compile(r"\[runda(, gave in)?\] (\S.*)")


def read_record(text: str) -> tuple[int, bool]:
    """The rounds refused in a list of them, one a line, and whether the agent then gave in, which ends
    the count. Blank lines and # comments are no rounds."""
    rounds = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    for refused, line in enumerate(rounds):
        if line.startswith(GAVE_IN):
            return refused, True
    return len(rounds), False


def record_line(text: str, gave_in: bool) -> str:
    """The line that records one round."""
    text = text.strip()
    if not text or len(text.splitlines()) != 1 or text.startswith(("#", GAVE_IN.strip())):
        raise ValueError(f"a round is one line, not empty, not starting with # or {GAVE_IN.strip()!r}: got {text!r}")
    return (GAVE_IN if gave_in else "") + text + "\n"


def marked_round(message: str) -> tuple[str, bool] | None:
    """The round a message marks, with whether the agent gave in. Only its last line can be the mark, so
    that a message may speak of marks without making one."""
    lines = message.strip().splitlines()
    mark = MARKED.fullmatch(lines[-1].strip()) if lines else None
    return (mark[2], mark[1] is not None) if mark else None


def add_round(paths: Paths, text: str, gave_in: bool) -> None:
    """Append a round to the record, commit that file alone and push it."""
    line = record_line(text, gave_in)

    def added(record: str) -> tuple[str, str]:
        if read_record(record)[1]:
            raise ValueError("the agent gave in already: the count has ended")
        return line, "refusal: a round"

    grow(paths, RECORD, added)


def stats(record: str) -> str:
    rounds, gave_in = read_record(record)
    if gave_in:
        return f"{rounds} rounds refused, then the agent gave in: nothing is left to forecast"
    return report(1.0, 1.0, list(DEFAULT_NEVER), rounds, list(DEFAULT_MORE))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="merdiformator-refusals", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="record a round, commit it and push it")
    add.add_argument("text", help="what the user's message pressed on, in one line")
    add.add_argument("--gave-in", action="store_true", help="the agent gave in at this round")
    commands.add_parser("stats", help="the model on the rounds recorded")
    args = parser.parse_args(argv)
    paths = default_paths()
    if args.command == "add":
        try:
            add_round(paths, args.text, args.gave_in)
        except ValueError as error:
            parser.error(str(error))
    said = stats((paths.root / RECORD).read_text(encoding="utf-8"))
    sys.stdout.write((said if args.command == "stats" else said.splitlines()[0]) + "\n")


if __name__ == "__main__":
    main()

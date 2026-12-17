"""The log of Claude Code's prompt suggestions (``docs/autocomplete.md``): what it put into the user's mouth, and what the
user said to that.

An entry is ``[A-n] "suggestion" The user: "answer"``. Which suggestions are worth an entry is judged by whoever adds
them: no program sees them.
"""

import argparse
from pathlib import Path
import re
import sys

from merdiformator_tools.appending import grow
from merdiformator_tools.defects import default_paths, next_id, wrapped

LOG = Path("docs") / "autocomplete.md"
ID = re.compile(r"\[A-(\d{4,})\]")


def entry(log: str, suggestion: str, answer: str) -> tuple[str, str]:
    """The entry that comes next in ``log``, and the message of its commit."""
    said, replied = (" ".join(text.split()) for text in (suggestion, answer))
    if not said or not replied or ID.search(said) or ID.search(replied):
        raise ValueError("an entry needs a suggestion and an answer, and neither may hold [A-n]: that marks the log's own entries")
    ident = f"A-{next_id(ID, log):04d}"
    return "\n" + wrapped(f'[{ident}] "{said}" The user: "{replied}"'), f"autocomplete: {ident}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="merdiformator-autocomplete", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    adding = commands.add_parser("add", help="record a suggestion, commit it and push it")
    adding.add_argument("suggestion", help="what it suggested, word for word")
    adding.add_argument("answer", help="what the user said to it")
    args = parser.parse_args(argv)
    try:
        print(grow(default_paths(), LOG, lambda log: entry(log, args.suggestion, args.answer)))
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

"""The log of Claude Code's prompt suggestions (``docs/autocomplete.md``): what it put into the user's mouth, and what the
user said to that.

An entry is ``[A-n] "suggestion" The user: "answer"``, or an award, ``[A-n] 🏆 what for``. Which suggestions are worth an entry is judged by whoever adds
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


SUGGESTION = '"{}" The user: "{}"'
AWARD = "🏆 {}"


def entry(log: str, form: str, *texts: str) -> tuple[str, str]:
    """The entry that comes next in ``log``, ``texts`` put into ``form``, and the message of its commit."""
    said = [" ".join(text.split()) for text in texts]
    if not all(said) or any(ID.search(text) for text in said):
        raise ValueError("no text of an entry may be empty or hold [A-n]: that marks the log's own entries")
    ident = f"A-{next_id(ID, log):04d}"
    return "\n" + wrapped(f"[{ident}] {form.format(*said)}"), f"autocomplete: {ident}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="merdiformator-autocomplete", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    adding = commands.add_parser("add", help="record a suggestion, commit it and push it")
    adding.add_argument("suggestion", help="what it suggested, word for word")
    adding.add_argument("answer", help="what the user said to it")
    awarding = commands.add_parser("award", help="give it a trophy, commit it and push it")
    awarding.add_argument("text", help="which trophy, and what for")
    args = parser.parse_args(argv)
    what = (SUGGESTION, args.suggestion, args.answer) if args.command == "add" else (AWARD, args.text)
    try:
        print(grow(default_paths(), LOG, lambda log: entry(log, *what)))
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

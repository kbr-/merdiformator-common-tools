"""The log of Claude Code's prompt suggestions (``docs/autocomplete.md``): what it put into the user's mouth, and what the
user said to that.

An entry is ``[A-n] "suggestion" The user: "answer"``, appended under the lock of the defects log, committed alone and
pushed. Which suggestions are worth an entry is judged by whoever adds them: no program sees them.
"""

import argparse
from pathlib import Path
import re
import subprocess
import sys
import textwrap

from merdiformator_tools.defects import WIDTH, default_paths, locked, read_text, write_atomically

LOG = Path("docs") / "autocomplete.md"
ID = re.compile(r"\[A-(\d{4,})\]")


def entry(ident: int, suggestion: str, answer: str) -> str:
    """The entry, wrapped only between words, so that what was said can be read back."""
    said = [" ".join(text.split()) for text in (suggestion, answer)]
    if not all(said) or any(ID.search(text) for text in said):
        raise ValueError("an entry needs a suggestion and an answer, and neither may hold [A-n]: that marks the log's own entries")
    return textwrap.fill(f'[A-{ident:04d}] "{said[0]}" The user: "{said[1]}"', WIDTH, initial_indent="- ", subsequent_indent="  ",
                         break_long_words=False, break_on_hyphens=False) + "\n"


def add(root: Path, suggestion: str, answer: str) -> str:
    """Append an entry, commit the log alone and push it; its id."""
    paths = default_paths()
    git = ["git", "-C", str(root)]
    with locked(paths):
        log = read_text(root / LOG)
        ident = max((int(found[1]) for found in ID.finditer(log)), default=0) + 1
        write_atomically(root / LOG, f"{log}\n{entry(ident, suggestion, answer)}")
        subprocess.run([*git, "commit", "-q", "-m", f"autocomplete: A-{ident:04d}", "--", str(LOG)], check=True, timeout=30)
    subprocess.run([*git, "push", "-q", "origin", "HEAD"], check=True, timeout=60)
    return f"A-{ident:04d}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="merdiformator-autocomplete", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    adding = commands.add_parser("add", help="record a suggestion, commit it and push it")
    adding.add_argument("suggestion", help="what it suggested, word for word")
    adding.add_argument("answer", help="what the user said to it")
    args = parser.parse_args(argv)
    try:
        sys.stdout.write(add(default_paths().root, args.suggestion, args.answer) + "\n")
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

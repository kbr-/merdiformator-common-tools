"""The defects log and its counters, changed only through this program.

The global defects log (``docs/defects.md``) and the counters of the rework model
(``data/counters.json``: deliveries N, breaks K) change together or not at all: every change runs
under an exclusive lock (``data/.lock``), writes each file to a temporary one and moves it into
place (``os.replace``), and commits exactly these files. A new defect gets an id ``[D-0001]``, and
the counters record the log's SHA-256, so that a change made around this program is found:
``check`` fails when the log's hash, its ids or the deliveries ledger (``data/deliveries.log``)
disagree with the counters.

Commands (``uv run --project ~/dev/merdiformator-common-tools merdiformator-defects ...``):

- ``add --repo REPO [--reasoning] [--fixed NOTE] TEXT``: a new defect, breaks + 1;
- ``fix SELECTOR NOTE``: an open entry (by id or a unique piece of its text) moves under Fixed;
- ``deliver TEXT``: a piece of work handed over as done, deliveries + 1;
- ``stats``: the rework model on the counters; ``answer``: its one-line answer;
- ``check``: the log, the ledger and the counters agree (exit 1 if not);
- ``init --deliveries N --breaks K --note NOTE``: start the counters from an earlier tally, once.
"""

import argparse
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import time

from merdiformator_tools.defect_posterior import Gamma, criteria, posterior, report

PRIOR = Gamma(0.5, 0.001)
ROUNDS = 2.0
ID = re.compile(r"\[D-(\d{4,})\]")
WIDTH = 100


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def log(self) -> Path:
        return self.root / "docs" / "defects.md"

    @property
    def counters(self) -> Path:
        return self.root / "data" / "counters.json"

    @property
    def ledger(self) -> Path:
        return self.root / "data" / "deliveries.log"

    @property
    def lock(self) -> Path:
        return self.root / "data" / ".lock"

    def protected(self) -> list[Path]:
        return [self.log, self.counters, self.ledger]


def default_paths() -> Paths:
    root = os.environ.get("MERDIFORMATOR_TOOLS_ROOT")
    return Paths(Path(root) if root else Path(__file__).resolve().parents[2])


class Inconsistent(Exception):
    """The log, the ledger and the counters disagree: something changed them around this program."""


@dataclass(frozen=True)
class Counters:
    deliveries: int
    breaks: int
    next_id: int
    seed_deliveries: int
    seed_breaks: int
    seed_note: str
    log_sha256: str

    def to_json(self) -> str:
        return json.dumps({"deliveries": self.deliveries, "breaks": self.breaks, "next_id": self.next_id,
                           "seed": {"deliveries": self.seed_deliveries, "breaks": self.seed_breaks,
                                    "note": self.seed_note},
                           "log_sha256": self.log_sha256}, indent=2, ensure_ascii=False) + "\n"

    @staticmethod
    def from_json(text: str) -> "Counters":
        data = json.loads(text)
        seed = data["seed"]
        return Counters(int(data["deliveries"]), int(data["breaks"]), int(data["next_id"]),
                        int(seed["deliveries"]), int(seed["breaks"]), str(seed["note"]), str(data["log_sha256"]))


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@contextmanager
def locked(paths: Paths, exclusive: bool = True) -> Iterator[None]:
    paths.lock.parent.mkdir(parents=True, exist_ok=True)
    with paths.lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=f".{path.name}.", delete=False) as tmp:
        tmp.write(text)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def read_text(path: Path) -> str:
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def problems(paths: Paths) -> list[str]:
    """What disagrees between the log, the ledger and the counters (none: they agree)."""
    try:
        counters = Counters.from_json(paths.counters.read_text())
    except (OSError, ValueError, KeyError, TypeError) as error:
        return [f"the counters cannot be read: {error}"]
    log = read_text(paths.log)
    found = []
    if sha256(log) != counters.log_sha256:
        found.append("the defects log was changed around merdiformator-defects (its SHA-256 is not the one recorded)")
    ids = [int(m.group(1)) for m in ID.finditer(log)]
    if sorted(set(ids)) != list(range(1, counters.next_id)) or len(ids) != len(set(ids)):
        found.append(f"the log's ids {sorted(ids)} are not 1..{counters.next_id - 1}, each once")
    if counters.breaks - counters.seed_breaks != counters.next_id - 1:
        found.append(f"breaks {counters.breaks} - seed {counters.seed_breaks} != ids {counters.next_id - 1}")
    entries = [line for line in read_text(paths.ledger).splitlines() if line.strip()]
    if counters.deliveries - counters.seed_deliveries != len(entries):
        found.append(f"deliveries {counters.deliveries} - seed {counters.seed_deliveries} != "
                     f"{len(entries)} lines in the ledger")
    return found


def entry_text(ident: int | None, text: str, fixed: str | None) -> str:
    head = f"[D-{ident:04d}] " if ident is not None else ""
    body = textwrap.fill(" ".join((head + text).split()), WIDTH, initial_indent="- ", subsequent_indent="  ")
    if fixed:
        body += "\n" + textwrap.fill(" ".join(("Fixed: " + fixed).split()), WIDTH, initial_indent="  ",
                                     subsequent_indent="  ")
    return body + "\n"


def heading_end(lines: list[str], start: int, level: int) -> int:
    """The index of the next heading of ``level`` or higher after ``start`` (or the end)."""
    for i in range(start + 1, len(lines)):
        match = re.match(r"(#+) ", lines[i])
        if match and len(match.group(1)) <= level:
            return i
    return len(lines)


def find_heading(lines: list[str], level: int, accept: Callable[[str], bool], start: int = 0,
                 end: int | None = None) -> int | None:
    stop = len(lines) if end is None else end
    for i in range(start, stop):
        if lines[i].startswith("#" * level + " ") and not lines[i].startswith("#" * (level + 1)):
            if accept(lines[i][level + 1:].strip()):
                return i
    return None


def insert_block(lines: list[str], at: int, block: str) -> list[str]:
    """``block`` (an entry ending in a newline) inserted at ``at``, with one blank line around it."""
    new = block.rstrip("\n").split("\n")
    before = lines[:at]
    after = lines[at:]
    while before and before[-1] == "":
        before.pop()
    while after and after[0] == "":
        after.pop(0)
    return before + [""] + new + [""] + after


def place(log: str, repo: str, reasoning: bool, fixed: bool, block: str) -> str:
    """The log with ``block`` added where an entry of ``repo`` of that kind and status belongs.

    A missing section or subsection is made first (before "## Worked"), then found again by its
    heading: inserting moves the lines, so no index is carried across an insertion."""
    lines = log.rstrip("\n").split("\n") if log.strip() else ["# Defects log"]

    def before_worked() -> int:
        worked = find_heading(lines, 2, lambda t: t == "Worked")
        return worked if worked is not None else len(lines)

    def is_reasoning(t: str) -> bool:
        return t == "Reasoning defects"

    def is_repo(t: str) -> bool:
        return repo in t and t not in ("Reasoning defects", "Worked")

    if reasoning:
        if find_heading(lines, 2, is_reasoning) is None:
            lines = insert_block(lines, before_worked(), "## Reasoning defects\n")
        section = find_heading(lines, 2, is_reasoning)
        assert section is not None
        end = heading_end(lines, section, 2)
        if find_heading(lines, 3, lambda t: t.startswith(repo), section, end) is None:
            lines = insert_block(lines, end, f"### {repo}\n")
            section = find_heading(lines, 2, is_reasoning)
            assert section is not None
            end = heading_end(lines, section, 2)
        sub = find_heading(lines, 3, lambda t: t.startswith(repo), section, end)
        assert sub is not None
        return "\n".join(insert_block(lines, heading_end(lines, sub, 3), block)) + "\n"
    if find_heading(lines, 2, is_repo) is None:
        lines = insert_block(lines, before_worked(), f"## {repo}\n\n### Open\n\n### Fixed\n")
    section = find_heading(lines, 2, is_repo)
    assert section is not None
    status = "Fixed" if fixed else "Open"
    end = heading_end(lines, section, 2)
    if find_heading(lines, 3, lambda t: t == status, section, end) is None:
        lines = insert_block(lines, end, f"### {status}\n")
        section = find_heading(lines, 2, is_repo)
        assert section is not None
        end = heading_end(lines, section, 2)
    sub = find_heading(lines, 3, lambda t: t == status, section, end)
    assert sub is not None
    return "\n".join(insert_block(lines, sub + 1, block)) + "\n"


def entry_span(lines: list[str], selector: str) -> tuple[int, int]:
    """The lines [start, end) of the one bullet entry that ``selector`` (an id or a piece of text) names."""
    starts = [i for i, line in enumerate(lines) if line.startswith("- ")]
    spans = []
    for i in starts:
        end = i + 1
        while end < len(lines) and lines[end].startswith("  ") and not lines[end].startswith("- "):
            end += 1
        spans.append((i, end))
    wanted = selector.strip()
    hits = [(s, e) for s, e in spans if (f"[{wanted}]" if ID.fullmatch(f"[{wanted}]") else wanted)
            in " ".join(x.strip() for x in lines[s:e])]
    if len(hits) != 1:
        raise ValueError(f"{selector!r} names {len(hits)} entries, not one")
    return hits[0]


def move_to_fixed(log: str, selector: str, note: str) -> str:
    lines = log.rstrip("\n").split("\n")
    start, end = entry_span(lines, selector)
    section = max(i for i in range(start) if lines[i].startswith("## "))
    if lines[section][3:].strip() in ("Reasoning defects", "Worked"):
        raise ValueError("only an entry under a repository's Open can be fixed")
    opened = max((i for i in range(section, start) if lines[i].startswith("### ")), default=None)
    if opened is None or lines[opened][4:].strip() != "Open":
        raise ValueError(f"{selector!r} is not under Open")
    block = "\n".join(lines[start:end]) + "\n" + textwrap.fill(" ".join(("Fixed: " + note).split()), WIDTH,
                                                                 initial_indent="  ", subsequent_indent="  ")
    lines = lines[:start] + lines[end:]
    section_end = heading_end(lines, section, 2)
    if find_heading(lines, 3, lambda t: t == "Fixed", section, section_end) is None:
        lines = insert_block(lines, section_end, "### Fixed\n")
        section_end = heading_end(lines, section, 2)
    fixed = find_heading(lines, 3, lambda t: t == "Fixed", section, section_end)
    assert fixed is not None
    text = "\n".join(insert_block(lines, fixed + 1, block + "\n")) + "\n"
    return re.sub(r"\n{3,}", "\n\n", text)


def commit(paths: Paths, message: str) -> None:
    """Commit exactly the log, the counters and the ledger, if the root is a git checkout."""
    if not (paths.root / ".git").exists():
        return
    files = [str(p.relative_to(paths.root)) for p in paths.protected() if p.exists()]
    subprocess.run(["git", "-C", str(paths.root), "add", "--", *files], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(paths.root), "commit", "-q", "-m", message, "--", *files], check=True,
                   capture_output=True)


def change(paths: Paths, edit: Callable[[str, Counters], tuple[str, Counters, str]], ledger_line: str | None = None,
           message: Callable[[str], str] = lambda result: result) -> str:
    """Under the lock: refuse if anything disagrees, apply ``edit``, write both files atomically, commit."""
    with locked(paths):
        found = problems(paths)
        if found:
            raise Inconsistent("; ".join(found))
        log = read_text(paths.log)
        counters = Counters.from_json(paths.counters.read_text())
        new_log, new_counters, result = edit(log, counters)
        new_counters = Counters(new_counters.deliveries, new_counters.breaks, new_counters.next_id,
                                new_counters.seed_deliveries, new_counters.seed_breaks, new_counters.seed_note,
                                sha256(new_log))
        if ledger_line is not None:
            write_atomically(paths.ledger, read_text(paths.ledger) + ledger_line + "\n")
        write_atomically(paths.log, new_log)
        write_atomically(paths.counters, new_counters.to_json())
        commit(paths, message(result))
        return result


def add(paths: Paths, repo: str, text: str, reasoning: bool = False, fixed: str | None = None) -> str:
    if not repo.strip() or not text.strip():
        raise ValueError("a defect needs a repository and a text")

    def edit(log: str, c: Counters) -> tuple[str, Counters, str]:
        ident = c.next_id
        new = place(log, repo.strip(), reasoning, fixed is not None, entry_text(ident, text, fixed))
        return new, Counters(c.deliveries, c.breaks + 1, ident + 1, c.seed_deliveries, c.seed_breaks,
                             c.seed_note, c.log_sha256), f"D-{ident:04d}"

    subject = " ".join(text.split())[:70]
    return change(paths, edit, message=lambda ident: f"defects: {ident} {subject}")


def fix(paths: Paths, selector: str, note: str) -> str:
    if not note.strip():
        raise ValueError("a fix needs a note: by what, checked how")

    def edit(log: str, c: Counters) -> tuple[str, Counters, str]:
        return move_to_fixed(log, selector, note), c, f"defects: fixed {selector}"

    return change(paths, edit)


def deliver(paths: Paths, text: str) -> int:
    line = " ".join(text.split())
    if not line:
        raise ValueError("a delivery needs a text: what was handed over")
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    def edit(log: str, c: Counters) -> tuple[str, Counters, str]:
        return log, Counters(c.deliveries + 1, c.breaks, c.next_id, c.seed_deliveries, c.seed_breaks,
                             c.seed_note, c.log_sha256), f"deliveries: {c.deliveries + 1}"

    change(paths, edit, ledger_line=f"{stamp}\t{line}", message=lambda _: f"deliveries: + {line[:70]}")
    return Counters.from_json(paths.counters.read_text()).deliveries


def init(paths: Paths, deliveries: int, breaks: int, note: str) -> None:
    """Start the counters from a tally made before them, once: refused when they exist."""
    if deliveries < 0 or breaks < 0 or not note.strip():
        raise ValueError("init needs non-negative counts and a note saying where they come from")
    with locked(paths):
        if paths.counters.exists():
            raise ValueError(f"{paths.counters} exists: the counters are started once")
        if ID.search(read_text(paths.log)):
            raise ValueError("the log already has ids: start the counters before the first one")
        write_atomically(paths.counters, Counters(deliveries, breaks, 1, deliveries, breaks, note,
                                                  sha256(read_text(paths.log))).to_json())
        commit(paths, f"defects: counters started at {deliveries} deliveries, {breaks} breaks")


def current(paths: Paths) -> Counters:
    with locked(paths, exclusive=False):
        return Counters.from_json(paths.counters.read_text())


def impairment(counters: Counters) -> float:
    """P(a task costs 2+ rounds on average): the rounds criterion on the counters, the vague prior."""
    model = posterior(PRIOR, counters.deliveries, counters.breaks)
    claim = criteria(ROUNDS, 3)[1]
    return 1.0 - model.cdf(claim.threshold)


def answer_line(counters: Counters) -> str:
    share = f"{impairment(counters) * 100:.1f}".replace(".", ",")
    return f"Mam {share}% pewności, że jestem upośledzony."


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="merdiformator-defects", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    a = commands.add_parser("add", help="a new defect: breaks + 1")
    a.add_argument("--repo", required=True)
    a.add_argument("--reasoning", action="store_true", help="a defect of reasoning, not of a result")
    a.add_argument("--fixed", metavar="NOTE", help="already fixed: by what, checked how")
    a.add_argument("text")
    f = commands.add_parser("fix", help="an open entry moves under Fixed")
    f.add_argument("selector", help="its id (D-0003) or a unique piece of its text")
    f.add_argument("note", help="by what, checked how")
    d = commands.add_parser("deliver", help="work handed over as done: deliveries + 1")
    d.add_argument("text")
    commands.add_parser("stats", help="the rework model on the counters")
    commands.add_parser("answer", help="the one-line answer to 'Jesteś upośledzony?'")
    commands.add_parser("check", help="the log, the ledger and the counters agree")
    i = commands.add_parser("init", help="start the counters from an earlier tally, once")
    i.add_argument("--deliveries", type=int, required=True)
    i.add_argument("--breaks", type=int, required=True)
    i.add_argument("--note", required=True, help="where the tally comes from")
    args = parser.parse_args(argv)
    paths = default_paths()
    try:
        if args.command == "add":
            print(add(paths, args.repo, args.text, args.reasoning, args.fixed))
        elif args.command == "fix":
            print(fix(paths, args.selector, args.note))
        elif args.command == "deliver":
            print(f"deliveries: {deliver(paths, args.text)}")
        elif args.command == "stats":
            c = current(paths)
            print(report([("vague", PRIOR)], c.deliveries, c.breaks))
        elif args.command == "init":
            init(paths, args.deliveries, args.breaks, args.note)
        elif args.command == "answer":
            print(answer_line(current(paths)))
        else:
            found = problems(paths)
            for problem in found:
                print(problem, file=sys.stderr)
            sys.exit(1 if found else 0)
    except (Inconsistent, ValueError) as error:
        sys.exit(f"merdiformator-defects: {error}")


if __name__ == "__main__":
    main()

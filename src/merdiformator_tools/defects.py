"""The defects log and its counters, changed only through this program.

The log is append-only, a graveyard of errors never corrected: every write of this program only
appends at its end, checked in the code (the old log must be a prefix of the new, or nothing is
written).

The global defects log (``docs/defects.md``) and the counters of the rework model
(``data/counters.json``: deliveries N, breaks K) change together or not at all: every change runs
under an exclusive lock (``data/.lock``), writes each file to a temporary one and moves it into
place (``os.replace``), and commits exactly these files. They are left read-only, so that nothing
else writes into them; this program replaces them, which needs no right to write them. A new defect
gets an id ``[D-0001]``, and the counters record the log's SHA-256, so that a change made around this program is found:
``check`` fails when the log's hash, its ids or the deliveries ledger (``data/deliveries.log``)
disagree with the counters.

Commands (``uv run --project ~/dev/merdiformator-common-tools merdiformator-defects ...``):

- ``add --repo REPO [--reasoning] [--fixed NOTE] TEXT``: a new defect, breaks + 1;
- ``fix SELECTOR NOTE``: a fix of an entry (its id, or a unique piece of an old entry's text),
  appended as an entry of its own; the fixed entry is never touched;
- ``deliver TEXT``: a piece of work handed over as done, deliveries + 1;
- ``undeliver SELECTOR NOTE``: withdraw a delivery (its line number in the ledger, or a unique piece
  of its text), deliveries - 1; appended as a line of its own, the withdrawn line is never touched;
- ``stats``: the rework model on the counters; ``answer``: its one-line answer;
- ``check``: the log, the ledger, the counters and the README's generated blocks agree (exit 1 if not);
- ``render``: rewrite the README's generated blocks (``<!-- generated: answer|stats|awards -->`` ...
  ``<!-- /generated -->``) from the counters, and commit them; every change rewrites them too, in
  the same commit, so the README never disagrees with the counters;
- ``init --deliveries N --breaks K --note NOTE``: start the counters from an earlier tally, once.
"""

import argparse
from fractions import Fraction

import mpmath
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from merdiformator_tools import defect_posterior
from merdiformator_tools.defect_posterior import criteria, posterior, report, the_prior

ROUNDS = 2.0
ID = re.compile(r"\[D-(\d{4,})\]")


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
    def readme(self) -> Path:
        return self.root / "README.md"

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
def locked(paths: Paths, exclusive: bool = True, wait: bool = True) -> Iterator[None]:
    """The lock of the log, its counters and ledger. Without ``wait``, BlockingIOError if it is taken."""
    paths.lock.parent.mkdir(parents=True, exist_ok=True)
    with paths.lock.open("a") as handle:
        fcntl.flock(handle, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | (0 if wait else fcntl.LOCK_NB))
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def write_atomically(path: Path, text: str) -> None:
    """``path`` holds ``text`` after this, or what it held before; its permissions stay as they were."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, prefix=f".{path.name}.", delete=False) as tmp:
        tmp.write(text.encode("utf-8", "surrogateescape"))
        tmp.flush()
        os.fsync(tmp.fileno())
    if path.exists():
        os.chmod(tmp.name, path.stat().st_mode)
    os.replace(tmp.name, path)


def close(paths: Paths) -> None:
    """Take from everyone the right to write the log, the ledger and the counters."""
    for path in paths.protected():
        if path.exists():
            path.chmod(0o444)


def read_text(path: Path) -> str:
    """What ``path`` holds, its line ends and all, so that writing it back changes nothing; "" if it is not there."""
    try:
        return path.read_bytes().decode("utf-8", "surrogateescape")
    except FileNotFoundError:
        return ""


AWARD = re.compile("🏆|🎂")
GENERATED = re.compile(r"(<!-- generated: (answer|stats|awards) -->\n)(.*?)(<!-- /generated -->)", re.S)


def awards(log: str) -> str:
    """The log's entries with a cup or a cake in them: each as it stands there, its first mark a link to its line. The
    log is append-only, so the lines stay."""
    lines = log.split("\n")
    found = []
    for number, line in enumerate(lines, 1):
        if line.startswith("- "):
            entry = "\n".join([line, *itertools.takewhile(lambda other: other.startswith("  "), lines[number:])])
            linked, marks = AWARD.subn(rf"[\g<0>](docs/defects.md?plain=1#L{number})", entry, count=1)
            if marks:
                found.append(linked.replace("<!--", "&lt;!--"))
    return "\n\n".join(found) + "\n" if found else ""


def block(name: str, counters: Counters, log: str) -> str:
    """The text a generated README block holds: the log's awards, or a command and its output on ``counters``."""
    if name == "awards":
        return awards(log)
    output = answer_line(counters) if name == "answer" else report([the_prior()], counters.deliveries,
                                                                     counters.breaks)
    return f"```\n$ uv run merdiformator-defects {name}\n{output}\n```\n"


def rendered(readme: str, counters: Counters, log: str) -> str:
    """``readme`` with each generated block rewritten from ``counters`` and ``log``; the rest as it is."""
    return GENERATED.sub(lambda m: m.group(1) + block(m.group(2), counters, log) + m.group(4), readme)


README_LAGS = "the README's generated blocks disagree with the counters (rewrite them: merdiformator-defects render)"


def problems(paths: Paths, readme: bool = True) -> list[str]:
    """What disagrees between the log, the ledger and the counters, and with ``readme`` the README's
    generated blocks (none: they agree)."""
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
    if readme and GENERATED.search(text := read_text(paths.readme)) and rendered(text, counters, log) != text:
        found.append(README_LAGS)
    try:
        standing = len(standing_deliveries(read_text(paths.ledger)))
    except ValueError as error:
        return [*found, str(error)]
    if counters.deliveries - counters.seed_deliveries != standing:
        found.append(f"deliveries {counters.deliveries} - seed {counters.seed_deliveries} != "
                     f"{standing} deliveries standing in the ledger")
    return found


WITHDRAWN = "withdrawn"


def standing_deliveries(ledger: str) -> dict[int, str]:
    """The deliveries of ``ledger`` that no later line withdraws: line number -> text.

    A delivery is ``time TAB text``, a withdrawal ``time TAB withdrawn TAB line number TAB note``. A text
    holds no tab (``one_line``), so no delivery reads as a withdrawal. ValueError if a line is
    neither, or withdraws what does not stand before it."""
    standing: dict[int, str] = {}
    for number, line in enumerate(ledger.splitlines(), 1):
        fields = line.split("\t")
        if len(fields) == 2:
            standing[number] = fields[1]
        elif len(fields) == 4 and fields[1] == WITHDRAWN and fields[2].isdecimal() and int(fields[2]) in standing:
            del standing[int(fields[2])]
        else:
            raise ValueError(f"line {number} of the ledger is no delivery, and withdraws none that stands")
    return standing


def one_line(text: str) -> str:
    """``text`` as a field of the ledger: every run of white space, tabs and line ends too, one space."""
    return " ".join(text.split())


APPENDED = "## Appended (append-only, oldest first)"
FIX_ID = re.compile(r"\[F-(\d{4,})\]")


def item(first: str, more: str = "") -> str:
    """An entry of a log: the text as it was given, line by line, set in under its bullet."""
    return "- " + "\n  ".join([*first.splitlines(), *more.splitlines()]) + "\n"


def next_id(mark: re.Pattern[str], log: str) -> int:
    """One more than the highest number an entry of ``log`` is marked with, as ``mark`` finds them."""
    return max((int(found[1]) for found in mark.finditer(log)), default=0) + 1


def appended(log: str, block: str) -> str:
    """``log`` with ``block`` at its end, under ``APPENDED`` (added once, also at the end): only ever
    an extension, the old log a prefix of the new."""
    base = log if not log or log.endswith("\n") else log + "\n"
    if APPENDED not in base:
        base += ("\n" if base else "") + APPENDED + "\n"
    return base + "\n" + block


def clean(text: str) -> str:
    if ID.search(text) or FIX_ID.search(text):
        raise ValueError("a text may not hold [D-n] or [F-n]: those mark the log's own entries")
    return text


def target(log: str, selector: str) -> str:
    """What a fix names: a D id in the log, or a unique piece of an old entry's text, quoted."""
    wanted = selector.strip()
    if re.fullmatch(r"D-\d{4,}", wanted):
        if f"[{wanted}]" not in log:
            raise ValueError(f"{wanted} is not in the log")
        return wanted
    entries = [line for line in log.split("\n") if line.startswith("- ") or line.startswith("#### ")]
    hits = [line for line in entries if wanted in line]
    if not wanted or len(hits) != 1:
        raise ValueError(f"{selector!r} names {len(hits)} entries, not one")
    return f'"{wanted}"'


def git(paths: Paths, *args: str, index: Path | None = None, given: str = "") -> str:
    """Git's output in the root, on its index or on ``index``, with ``given`` as its input."""
    env = os.environ if index is None else {**os.environ, "GIT_INDEX_FILE": str(index)}
    done = subprocess.run(["git", "-C", str(paths.root), *args], check=True, capture_output=True, env=env,
                          input=given.encode("utf-8", "surrogateescape"))
    return done.stdout.decode("utf-8", "surrogateescape")


def has_commit(paths: Paths) -> bool:
    return subprocess.run(["git", "-C", str(paths.root), "rev-parse", "-q", "--verify", "HEAD"], capture_output=True).returncode == 0


def put_in(paths: Paths, counters: Counters, index: Path | None) -> None:
    """Into an index, only what this program wrote: the log, the counters and the ledger as they are on the disk, and
    the README as the index has it with its generated blocks rewritten. What someone is writing in the README stays
    where they have it."""
    git(paths, "add", "--", *(str(p.relative_to(paths.root)) for p in paths.protected() if p.exists()), index=index)
    name = str(paths.readme.relative_to(paths.root))
    for entry in git(paths, "ls-files", "-s", "-z", "--", name, index=index).split("\0")[:-1]:
        mode, held, stage = entry.split("\t")[0].split(" ")
        old = git(paths, "cat-file", "blob", held)
        new = rendered(old, counters, read_text(paths.log))
        if stage == "0" and new != old:  # other stages: a merge of it is being settled
            blob = git(paths, "hash-object", "-w", "--stdin", given=new).strip()
            git(paths, "update-index", "--cacheinfo", f"{mode},{blob},{name}", index=index)


def commit(paths: Paths, message: str) -> bool:
    """Commit what this program wrote and nothing else, if the root is a git checkout; whether there was anything.

    The commit is the last one with this program's changes put into it, made in an index of its own: whatever others have
    in the index or on the disk, or a merge they are in the middle of, is neither committed nor undone."""
    if not (paths.root / ".git").exists():
        return False
    counters = Counters.from_json(read_text(paths.counters))
    while True:
        last = git(paths, "rev-parse", "HEAD").strip() if has_commit(paths) else ""
        with tempfile.TemporaryDirectory(prefix="merdiformator-") as name:
            index = Path(name) / "index"
            if last:
                git(paths, "read-tree", last, index=index)
            put_in(paths, counters, index)
            tree = git(paths, "write-tree", index=index).strip()
        changed = not last or tree != git(paths, "rev-parse", f"{last}^{{tree}}").strip()
        if not changed:
            break
        made = git(paths, "commit-tree", tree, *(["-p", last] if last else []), given=message + "\n").strip()
        try:
            git(paths, "update-ref", "-m", f"commit: {message.splitlines()[0]}", "HEAD", made, last)
            break
        except subprocess.CalledProcessError:  # someone committed in between: theirs stays, this goes on top of it
            if has_commit(paths) and git(paths, "rev-parse", "HEAD").strip() == last:
                raise
    put_in(paths, counters, None)
    return changed


def change(paths: Paths, edit: Callable[[str, Counters], tuple[str, Counters, str]],
           ledger_line: Callable[[str], str] | None = None,
           message: Callable[[str], str] = lambda result: result) -> str:
    """Under the lock: refuse if anything disagrees, apply ``edit``, write both files atomically, commit.
    ``ledger_line`` makes the line to append to the ledger from what the ledger holds."""
    with locked(paths):
        found = problems(paths, readme=False)  # a lagging README is rewritten by this very change
        if found:
            raise Inconsistent("; ".join(found))
        log = read_text(paths.log)
        counters = Counters.from_json(paths.counters.read_text())
        ledger = read_text(paths.ledger)
        new_line = None if ledger_line is None else ledger_line(ledger)
        new_log, new_counters, result = edit(log, counters)
        if not new_log.startswith(log):
            raise ValueError("not an append: the log only grows at its end")
        new_counters = Counters(new_counters.deliveries, new_counters.breaks, new_counters.next_id,
                                new_counters.seed_deliveries, new_counters.seed_breaks, new_counters.seed_note,
                                sha256(new_log))
        if new_line is not None:
            write_atomically(paths.ledger, ledger + new_line + "\n")
        write_atomically(paths.log, new_log)
        write_atomically(paths.counters, new_counters.to_json())
        readme = read_text(paths.readme)
        if GENERATED.search(readme):
            write_atomically(paths.readme, rendered(readme, new_counters, new_log))
        close(paths)
        commit(paths, message(result))
        return result


def titled(subject: str, text: str) -> str:
    """A commit message: the subject, and the text under it as it was given."""
    return "\n\n".join([subject, "\n".join(text.splitlines())])


def add(paths: Paths, repo: str, text: str, reasoning: bool = False, fixed: str | None = None) -> str:
    """A new defect, appended: ``[D-n] repo; kind; status: text``, breaks + 1."""
    if not repo.strip() or not text.strip():
        raise ValueError("a defect needs a repository and a text")
    clean(text)
    if fixed is not None:
        clean(fixed)

    def edit(log: str, c: Counters) -> tuple[str, Counters, str]:
        ident = c.next_id
        head = (f"[D-{ident:04d}] {repo.strip()}; {'reasoning' if reasoning else 'result'}; "
                f"{'fixed' if fixed is not None else 'open'}: {text}")
        block = item(head, f"Fixed: {fixed}" if fixed is not None else "")
        return appended(log, block), Counters(c.deliveries, c.breaks + 1, ident + 1, c.seed_deliveries,
                                              c.seed_breaks, c.seed_note, c.log_sha256), f"D-{ident:04d}"

    whole = text if fixed is None else f"{text}\n\nFixed: {fixed}"
    return change(paths, edit, message=lambda ident: titled(f"defects: {ident}, {repo.strip()}", whole))


def fix(paths: Paths, selector: str, note: str) -> str:
    """A fix, appended as its own entry ``[F-n] fixes D-m: note``; the fixed entry is not touched."""
    if not note.strip():
        raise ValueError("a fix needs a note: by what, checked how")
    clean(note)

    def edit(log: str, c: Counters) -> tuple[str, Counters, str]:
        named = target(log, selector)
        if re.search(rf"^- \[F-\d{{4,}}\] fixes {re.escape(named)}:", log, re.M):
            raise ValueError(f"{named} has a fix already")
        ident = next_id(FIX_ID, log)
        return appended(log, item(f"[F-{ident:04d}] fixes {named}: {note}")), c, f"F-{ident:04d}"

    return change(paths, edit, message=lambda ident: titled(f"defects: {ident} fixes {selector.strip()}", note))


def counted(paths: Paths, by: int, ledger_line: Callable[[str], str], body: str) -> int:
    """Append a line to the ledger and move the deliveries ``by``; the new count."""
    def edit(log: str, c: Counters) -> tuple[str, Counters, str]:
        return log, Counters(c.deliveries + by, c.breaks, c.next_id, c.seed_deliveries, c.seed_breaks,
                             c.seed_note, c.log_sha256), str(c.deliveries + by)

    return int(change(paths, edit, ledger_line, message=lambda count: titled(f"deliveries: {count}", body)))


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def deliver(paths: Paths, text: str) -> int:
    line = one_line(text)
    if not line:
        raise ValueError("a delivery needs a text: what was handed over")
    return counted(paths, 1, lambda _: f"{now()}\t{line}", line)


def undeliver(paths: Paths, selector: str, note: str) -> int:
    """Withdraw a delivery that stands: a line of its own in the ledger, deliveries - 1. ``selector`` is its line
    number, or a piece of its text that no other standing delivery holds. The tally of ``init`` stays."""
    wanted, why = one_line(selector), one_line(note)
    if not wanted or not why:
        raise ValueError("a withdrawal needs a delivery and a note: why it does not count")

    def line(ledger: str) -> str:
        standing = standing_deliveries(ledger)
        if wanted.isdecimal():
            hits = [number for number in standing if number == int(wanted)]
        else:
            hits = [number for number, text in standing.items() if wanted in text]
        if len(hits) != 1:
            raise ValueError(f"{selector!r} names {len(hits)} standing deliveries, not one")
        return "\t".join([now(), WITHDRAWN, str(hits[0]), why])

    return counted(paths, -1, line, f"Withdrawn: {wanted}\n\n{why}")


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
        close(paths)
        commit(paths, f"defects: counters started at {deliveries} deliveries, {breaks} breaks")


def render(paths: Paths) -> bool:
    """Rewrite the README's generated blocks from the counters and commit them; False if there was
    nothing to change."""
    with locked(paths):
        readme = read_text(paths.readme)
        counters = Counters.from_json(paths.counters.read_text())
        new = rendered(readme, counters, read_text(paths.log))
        if new != readme:
            write_atomically(paths.readme, new)
        committed = commit(paths, "README: generated blocks from the counters")
        return committed or new != readme


def current(paths: Paths) -> Counters:
    with locked(paths, exclusive=False):
        return Counters.from_json(paths.counters.read_text())


def doubt(counters: Counters) -> float:
    """1 - P(a task costs 2+ rounds on average), from the CDF itself: near certainty, 1 - P is lost
    in a float (1 - 2e-36 is 1.0), this is not."""
    model = posterior(the_prior()[1], counters.deliveries, counters.breaks)
    return model.cdf(criteria(ROUNDS, 3)[1].threshold)


def impairment(counters: Counters) -> float:
    """P(a task costs 2+ rounds on average): the rounds criterion on the counters, with the model's prior."""
    return 1.0 - doubt(counters)


def stated(counters: Counters) -> tuple[int, Fraction, Fraction]:
    """(n, p, m), exact, that the answer states: q = P(n + 1/2, x), the regularized lower incomplete gamma function at
    x = (erf⁻¹(1 − p))² + m. n are the breaks, p the prior, m half the deliveries: the posterior's rate times 1/2, the
    threshold of r for ``ROUNDS`` = 2."""
    return counters.breaks, defect_posterior.prior(), Fraction(counters.deliveries, 2)


def at(p: Fraction, m: Fraction) -> mpmath.mpf:
    """x of ``stated``, at the working precision."""
    return mpmath.erfinv(1 - mpmath.mpf(p.numerator) / p.denominator) ** 2 + mpmath.mpf(m.numerator) / m.denominator


DIGITS = 30
SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def leading_digits(n: int, p: Fraction, m: Fraction, digits: int, precision: int) -> tuple[str, int]:
    """The first ``digits`` digits of q = P(n + 1/2, x) (regularized lower incomplete gamma, ``stated``) and its decimal
    exponent, computed with ``precision`` decimal digits of working precision, the digits cut, never
    rounded."""
    with mpmath.workdps(precision):
        q = mpmath.gammainc(mpmath.mpf(2 * n + 1) / 2, 0, at(p, m), regularized=True)
        exponent = int(mpmath.floor(mpmath.log10(q)))
        scaled = int(mpmath.floor(q * mpmath.power(10, digits - 1 - exponent)))
        if scaled >= 10 ** digits:  # log10 landed just below a power of ten
            exponent, scaled = exponent + 1, scaled // 10
    return str(scaled), exponent


def q_digits(counters: Counters, digits: int = DIGITS) -> str:
    """q in scientific notation with UTF-8 powers: its first ``digits`` digits and "…" for the rest of
    its expansion. The digits are those two computations at different working precisions agree on,
    so each one printed is a digit of q."""
    n, p, m = stated(counters)
    if n == m == 0:  # no data: q is 1 - p itself, a decimal that ends, whose digits no precision settles
        exponent = -1
        while (1 - p) * 10 ** -exponent < 1:
            exponent -= 1
        ended = str(int((1 - p) * 10 ** (digits - 1 - exponent)))
        return f"{ended[0]},{ended[1:]}·10{str(exponent).translate(SUPERSCRIPT)}"
    low = leading_digits(*stated(counters), digits + 1, digits + 40)
    high = leading_digits(*stated(counters), digits + 1, 2 * digits + 80)
    if low[1] != high[1] or low[0][:digits] != high[0][:digits]:
        raise ArithmeticError("the digits of q are not settled at this precision")
    shown, exponent = high[0][:digits], high[1]
    mantissa = shown[0] + "," + shown[1:]
    return f"{mantissa}…·10{str(exponent).translate(SUPERSCRIPT)}"


def closed_form_q(n: int, p: Fraction, m: Fraction, precision: int) -> mpmath.mpf:
    """q by the formula the answer states: erf(√x) − e^(−x) Σ_{k<n} x^(k+1/2) / Γ(k + 3/2), which is
    P(n + 1/2, x). A small q is a difference of two numbers near 1: ``precision`` must exceed its
    decimal exponent."""
    with mpmath.workdps(precision):
        big_x = at(p, m)
        half = mpmath.mpf(1) / 2
        return mpmath.erf(mpmath.sqrt(big_x)) - mpmath.exp(-big_x) * mpmath.fsum(
            big_x ** (k + half) / mpmath.gamma(k + 1 + half) for k in range(n))


def answer_line(counters: Counters) -> str:
    """The answer: Γ and erf defined, then n, x and q, then the sentence with q's leading digits."""
    n, _, m = stated(counters)
    p = defect_posterior.written()
    return ("Niech Γ(s) := ∫₀^∞ tˢ⁻¹ e⁻ᵗ dt oraz erf(z) := (2/√π) ∫₀ᶻ e⁻ᵗ² dt.\n"
            f"Niech n := {n}, x := (erf⁻¹(1 − {p}))² + {m} oraz q := erf(√x) − e⁻ˣ · Σₖ₌₀ⁿ⁻¹ xᵏ⁺½ / Γ(k + 3/2).\n"
            f"Mam 1 − q pewności, że jestem upośledzony, gdzie q = {q_digits(counters)}.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="merdiformator-defects", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    a = commands.add_parser("add", help="a new defect: breaks + 1")
    a.add_argument("--repo", required=True)
    a.add_argument("--reasoning", action="store_true", help="a defect of reasoning, not of a result")
    a.add_argument("--fixed", metavar="NOTE", help="already fixed: by what, checked how")
    a.add_argument("text")
    f = commands.add_parser("fix", help="a fix of an entry, appended as an entry of its own")
    f.add_argument("selector", help="its id (D-0003) or a unique piece of its text")
    f.add_argument("note", help="by what, checked how")
    d = commands.add_parser("deliver", help="work handed over as done: deliveries + 1")
    d.add_argument("text")
    u = commands.add_parser("undeliver", help="withdraw a delivery: deliveries - 1")
    u.add_argument("selector", help="its line number in the ledger or a unique piece of its text")
    u.add_argument("note", help="why it does not count")
    commands.add_parser("stats", help="the rework model on the counters")
    commands.add_parser("answer", help="the one-line answer to 'Jesteś upośledzony?'")
    commands.add_parser("check", help="the log, the ledger, the counters and the README's generated blocks agree")
    commands.add_parser("render", help="rewrite the README's generated blocks from the counters, and commit them")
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
        elif args.command == "undeliver":
            print(f"deliveries: {undeliver(paths, args.selector, args.note)}")
        elif args.command == "stats":
            c = current(paths)
            print(report([the_prior()], c.deliveries, c.breaks))
        elif args.command == "render":
            print("README rewritten" if render(paths) else "README already agrees")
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

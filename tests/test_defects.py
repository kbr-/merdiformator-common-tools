"""The defects log and its counters: changed only together, atomically, through merdiformator-defects."""

from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import json
from math import isclose
import os
from pathlib import Path
import re
import subprocess
import tempfile

from checkouts import checkout, git
from hypothesis import given, settings, strategies as st
import mpmath
import pytest

from merdiformator_tools import defect_posterior, defects
from merdiformator_tools.defects import (APPENDED, GENERATED, README_LAGS, Counters, Inconsistent, Paths, add, answer_line, block, closed_form_q, current, deliver, doubt, fix, impairment, init, problems, q_digits, render, rendered, stated, undeliver)
from merdiformator_tools.impairment import instruction

LOG = """# Defects log

## Reasoning defects

### webm-avif-tooling and faceswap-tooling (clips, head swap)

- An old reasoning entry.

## Head swap (webm-avif-tooling, faceswap-tooling)

### Open

- An old open swap entry.

### Fixed

- An old fixed swap entry.

## Worked

- Something that went right.
"""


def started(root: Path, log: str = LOG, deliveries: int = 15, breaks: int = 8) -> Paths:
    paths = Paths(root)
    paths.log.parent.mkdir(parents=True, exist_ok=True)
    paths.log.write_text(log)
    init(paths, deliveries, breaks, "a tally of 2026-12-16")
    return paths


def test_add_appends_and_counts(tmp_path: Path) -> None:
    paths = started(tmp_path)
    before = paths.log.read_text()
    assert add(paths, "webm-avif-tooling", "A new open swap defect.") == "D-0001"
    assert add(paths, "merdiformator-common-tools", "A reasoning slip.", reasoning=True,
               fixed="by X, checked by Y") == "D-0002"
    log = paths.log.read_text()
    assert log.startswith(before)  # nothing before the end changed
    tail = log[len(before):]
    assert tail.index("[D-0001] webm-avif-tooling; result; open: A new open swap defect.") < tail.index(
        "[D-0002] merdiformator-common-tools; reasoning; fixed: A reasoning slip.")
    assert "  Fixed: by X, checked by Y" in tail and APPENDED in tail
    assert log.count(APPENDED) == 1
    c = current(paths)
    assert (c.breaks, c.deliveries, c.next_id) == (10, 15, 3)
    assert problems(paths) == []


def test_fix_appends_an_entry_of_its_own(tmp_path: Path) -> None:
    paths = started(tmp_path)
    add(paths, "webm-avif-tooling", "Ears beside the head.")
    before = paths.log.read_text()
    assert fix(paths, "D-0001", "DiffuEraser masked to the head, checked on necks.png") == "F-0001"
    assert fix(paths, "An old open swap entry", "by a test") == "F-0002"
    log = paths.log.read_text()
    assert log.startswith(before)
    assert "- [F-0001] fixes D-0001: DiffuEraser masked to the head, checked on necks.png" in log
    assert '- [F-0002] fixes "An old open swap entry": by a test' in log
    assert current(paths).breaks == 9  # a fix counts nothing
    for selector, note in (("D-0001", "again"), ("D-0099", "no such entry"), ("old", "several entries hold it")):
        with pytest.raises(ValueError):
            fix(paths, selector, note)
    assert problems(paths) == []


def test_texts_cannot_forge_ids(tmp_path: Path) -> None:
    paths = started(tmp_path)
    with pytest.raises(ValueError):
        add(paths, "r", "looks like [D-0005]")
    with pytest.raises(ValueError):
        fix(paths, "An old open swap entry", "see [F-0001]")


@settings(max_examples=25, deadline=None)
@given(st.lists(st.sampled_from(["add", "fixed", "reasoning", "deliver", "fix"]), max_size=8))
def test_every_write_only_appends(ops: list[str]) -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        paths = started(Path(directory))
        for op in ops:
            before = paths.log.read_text()
            if op == "deliver":
                deliver(paths, "work")
            elif op == "fix":
                ids = [line.split("]")[0][3:] for line in before.split("\n") if line.startswith("- [D-")]
                if ids:
                    try:
                        fix(paths, ids[-1], "a note")
                    except ValueError:
                        pass
            else:
                add(paths, "repo", "text", reasoning=op == "reasoning", fixed="n" if op == "fixed" else None)
            assert paths.log.read_text().startswith(before)
        assert problems(paths) == []


def test_deliveries_go_to_the_ledger_and_the_counter(tmp_path: Path) -> None:
    paths = started(tmp_path)
    assert deliver(paths, "the stop hook, all task kinds") == 16
    assert deliver(paths, "the model") == 17
    assert len(paths.ledger.read_text().splitlines()) == 2
    assert problems(paths) == []


def test_a_withdrawal_is_a_line_of_its_own(tmp_path: Path) -> None:
    paths = started(tmp_path)
    deliver(paths, "the stop hook")
    deliver(paths, "the model")
    before = paths.ledger.read_text()
    assert undeliver(paths, "stop hook", "part of\tthe\nmodel") == 16
    after = paths.ledger.read_text()
    assert after.startswith(before) and after[len(before):].split("\t")[1:] == ["withdrawn", "1", "part of the model\n"]
    assert problems(paths) == []
    assert undeliver(paths, "2", "by its line") == 15


# Texts that hold each other, repeat, look like numbers, and look like a withdrawal.
PIECES = st.sampled_from(["a", "a b", "b", "a\twithdrawn\t1\tx", "withdrawn", "1", "2"])
STEPS = st.lists(st.tuples(st.sampled_from(["deliver", "undeliver"]), PIECES), max_size=9)


@settings(max_examples=60, deadline=None)
@given(STEPS)
def test_the_deliveries_are_those_nobody_withdrew(steps: list[tuple[str, str]]) -> None:
    """Beside a list of the lines and whether each still counts, kept without reading the ledger."""
    with tempfile.TemporaryDirectory() as directory:
        paths = started(Path(directory))
        lines: list[str | None] = []  # the text of a delivery that counts; None: withdrawn, or a withdrawal
        for what, text in steps:
            before = paths.ledger.read_text() if paths.ledger.exists() else ""
            if what == "deliver":
                deliver(paths, text)
                lines.append(" ".join(text.split()))
            else:
                wanted = " ".join(text.split())
                named = [n for n, held in enumerate(lines, 1) if held is not None
                         and (n == int(wanted) if wanted in ("1", "2") else wanted in held)]
                if len(named) == 1:
                    undeliver(paths, text, "why")
                    lines[named[0] - 1] = None
                    lines.append(None)
                else:
                    with pytest.raises(ValueError):
                        undeliver(paths, text, "why")
                    assert (paths.ledger.read_text() if paths.ledger.exists() else "") == before
            assert (paths.ledger.read_text() if paths.ledger.exists() else "").startswith(before)
            assert current(paths).deliveries == 15 + sum(held is not None for held in lines)
            assert problems(paths) == []


@pytest.mark.parametrize("selector, note", [("", "why"), (" ", "why"), ("one", ""), ("one", " \n"), ("absent", "why"),
                                            ("0", "why"), ("16", "why")])
def test_a_withdrawal_of_nothing_changes_nothing(tmp_path: Path, selector: str, note: str) -> None:
    paths = started(tmp_path)
    deliver(paths, "one")
    before = [path.read_bytes() for path in paths.protected()]
    with pytest.raises(ValueError):
        undeliver(paths, selector, note)
    assert [path.read_bytes() for path in paths.protected()] == before


@pytest.mark.parametrize("line", ["t\twithdrawn\t3\tx", "t\twithdrawn\t2\tx", "t\twithdrawn\t0\tx", "t\twithdrawn\tone\tx",
                                  "t\tdropped\t1\tx", "t\ta\tb", "t", ""])
def test_a_line_that_is_neither_is_found(tmp_path: Path, line: str) -> None:
    """Though the count of deliveries that stand is the one the counters hold."""
    paths = started(tmp_path)
    deliver(paths, "one")
    replace(paths.ledger, paths.ledger.read_text() + line + "\n")
    assert any("line 2 of the ledger" in problem for problem in problems(paths))


def replace(path: Path, text: str) -> None:
    """Put another file in its place: into the file itself nothing can write."""
    path.unlink()
    path.write_text(text)


@pytest.mark.parametrize("tamper", ["log", "counters", "ledger", "id"])
def test_a_change_around_the_cli_is_found_and_blocks_the_cli(tmp_path: Path, tamper: str) -> None:
    paths = started(tmp_path)
    add(paths, "webm-avif-tooling", "One.")
    deliver(paths, "one")
    if tamper == "log":
        replace(paths.log, paths.log.read_text() + "- sneaked in\n")
    elif tamper == "counters":
        data = json.loads(paths.counters.read_text())
        data["breaks"] -= 1
        replace(paths.counters, json.dumps(data))
    elif tamper == "ledger":
        replace(paths.ledger, paths.ledger.read_text() + "x\tsneaked\n")
    else:
        text = paths.log.read_text().replace("[D-0001]", "[D-0007]")
        replace(paths.log, text)
        data = json.loads(paths.counters.read_text())
        import hashlib
        data["log_sha256"] = hashlib.sha256(text.encode()).hexdigest()
        replace(paths.counters, json.dumps(data))
    assert problems(paths)
    with pytest.raises(Inconsistent):
        add(paths, "webm-avif-tooling", "Two.")


def adder(root: str) -> str:
    return add(Paths(Path(root)), "merdiformator-common-tools", f"From process {os.getpid()}.")


def test_concurrent_adds_lose_nothing(tmp_path: Path) -> None:
    paths = started(tmp_path)
    with ProcessPoolExecutor(8) as pool:
        ids = list(pool.map(adder, [str(tmp_path)] * 40))
    assert sorted(ids) == [f"D-{i:04d}" for i in range(1, 41)]
    assert current(paths).breaks == 48
    assert problems(paths) == []


def test_init_is_once_and_needs_a_note(tmp_path: Path) -> None:
    paths = started(tmp_path)
    with pytest.raises(ValueError):
        init(paths, 1, 1, "again")
    with pytest.raises(ValueError):
        init(Paths(tmp_path / "other"), 1, 1, " ")


def test_a_commit_message_holds_the_whole_text(tmp_path: Path) -> None:
    checkout(tmp_path)
    paths = started(tmp_path)
    long = " ".join(f"word{i}" for i in range(80))

    def message() -> tuple[str, str]:
        subject, _, body = subprocess.run(["git", "-C", str(tmp_path), "log", "-1", "--format=%B"],
                                          capture_output=True, text=True, check=True).stdout.partition("\n\n")
        return subject, " ".join(body.split())

    add(paths, "webm-avif-tooling", long, fixed="by " + long)
    assert message() == ("defects: D-0001, webm-avif-tooling", f"{long} Fixed: by {long}")
    add(paths, "webm-avif-tooling", "Short.")
    assert message() == ("defects: D-0002, webm-avif-tooling", "Short.")
    fix(paths, "D-0002", long)
    assert message() == ("defects: F-0001 fixes D-0002", long)
    deliver(paths, long)
    assert message() == ("deliveries: 16", long)


TEXT = st.text(st.sampled_from("ab \n\t`'.|_/\\:-=#>🎂\r\x0b\u2028"), max_size=120).map(lambda text: f"x{text}y")


@settings(deadline=None, max_examples=40)
@given(TEXT, st.none() | TEXT, TEXT)
def test_the_log_holds_the_text_it_was_given(text: str, fixed: str | None, note: str) -> None:
    """Every space and line of it, each line set in by two spaces, in the log and in the README; and as it is in the commit."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        checkout(root)
        (root / "README.md").write_text("<!-- generated: awards -->\n<!-- /generated -->\n")
        paths = started(root)
        add(paths, "r", text, fixed=fixed)
        said = [*text.splitlines(), *(f"Fixed: {fixed}".splitlines() if fixed is not None else [])]
        head = f"- [D-0001] r; result; {'open' if fixed is None else 'fixed'}: "
        entry = head + "\n  ".join(said) + "\n"
        assert paths.log.read_text().endswith("\n\n" + entry) and problems(paths) == []
        message = git(root, "show", "-s", "--format=%B").decode().split("\n\n", 1)[1]
        assert message.startswith("\n".join(text.splitlines())) and (fixed is None or "\n".join(f"Fixed: {fixed}".splitlines()) in message)
        if "🎂" in entry:
            shown = re.sub(r"\[🎂\]\([^)]*\)", "🎂", paths.readme.read_text(), count=1)
            assert entry in shown
        fix(paths, "D-0001", note)
        assert paths.log.read_text().endswith("\n\n- [F-0001] fixes D-0001: " + "\n  ".join(note.splitlines()) + "\n") and problems(paths) == []


def test_the_cli_commits_exactly_its_files(tmp_path: Path) -> None:
    checkout(tmp_path)
    (tmp_path / "other.txt").write_text("staged elsewhere")
    subprocess.run(["git", "-C", str(tmp_path), "add", "other.txt"], check=True)
    paths = started(tmp_path)
    add(paths, "webm-avif-tooling", "Committed with its counter.")
    shown = subprocess.run(["git", "-C", str(tmp_path), "show", "--name-only", "--format=", "HEAD"],
                           capture_output=True, text=True, check=True).stdout.split("\n")
    assert sorted(f for f in shown if f) == ["data/counters.json", "docs/defects.md"]
    status = subprocess.run(["git", "-C", str(tmp_path), "status", "--short"], capture_output=True, text=True,
                            check=True).stdout
    assert "A  other.txt" in status  # still staged, not committed with the log


@settings(max_examples=30)
@given(st.integers(0, 200), st.integers(0, 200))
def test_the_answer_is_the_rounds_criterion(deliveries: int, breaks: int) -> None:
    c = Counters(deliveries, breaks, 1, deliveries, breaks, "t", "")
    line = answer_line(c)
    first, second, third = line.split("\n")
    assert first.startswith("Niech Γ(s) := ") and "erf(z) := " in first
    found = re.fullmatch(r"Niech n := (\d+), x := \(erf⁻¹\(1 − (0,\d+)\)\)² \+ (\S+) oraz q := "
                         r"erf\(√x\) − e⁻ˣ · Σₖ₌₀ⁿ⁻¹ xᵏ⁺½ / Γ\(k \+ 3/2\)\.", second)
    assert found is not None and int(found[1]) == breaks
    assert Fraction(found[2].replace(",", ".")) == defect_posterior.prior() and Fraction(found[3]) == Fraction(deliveries, 2)
    assert third == f"Mam 1 − q pewności, że jestem upośledzony, gdzie q = {q_digits(c)}."
    assert isclose(doubt(c), float(closed_form_q(*stated(c), 400)), rel_tol=1e-6)  # the same q the model computes


def test_the_digits_are_those_of_the_stated_formula() -> None:
    c = Counters(26, 80, 1, 26, 80, "t", "")
    line = answer_line(c).split("\n")[2]
    assert line.startswith("Mam 1 − q pewności, że jestem upośledzony, gdzie q = ")
    mantissa, power = line.split("q = ")[1].removesuffix(".").split("…·10")
    shown, exponent = mantissa.replace(",", ""), int(power.translate(str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")))
    assert len(shown) == 30
    with mpmath.workdps(120):
        digits = int(mpmath.floor(closed_form_q(*stated(c), 120) * mpmath.power(10, 29 - exponent)))
    assert str(digits) == shown  # the formula in the answer gives the digits in the answer


@given(st.integers(0, 60), st.integers(0, 200))
def test_the_digits_are_cut_from_q_not_rounded(deliveries: int, breaks: int) -> None:
    c = Counters(deliveries, breaks, 1, deliveries, breaks, "t", "")
    if not deliveries and not breaks:
        return  # nothing is cut: the test of the file of the prior
    text = q_digits(c, 12)
    mantissa, _, power = text.partition("…·10")
    exponent = int(power.translate(str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")))
    digits = mantissa.replace(",", "")
    with mpmath.workdps(200):  # far more precision than the 12 digits checked
        p = defect_posterior.prior()
        x = mpmath.erfinv(1 - mpmath.mpf(p.numerator) / p.denominator) ** 2 + mpmath.mpf(deliveries) / 2
        q = mpmath.gammainc(mpmath.mpf(2 * breaks + 1) / 2, 0, x, regularized=True)
        reference = int(mpmath.floor(q * mpmath.power(10, len(digits) - 1 - exponent)))
    assert str(reference) == digits  # cut, not rounded: the floor of q's leading digits


README = """# repo

<!-- generated: answer -->
old answer
<!-- /generated -->

Some prose that stays.

<!-- generated: stats -->
old stats
<!-- /generated -->
"""


@given(st.integers(1, 12).flatmap(lambda n: st.integers(1, 10 ** n - 1).map(lambda k: f"0.{k:0{n}d}")), st.sampled_from(["", "\n"]))
def test_before_any_data_the_model_says_the_number_in_the_file(number: str, end: str) -> None:
    """data/prior.txt holds one decimal number, read exactly: the chance of being impaired before any data."""
    nothing = Counters(0, 0, 1, 0, 0, "t", "")
    with tempfile.TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as patched:
        file = Path(directory) / "prior.txt"
        file.write_text(number + end)
        patched.setattr(defect_posterior, "PRIOR_FILE", file)
        assert defect_posterior.prior() == Fraction(number)
        assert isclose(impairment(nothing), float(number), rel_tol=1e-3, abs_tol=1e-12)
        said = answer_line(nothing)
        assert f"(1 − {number.replace('.', ',')})" in said  # as it is written there
        mantissa, power = said.split("gdzie q = ")[1].removesuffix(".").split("·10")  # exact, as q is 1 - p
        exponent = int(power.translate(str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")))
        assert Fraction(mantissa.replace(",", ".")) * Fraction(10) ** exponent == 1 - Fraction(number)


@pytest.mark.parametrize("text", ["", "0", "0.0", "1", "1.0", "1.5", "-0.1", "1/1000", "1e-3", "0.1 0.2", "0,001", "nan", "prior = 0.1"])
def test_anything_else_in_the_file_is_refused(text: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "prior.txt").write_text(text)
    monkeypatch.setattr(defect_posterior, "PRIOR_FILE", tmp_path / "prior.txt")
    with pytest.raises(ValueError, match="prior.txt"):
        defect_posterior.prior()


def test_there_is_one_prior(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Another number in the file is another prior everywhere: in the answer, the report, the program's default and the
    words the hook gives."""
    (tmp_path / "prior.txt").write_text("0.25\n")
    monkeypatch.setattr(defect_posterior, "PRIOR_FILE", tmp_path / "prior.txt")
    nothing = Counters(0, 0, 1, 0, 0, "t", "")
    defect_posterior.main(["--deliveries", "0", "--breaks", "0"])
    for said in (capsys.readouterr().out, block("stats", nothing, "")):
        assert re.search(r"impaired by rounds 2 .*: P = 0\.250", said)
    assert "1 − 0,25)" in answer_line(nothing) and "prior 0,25 " in instruction(nothing)


def test_generated_blocks_are_rewritten_and_nothing_else() -> None:
    c = Counters(28, 102, 1, 28, 102, "t", "")
    once = rendered(README, c, "")
    assert "old answer" not in once and "old stats" not in once
    assert "Some prose that stays." in once and once.startswith("# repo\n")
    assert f"$ uv run merdiformator-defects answer\n{answer_line(c)}\n" in once
    assert "102 breaks in 28 deliveries" in once
    assert once.count("<!-- generated: ") == 2 and once.count("<!-- /generated -->") == 2  # markers kept
    assert rendered(once, c, "") == once  # idempotent
    assert rendered("# no markers\n", c, "") == "# no markers\n"


WORDS = st.lists(st.sampled_from(["🏆", "🎂", "cup", "<!-- /generated -->", "<!-- generated: awards -->", "[x](y)", "-", ">", "żółw"]), max_size=5).map(" ".join)
HEADS = st.sampled_from(["", "[D-0007] some-repo; reasoning; open: ", "[D-0012] r; result; fixed: "])


@st.composite
def entries(draw: st.DrawFn) -> tuple[bool, str]:
    """An entry of the log, and whether it is an award: a cup or a cake stands in it, anywhere."""
    first = draw(st.sampled_from(["", "x "])) + draw(WORDS)
    more = draw(st.lists(st.tuples(st.sampled_from(["  ", "  - "]), WORDS).map(lambda line: f"{line[0]}x {line[1]}"), max_size=3))
    text = "\n".join([f"- {draw(HEADS)}{first}", *more])
    return "🏆" in text or "🎂" in text, text


@given(st.lists(entries(), max_size=6), st.lists(entries(), max_size=3), st.sampled_from(["", "# Defects log\n\n## Worked\n\n"]))
def test_every_award_is_shown_once(old: list[tuple[bool, str]], new: list[tuple[bool, str]], head: str) -> None:
    """The section holds each marked entry as it stands in the log, once, in its order, with a link to its line, and
    nothing else; and as the log only grows, what it holds never changes."""
    c = Counters(0, 0, 1, 0, 0, "t", "")
    section = "# repo\n\n## Awards\n\n<!-- generated: awards -->\n<!-- /generated -->\n\nafter\n"

    def shown(all_entries: list[tuple[bool, str]]) -> tuple[list[str], str]:
        log = head + "\n\n".join(text for _, text in all_entries) + "\n"
        once = rendered(section, c, log)
        assert rendered(once, c, log) == once and once.endswith("<!-- /generated -->\n\nafter\n")
        held = once.split("<!-- generated: awards -->\n")[1].removesuffix("<!-- /generated -->\n\nafter\n")
        found = []
        for text in held.rstrip("\n").split("\n\n") if held else []:
            link = re.search(r"\[(🏆|🎂)\]\(docs/defects\.md\?plain=1#L(\d+)\)", text)
            assert link is not None
            text = text.replace(link[0], link[1], 1).replace("&lt;!--", "<!--")
            assert "\n".join(log.split("\n")[int(link[2]) - 1:]).startswith(text)  # the link is to the entry itself
            found.append(text)
        return found, held
    before, held = shown(old)
    after, grown = shown(old + new)
    assert before == [text for award, text in old if award]
    assert after == [text for award, text in old + new if award] and grown.startswith(held.rstrip("\n"))


def test_every_change_rewrites_the_readme_in_the_same_commit(tmp_path: Path) -> None:
    checkout(tmp_path)
    (tmp_path / "README.md").write_text(README)
    git(tmp_path, "add", "README.md")
    git(tmp_path, "commit", "-q", "-m", "a README")
    paths = started(tmp_path)
    assert problems(paths)  # the old blocks disagree
    assert render(paths) and not render(paths) and problems(paths) == []
    add(paths, "r", "One more.")
    assert problems(paths) == []
    shown = subprocess.run(["git", "-C", str(tmp_path), "show", "--name-only", "--format=", "HEAD"],
                           capture_output=True, text=True, check=True).stdout.split()
    assert "README.md" in shown and str(paths.log.relative_to(tmp_path)) in shown
    assert "n := 9," in paths.readme.read_text()  # 8 breaks at the start, one more


def test_a_hand_edit_inside_a_block_is_found(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text(README)
    paths = started(tmp_path)
    render(paths)
    paths.readme.write_text(paths.readme.read_text().replace("Mam 1 − q", "Mam 0 − q"))
    assert any("README" in problem for problem in problems(paths))
    paths.readme.write_text(paths.readme.read_text().replace("Some prose", "Other prose"))  # outside: fine
    render(paths)
    assert problems(paths) == []


def test_a_lagging_readme_does_not_block_a_change_and_is_cured_by_it(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text(README)
    paths = started(tmp_path)
    assert problems(paths) == [README_LAGS] and problems(paths, readme=False) == []
    add(paths, "r", "Logged while the README lagged.")
    assert problems(paths) == []


# What anyone may have in a file: their own lines, whatever their ends, and the README's generated blocks anywhere among
# them, with anything inside.
own = st.text(st.sampled_from("ab ż#\n\r\t`<!->"), max_size=12)
held = st.sampled_from(["", "old\n", "```\nby hand\n```\n"])
blocks = st.builds(lambda name, inside: f"<!-- generated: {name} -->\n{inside}<!-- /generated -->", st.sampled_from(["answer", "stats", "awards"]), held)
contents = st.none() | st.lists(own | blocks, max_size=5).map(lambda parts: "\n".join(parts).encode())
FILES = ("README.md", "notes.txt", "docs/a b.md")
Files = dict[str, bytes | None]
versions = st.fixed_dictionaries({name: contents for name in FILES})


def put(root: Path, files: Files) -> None:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(content)


def without_blocks(content: bytes | None) -> str | None:
    """A file's text with what its generated blocks hold taken out: all that is someone's own."""
    return None if content is None else GENERATED.sub(lambda m: m[1] + m[4], content.decode())


def everyones(root: Path) -> dict[tuple[str, str], tuple[str, str | None]]:
    """Every file that is not the log's, in the last commit, in the index and on the disk: its mode, and its text but for
    what its generated blocks hold."""
    of_the_log = {str(p.relative_to(root)) for p in [*Paths(root).protected(), Paths(root).lock]}
    found: dict[tuple[str, str], tuple[str, str | None]] = {}
    for line in git(root, "ls-tree", "-r", "-z", "HEAD").decode().split("\0")[:-1]:
        mode, name = line.split(" ")[0], line.split("\t", 1)[1]
        found["commit", name] = (mode, without_blocks(git(root, "show", f"HEAD:{name}")))
    for line in git(root, "ls-files", "-s", "-z").decode().split("\0")[:-1]:
        (mode, held, stage), name = line.split("\t", 1)[0].split(" "), line.split("\t", 1)[1]
        found["index" if stage == "0" else f"merged, {stage}", name] = (mode, without_blocks(git(root, "cat-file", "blob", held)))
    for path in root.rglob("*"):
        name = str(path.relative_to(root))
        if path.is_file() and not name.startswith(".git/"):
            found["disk", name] = (oct(path.stat().st_mode), without_blocks(path.read_bytes()))
    return {where: what for where, what in found.items() if where[1] not in of_the_log}


operations = st.lists(st.sampled_from(["add", "fix", "deliver", "undeliver", "render"]), min_size=1, max_size=3)


@settings(deadline=None, max_examples=30)
@given(committed=versions, staged=versions, on_disk=versions, mode=st.sampled_from([0o644, 0o664, 0o755]), run=operations)
def test_the_cli_changes_nothing_of_anyone_elses_anywhere(committed: Files, staged: Files, on_disk: Files, mode: int,
                                                           run: list[str]) -> None:
    # Regression: its commits took the whole README from the disk, with whatever someone was writing there.
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        checkout(root)
        paths = started(root)
        add(paths, "r", "The first.")
        for files, then in ((committed, "commit"), (staged, "index"), (on_disk, "disk")):
            put(root, files)
            if then != "disk":
                git(root, "add", "-A", "--", *{n for n in FILES if (root / n).exists() or git(root, "ls-files", "--", n)} or ["docs"])
            if then == "commit":
                git(root, "commit", "-q", "--allow-empty", "-m", "someone's")
        if paths.readme.exists():
            paths.readme.chmod(mode)
        before = everyones(root)
        for number, operation in enumerate(run):
            if operation == "add":
                add(paths, "r", f"Number {number}.")
            elif operation == "fix":
                fix(paths, add(paths, "r", f"To fix, {number}."), "done")
            elif operation == "deliver":
                deliver(paths, f"Thing {number}.")
            elif operation == "undeliver":
                deliver(paths, f"Not a thing, {number}.")
                undeliver(paths, f"Not a thing, {number}.", "it was not")
            else:
                render(paths)
        assert everyones(root) == before
        # And its own work is whole in all three: the log's files the same, the blocks up to date.
        for path in paths.protected():
            if path.exists():
                relative = str(path.relative_to(root))
                assert git(root, "show", f"HEAD:{relative}") == git(root, "show", f":{relative}") == path.read_bytes()
        counters = current(paths)
        for where, file in before:
            if file == "README.md":
                text = (git(root, "show", "HEAD:README.md") if where == "commit" else git(root, "show", ":README.md")
                        if where == "index" else paths.readme.read_bytes()).decode()
                assert rendered(text, counters, paths.log.read_text()) == text


@settings(deadline=None, max_examples=12)
@given(theirs=contents, at=st.integers(1, 3))
def test_a_commit_someone_makes_meanwhile_is_kept(theirs: bytes | None, at: int) -> None:
    # Their commits land right before each of the first ``at`` times this one is about to become the last.
    with tempfile.TemporaryDirectory() as name, pytest.MonkeyPatch.context() as patched:
        root = Path(name)
        checkout(root)
        paths = started(root)
        made: list[str] = []
        ours = defects.git

        def meanwhile(paths: Paths, *args: str, index: Path | None = None, given: str = "") -> str:
            if args[0] == "update-ref" and len(made) < at:
                blob = subprocess.run(["git", "-C", name, "hash-object", "-w", "--stdin"], input=theirs or b"", check=True,
                                      capture_output=True).stdout.decode().strip()
                env = {**os.environ, "GIT_INDEX_FILE": str(root / ".git/theirs")}
                for command in (["read-tree", "HEAD"], ["update-index", "--add", "--cacheinfo", f"100644,{blob},their{len(made)}.txt"]):
                    subprocess.run(["git", "-C", name, *command], env=env, check=True, capture_output=True)
                tree = subprocess.run(["git", "-C", name, "write-tree"], env=env, check=True, capture_output=True).stdout.decode().strip()
                made.append(git(root, "commit-tree", tree, "-p", "HEAD", "-m", "theirs").decode().strip())
                git(root, "update-ref", "HEAD", made[-1])
            return ours(paths, *args, index=index, given=given)

        patched.setattr(defects, "git", meanwhile)
        add(paths, "r", "At the same time.")
        assert len(made) == at
        assert git(root, "rev-list", "--parents", "-n", "1", "HEAD").decode().split()[1] == made[-1]  # on top of all of theirs
        assert {f"their{n}.txt" for n in range(at)} <= set(git(root, "ls-tree", "--name-only", "HEAD").decode().split())
        assert git(root, "show", f"HEAD:{paths.log.relative_to(root)}") == paths.log.read_bytes()


@settings(deadline=None, max_examples=8)
@given(one=own, other=own)
def test_a_merge_someone_is_in_the_middle_of_stays_as_it_is(one: str, other: str) -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        checkout(root)
        (root / "README.md").write_bytes(b"base\n")
        git(root, "add", "README.md")
        paths = started(root)
        git(root, "commit", "-q", "-m", "base")
        trunk = git(root, "symbolic-ref", "--short", "HEAD").decode().strip()
        git(root, "checkout", "-q", "-b", "side")
        for branch, text in (("side", f"side {other}"), (trunk, f"trunk {one}")):
            git(root, "checkout", "-q", branch)
            (root / "README.md").write_bytes(text.encode())
            git(root, "commit", "-q", "-am", branch)
        assert subprocess.run(["git", "-C", name, "merge", "-q", "side"], capture_output=True).returncode != 0
        before = everyones(root), git(root, "ls-files", "-u"), git(root, "rev-parse", "MERGE_HEAD")
        add(paths, "r", "During a merge.")
        assert (everyones(root), git(root, "ls-files", "-u"), git(root, "rev-parse", "MERGE_HEAD")) == before
        assert len(git(root, "rev-list", "--parents", "-n", "1", "HEAD").split()) == 2  # an ordinary commit, not the merge


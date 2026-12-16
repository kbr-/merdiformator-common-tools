"""The defects log and its counters: changed only together, atomically, through merdiformator-defects."""

from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction

import mpmath

from merdiformator_tools.defect_posterior import regularized_gamma
import json
import os
from pathlib import Path
import subprocess

from hypothesis import given, settings, strategies as st
import pytest

from merdiformator_tools.defects import (APPENDED, README_LAGS, Counters, Inconsistent, Paths, add, answer_line, closed_form_q, current, deliver, doubt, exact, fix, impairment, init, problems, q_digits, render, rendered)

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
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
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


def test_the_cli_commits_exactly_its_files(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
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
    a, x = exact(c)
    first, second, third = line.split("\n")
    assert first.startswith("Niech Γ(s) := ") and "erf(z) := " in first
    assert second == (f"Niech n := {breaks}, x := {x} oraz q := erf(√x) − e⁻ˣ · Σₖ₌₀ⁿ⁻¹ xᵏ⁺½ / Γ(k + 3/2).")
    assert third == f"Mam 1 − q pewności, że jestem upośledzony, gdzie q = {q_digits(c)}."
    assert a == Fraction(2 * breaks + 1, 2) and x == (Fraction(1, 1000) + deliveries) / 2
    assert regularized_gamma(float(a), float(x)) == doubt(c)  # the same q the model computes


def test_the_digits_are_those_of_the_stated_formula() -> None:
    c = Counters(26, 80, 1, 26, 80, "t", "")
    line = answer_line(c).split("\n")[2]
    assert line.startswith("Mam 1 − q pewności, że jestem upośledzony, gdzie q = 1,97115839175")
    assert line.endswith("…·10⁻³⁶.")
    shown = line.split("q = ")[1].split("…")[0].replace(",", "")
    assert len(shown) == 30
    a, x = exact(c)
    with mpmath.workdps(120):
        stated = closed_form_q(int(a - Fraction(1, 2)), x, 120)
        digits = int(mpmath.floor(stated * mpmath.power(10, 29 + 36)))
    assert str(digits) == shown  # the formula in the answer gives the digits in the answer


@given(st.integers(0, 60), st.integers(0, 200))
def test_the_digits_are_cut_from_q_not_rounded(deliveries: int, breaks: int) -> None:
    c = Counters(deliveries, breaks, 1, deliveries, breaks, "t", "")
    text = q_digits(c, 12)
    mantissa, _, power = text.partition("…·10")
    exponent = int(power.translate(str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")))
    digits = mantissa.replace(",", "")
    a_, x = exact(c)
    with mpmath.workdps(200):  # far more precision than the 12 digits checked
        q = mpmath.gammainc(mpmath.mpf(a_.numerator) / a_.denominator, 0,
                            mpmath.mpf(x.numerator) / x.denominator, regularized=True)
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


def test_generated_blocks_are_rewritten_and_nothing_else() -> None:
    c = Counters(28, 102, 1, 28, 102, "t", "")
    once = rendered(README, c)
    assert "old answer" not in once and "old stats" not in once
    assert "Some prose that stays." in once and once.startswith("# repo\n")
    assert f"$ uv run merdiformator-defects answer\n{answer_line(c)}\n" in once
    assert "102 breaks in 28 deliveries" in once
    assert once.count("<!-- generated: ") == 2 and once.count("<!-- /generated -->") == 2  # markers kept
    assert rendered(once, c) == once  # idempotent
    assert rendered("# no markers\n", c) == "# no markers\n"


def test_every_change_rewrites_the_readme_in_the_same_commit(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
    (tmp_path / "README.md").write_text(README)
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

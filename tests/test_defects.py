"""The defects log and its counters: changed only together, atomically, through merdiformator-defects."""

from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import subprocess

from hypothesis import given, settings, strategies as st
import pytest

from merdiformator_tools.defects import (APPENDED, Counters, Inconsistent, Paths, add, answer_line, current, deliver,
                                         fix, impairment, init, problems)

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


@pytest.mark.parametrize("tamper", ["log", "counters", "ledger", "id"])
def test_a_change_around_the_cli_is_found_and_blocks_the_cli(tmp_path: Path, tamper: str) -> None:
    paths = started(tmp_path)
    add(paths, "webm-avif-tooling", "One.")
    deliver(paths, "one")
    if tamper == "log":
        paths.log.write_text(paths.log.read_text() + "- sneaked in\n")
    elif tamper == "counters":
        data = json.loads(paths.counters.read_text())
        data["breaks"] -= 1
        paths.counters.write_text(json.dumps(data))
    elif tamper == "ledger":
        paths.ledger.write_text(paths.ledger.read_text() + "x\tsneaked\n")
    else:
        text = paths.log.read_text().replace("[D-0001]", "[D-0007]")
        paths.log.write_text(text)
        data = json.loads(paths.counters.read_text())
        import hashlib
        data["log_sha256"] = hashlib.sha256(text.encode()).hexdigest()
        paths.counters.write_text(json.dumps(data))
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


def test_the_cli_commits_exactly_its_files(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
    (tmp_path / "other.txt").write_text("staged elsewhere")
    subprocess.run(["git", "-C", str(tmp_path), "add", "other.txt"], check=True)
    paths = started(tmp_path)
    add(paths, "webm-avif-tooling", "Committed with its counter.")
    shown = subprocess.run(["git", "-C", str(tmp_path), "show", "--name-only", "--format=%s", "HEAD"],
                           capture_output=True, text=True, check=True).stdout.split("\n")
    assert shown[0] == "defects: D-0001 Committed with its counter."
    assert sorted(f for f in shown[1:] if f) == ["data/counters.json", "docs/defects.md"]
    status = subprocess.run(["git", "-C", str(tmp_path), "status", "--short"], capture_output=True, text=True,
                            check=True).stdout
    assert "A  other.txt" in status  # still staged, not committed with the log


@settings(max_examples=30)
@given(st.integers(0, 200), st.integers(0, 200))
def test_the_answer_is_the_rounds_criterion(deliveries: int, breaks: int) -> None:
    c = Counters(deliveries, breaks, 1, deliveries, breaks, "t", "")
    line = answer_line(c)
    assert line.startswith("Mam ") and line.endswith("% pewności, że jestem upośledzony.")
    assert line == f"Mam {impairment(c) * 100:.1f}".replace(".", ",") + "% pewności, że jestem upośledzony."

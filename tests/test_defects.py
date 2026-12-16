"""The defects log and its counters: changed only together, atomically, through merdiformator-defects."""

from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import subprocess

from hypothesis import given, settings, strategies as st
import pytest

from merdiformator_tools.defects import (Counters, Inconsistent, Paths, add, answer_line, current, deliver, fix,
                                         impairment, init, place, problems)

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


def section_of(log: str, needle: str) -> tuple[str, str]:
    """The ## and ### headings above the line holding ``needle``."""
    lines = log.split("\n")
    at = next(i for i, line in enumerate(lines) if needle in line)
    h2 = next(lines[i] for i in range(at, -1, -1) if lines[i].startswith("## "))
    h3 = next((lines[i] for i in range(at, -1, -1) if lines[i].startswith("### ")
               and i > lines.index(h2)), "")
    return h2, h3


def test_add_places_each_kind_and_counts_it(tmp_path: Path) -> None:
    paths = started(tmp_path)
    assert add(paths, "webm-avif-tooling", "A new open swap defect.") == "D-0001"
    assert add(paths, "webm-avif-tooling", "A fixed one.", fixed="by X, checked by Y") == "D-0002"
    assert add(paths, "merdiformator-common-tools", "A new repo's defect.") == "D-0003"
    assert add(paths, "webm-avif-tooling", "A reasoning slip.", reasoning=True) == "D-0004"
    assert add(paths, "brand-new-repo", "Its reasoning slip.", reasoning=True) == "D-0005"
    log = paths.log.read_text()
    assert section_of(log, "[D-0001]") == ("## Head swap (webm-avif-tooling, faceswap-tooling)", "### Open")
    assert section_of(log, "[D-0002]") == ("## Head swap (webm-avif-tooling, faceswap-tooling)", "### Fixed")
    assert "  Fixed: by X, checked by Y" in log
    assert section_of(log, "[D-0003]") == ("## merdiformator-common-tools", "### Open")
    assert section_of(log, "[D-0004]") == ("## Reasoning defects",
                                           "### webm-avif-tooling and faceswap-tooling (clips, head swap)")
    assert section_of(log, "[D-0005]") == ("## Reasoning defects", "### brand-new-repo")
    assert log.index("## merdiformator-common-tools") < log.index("## Worked")
    for old in ("An old reasoning entry.", "An old open swap entry.", "An old fixed swap entry.", "went right"):
        assert old in log
    assert "\n\n\n" not in log
    c = current(paths)
    assert (c.breaks, c.deliveries, c.next_id) == (13, 15, 6)
    assert problems(paths) == []


def test_fix_moves_an_open_entry_under_its_sections_fixed(tmp_path: Path) -> None:
    paths = started(tmp_path)
    add(paths, "webm-avif-tooling", "Ears beside the head.")
    fix(paths, "D-0001", "DiffuEraser masked to the head, checked on necks.png")
    fix(paths, "An old open swap entry", "by a test")
    log = paths.log.read_text()
    assert section_of(log, "[D-0001]") == ("## Head swap (webm-avif-tooling, faceswap-tooling)", "### Fixed")
    assert section_of(log, "An old open swap entry") == ("## Head swap (webm-avif-tooling, faceswap-tooling)",
                                                         "### Fixed")
    assert "  Fixed: DiffuEraser masked to the head, checked on necks.png" in log
    assert current(paths).breaks == 9  # a fix counts nothing
    with pytest.raises(ValueError):
        fix(paths, "D-0001", "again")  # no longer under Open
    with pytest.raises(ValueError):
        fix(paths, "old", "ambiguous: several entries hold it")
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


def test_place_into_an_empty_log() -> None:
    log = place("", "repo-x", False, False, "- [D-0001] x\n")
    assert log.startswith("# Defects log\n\n## repo-x\n\n### Open\n\n- [D-0001] x\n")

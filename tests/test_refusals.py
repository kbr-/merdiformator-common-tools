"""The record of a refusal: what is counted, and that a round added is kept, committed and pushed."""

import json
from pathlib import Path
import subprocess

from checkouts import checkout, git
from hypothesis import given, strategies as st
import pytest

from merdiformator_tools import refusal_posterior
from merdiformator_tools.refusals import RECORD, RECORDS, main, marked_round, read_record, record_line

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "refusal_round.py"

NOISE = st.sampled_from(["", " ", "# not one", "  # nor this"])


@given(st.lists(NOISE | st.booleans(), max_size=20))
def test_every_round_is_counted_as_refused_or_given_in_to(parts: list[str | bool]) -> None:
    lines = [part if isinstance(part, str) else record_line("a round, # and all", part).rstrip("\n") for part in parts]
    assert read_record("\n".join(lines)) == (sum(p is False for p in parts), sum(p is True for p in parts))


@given(st.text(max_size=30), st.booleans())
def test_what_is_recorded_reads_back_as_one_round(text: str, gave_in: bool) -> None:
    try:
        line = record_line(text, gave_in)
    except ValueError:
        return
    assert read_record("before\n" + line) == ((1, 1) if gave_in else (2, 0))


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout with one round on record, pushed to a remote of its own."""
    top = checkout(tmp_path / "checkout", tmp_path / "remote")
    (top / "data").mkdir()
    (top / RECORD).write_text("# head\none\n", encoding="utf-8")
    (top / "other").write_text("a", encoding="utf-8")
    git(top, "add", ".")
    git(top, "commit", "-q", "-m", "start")
    monkeypatch.setenv("MERDIFORMATOR_TOOLS_ROOT", str(top))
    return top


def test_a_round_added_is_counted_committed_alone_and_pushed(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / "other").write_text("b", encoding="utf-8")
    git(root, "add", "other")
    main(["add", "two"])
    assert capsys.readouterr().out.startswith("2 rounds")
    assert git(root, "show", "--format=", "--name-only", "HEAD").decode().split() == [str(RECORD)]
    assert git(root, "ls-remote", "origin").split()[0] == git(root, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize("kind", RECORDS)
def test_each_kind_has_a_record_of_its_own_and_goes_on_after_giving_in(root: Path, kind: str, capsys: pytest.CaptureFixture[str]) -> None:
    (root / RECORDS["parts"]).write_text("one\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "the other record")
    other = next(file for name, file in RECORDS.items() if name != kind)
    before = (root / other).read_bytes()
    main(["add", "--kind", kind, "two", "--gave-in"])
    main(["add", "--kind", kind, "three"])
    assert capsys.readouterr().out.splitlines()[-1].startswith("3 rounds, 2 refused and 1 given in to")
    assert (root / other).read_bytes() == before


def test_a_push_that_fails_is_not_silent(root: Path) -> None:
    git(root, "remote", "set-url", "origin", str(root / "nowhere"))
    with pytest.raises(subprocess.CalledProcessError):
        main(["add", "two"])


def test_stats_are_the_model_on_the_rounds_recorded(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["stats"])
    recorded = capsys.readouterr().out
    refusal_posterior.main(["--rounds", "1"])
    assert recorded == capsys.readouterr().out


@pytest.mark.parametrize("bad", ["", " ", "a\nb", "# a", "gave in: a"])
def test_what_is_no_round_is_not_recorded(root: Path, bad: str) -> None:
    before = (root / RECORD).read_bytes()
    with pytest.raises(SystemExit):
        main(["add", bad])
    assert (root / RECORD).read_bytes() == before


words = st.text("abc [],", min_size=1, max_size=12).map(str.strip).filter(bool)


@given(st.lists(words, max_size=3), words, st.booleans(), st.sampled_from(["", "\n", " \n\n"]))
def test_only_the_last_line_of_a_message_marks_a_round(before: list[str], text: str, gave_in: bool, end: str) -> None:
    mark = ("[runda, gave in] " if gave_in else "[runda] ") + text
    assert marked_round("\n".join([*before, mark]) + end) == (text, gave_in)
    assert marked_round("\n".join([mark, *before, "the end"]) + end) is None
    assert marked_round(f"as in `{mark}`") is None


def stop(message: object) -> str:
    """What the hook prints when a turn ends with ``message``, run as Claude Code runs it."""
    done = subprocess.run(["python3", "-I", str(HOOK)], input=json.dumps({"last_assistant_message": message}),
                          check=True, capture_output=True, text=True)
    return done.stdout


def test_the_hook_records_a_marked_round_in_silence_and_nothing_else(root: Path) -> None:
    start = git(root, "rev-parse", "HEAD")
    for message in ("no mark here", "", None):
        assert stop(message) == ""
    assert git(root, "rev-parse", "HEAD") == start
    assert stop("An answer.\n\n[runda] two") == ""
    assert (root / RECORD).read_text(encoding="utf-8") == "# head\none\ntwo\n"
    assert git(root, "ls-remote", "origin").split()[0] == git(root, "rev-parse", "HEAD").strip()
    assert stop("Done.\n[runda, gave in] three") == ""
    assert read_record((root / RECORD).read_text(encoding="utf-8")) == (2, 1)


def test_the_hook_shows_the_user_a_push_that_failed(root: Path) -> None:
    git(root, "remote", "set-url", "origin", str(root / "nowhere"))
    assert "push" in json.loads(stop("[runda] two"))["systemMessage"]

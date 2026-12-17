"""The log of prompt suggestions: whatever is said, every entry is kept, readable, committed alone and pushed."""

from pathlib import Path
import subprocess
import tempfile

from hypothesis import given, settings, strategies as st
import pytest

from merdiformator_tools.autocomplete import ID, LOG, main


def git(where: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(where), *args], check=True, capture_output=True).stdout


said = st.text(st.sampled_from("ab -\n\t\"'#[]A0łż🧠"), min_size=1, max_size=150).filter(lambda t: t.strip() and not ID.search(" ".join(t.split())))


@settings(deadline=None, max_examples=15)
@given(st.lists(st.tuples(said, said), min_size=1, max_size=4), st.text("xy\n", max_size=5))
def test_every_entry_is_kept_readable_committed_alone_and_pushed(entries: list[tuple[str, str]], others: str) -> None:
    with tempfile.TemporaryDirectory() as name, pytest.MonkeyPatch.context() as patched:
        root, remote = Path(name) / "checkout", Path(name) / "remote"
        (root / "docs").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        git(Path(name), "init", "-q", str(root))
        for key, value in (("user.name", "t"), ("user.email", "t@t"), ("core.autocrlf", "false")):
            git(root, "config", key, value)
        git(root, "remote", "add", "origin", str(remote))
        (root / LOG).write_text("# The log\n", encoding="utf-8")
        (root / "theirs").write_text("before", encoding="utf-8")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "start")
        (root / "theirs").write_text("staged" + others, encoding="utf-8")
        git(root, "add", "theirs")
        patched.setenv("MERDIFORMATOR_TOOLS_ROOT", str(root))
        for number, (suggestion, answer) in enumerate(entries, 1):
            before = (root / LOG).read_bytes()
            main(["add", "--", suggestion, answer])
            after = (root / LOG).read_bytes()
            assert after.startswith(before)
            # Read back as words: all that was said, under the next number, and nothing else.
            assert after[len(before):].decode().split() == f'- [A-{number:04d}] "{" ".join(suggestion.split())}" The user: "{" ".join(answer.split())}"'.split()
            assert git(root, "show", "--format=", "--name-only", "HEAD").decode().split() == [str(LOG)]
            assert git(root, "show", f"HEAD:{LOG}") == after
            assert git(root, "ls-remote", "origin").split()[0] == git(root, "rev-parse", "HEAD").strip()
        assert git(root, "show", ":theirs").decode() == "staged" + others  # what someone has staged stays so


@pytest.mark.parametrize("pair", [("", "no"), ("yes", " \n"), ("see [A-0001]", "no"), ("yes", "[A-0009]")])
def test_what_is_no_entry_is_refused_and_changes_nothing(pair: tuple[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / LOG).write_text("# The log\n", encoding="utf-8")
    monkeypatch.setenv("MERDIFORMATOR_TOOLS_ROOT", str(tmp_path))
    with pytest.raises(SystemExit):
        main(["add", *pair])
    assert (tmp_path / LOG).read_text(encoding="utf-8") == "# The log\n"

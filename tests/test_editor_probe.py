"""The editor probe's stubs record every call and nothing else."""

from pathlib import Path
import subprocess

from merdiformator_tools.editor_probe import STUBBED, Result, calls, report, stubs


def test_every_stub_records_its_call_and_opens_nothing(tmp_path: Path) -> None:
    bin_dir = stubs(tmp_path)
    for name in STUBBED:
        done = subprocess.run([str(bin_dir / name), "--wait", "file.txt"], capture_output=True, text=True)
        assert done.returncode == 0 and done.stdout == ""
    assert calls(tmp_path) == [f"{name} --wait file.txt" for name in STUBBED]
    stubs(tmp_path)  # again: the links are kept
    assert calls(tmp_path) == [f"{name} --wait file.txt" for name in STUBBED]


def test_the_report_says_what_was_seen() -> None:
    seen = report(Result(["code --wait /x/probe.txt"], "x\nSave and close the editor to continue...\n", False))
    assert "editor calls: 1" in seen and "code --wait /x/probe.txt" in seen
    assert "file written: no" in seen and "'close the editor' on screen: yes" in seen
    assert report(Result([], "typed, never sent\n", False)).startswith("UNDECIDED")
    quiet = report(Result([], "done\n", True))
    assert "editor calls: none" in quiet and "file written: yes" in quiet and "on screen: no" in quiet

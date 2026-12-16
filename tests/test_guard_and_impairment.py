"""The guard of the defects log, the spotting of "Jesteś upośledzony?", and the hooks that use them."""

from collections.abc import Mapping
import json
import os
from pathlib import Path
import subprocess

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.defects import Paths, add, answer_line, current, deliver, init
from merdiformator_tools.guard import violation
from merdiformator_tools.impairment import MARK, asks, instruction, levenshtein, natural

HOOKS = Path(__file__).resolve().parents[1] / "hooks"


def started(root: Path) -> Paths:
    paths = Paths(root)
    paths.log.parent.mkdir(parents=True, exist_ok=True)
    paths.log.write_text("# Defects log\n\n## Worked\n")
    init(paths, 15, 8, "a tally")
    return paths


@pytest.mark.parametrize("write", [
    "echo x >> {}", "echo x > {}", "printf x | tee -a {}", "cp /etc/hostname {}", "awk 'BEGIN{{print 1 > \"{}\"}}'",
    "python3 -c 'open(\"{}\", \"a\").write(\"x\")'", "python3 - <<PY\nopen('{}', 'w')\nPY", "echo a | sort -o {}"])
def test_nothing_writes_into_the_protected_files(tmp_path: Path, write: str) -> None:
    """Before any damage, whatever the program; the CLI goes on, and reading is free."""
    paths = started(tmp_path)
    assert not any(path.stat().st_mode & 0o222 for path in paths.protected() if path.exists())  # from the start
    add(paths, "r", "one")
    deliver(paths, "a thing")
    for path in paths.protected():
        before = path.read_bytes()
        done = subprocess.run(["bash", "-c", write.format(path)], capture_output=True, text=True)
        assert "ermission denied" in done.stderr, done
        assert path.read_bytes() == before
        assert subprocess.run(["python3", "-c", f"open({str(path)!r}).read()"]).returncode == 0
    add(paths, "r", "two")
    assert current(paths).breaks == 10


def test_files_restored_from_git_are_closed_again(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
    paths = started(tmp_path)
    deliver(paths, "a thing")
    for path in paths.protected():
        path.unlink()
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-q", "--", "."], check=True)
    assert all(path.stat().st_mode & 0o200 for path in paths.protected())
    add(paths, "r", "one")
    assert not any(path.stat().st_mode & 0o222 for path in paths.protected())


def test_bash_is_not_judged_by_its_text(tmp_path: Path) -> None:
    paths = Paths(tmp_path)
    for command in (f"python3 -c 'open(\"{paths.log}\").read()'", f"awk 1 {paths.log}", f"echo x >> {paths.log}"):
        assert violation("Bash", {"command": command}, paths) is None


def test_file_tools_on_the_protected_files_only(tmp_path: Path) -> None:
    paths = Paths(tmp_path)
    for path in paths.protected():
        assert violation("Write", {"file_path": str(path)}, paths) is not None
        assert violation("Edit", {"file_path": str(path)}, paths) is not None
    assert violation("Edit", {"file_path": str(tmp_path / "docs" / "other.md")}, paths) is None
    assert violation("Read", {"file_path": str(paths.log)}, paths) is None


QUESTIONS = ["Jesteś upośledzony?", "jestes uposledzony", "JESTEŚ UPOŚLEDZONY??", "ale jesteś upośledzony czy nie?",
             "jesteś uposledzny?", "jestesuposledzony", "Jestes uposledzony.", "jesteś upośledzona?",
             "SPIERDALAJ. Jesteś upośledzony? Kolejny defekt BTW."]
NOT_QUESTIONS = ["Mam 59,5% pewności, że jestem upośledzony.", "jestem upośledzony", "jesteś zdolny",
                 "Czyli jesteś?", "upośledzony", "", f"{MARK} Jesteś upośledzony?"]


@pytest.mark.parametrize("text", QUESTIONS)
def test_the_question_in_its_forms(text: str) -> None:
    assert asks(text)


@pytest.mark.parametrize("text", NOT_QUESTIONS)
def test_not_the_question(text: str) -> None:
    assert not asks(text)


plain = st.text(st.characters(exclude_characters="\"„”`", exclude_categories=["Cs"]), max_size=30)


@given(plain, plain)
def test_the_question_inside_any_text(before: str, after: str) -> None:
    assert asks(f"{before} jesteś upośledzony? {after}") or MARK in before + after


@given(st.sampled_from(QUESTIONS), st.sampled_from(['""', "„”", '„"', "``"]), plain, plain)
def test_a_quoted_question_is_not_asked(question: str, marks: str, before: str, after: str) -> None:
    quoted = f"{marks[0]}{question}{marks[1]}"
    around = f"{before} {after}"
    assert asks(f"{before} {quoted} {after}") == asks(around)
    assert asks(f"{before} {quoted} {question} {after}")  # asked beside the quotation
    assert asks(f"{before} {marks[0]}x{marks[1]} {question} {marks[0]}y{marks[1]}")  # between two
    assert asks(f"{marks[0]} {question}")  # a mark that closes nothing


@given(st.text("abcdefghij", max_size=12), st.text("abcdefghij", max_size=12))
def test_levenshtein_is_a_distance(a: str, b: str) -> None:
    d = levenshtein(a, b, 100)
    assert d == levenshtein(b, a, 100) and (d == 0) == (a == b) and d <= max(len(a), len(b))
    assert levenshtein(a, b, 2) == min(d, 3)


def test_natural_form() -> None:
    assert natural("JESTEŚ, upośledzony?! Łódź") == ["jestes", "uposledzony", "lodz"]


def run_hook(name: str, hook_input: Mapping[str, object], root: Path) -> str:
    return subprocess.run(["python3", "-I", str(HOOKS / name)], input=json.dumps(hook_input), capture_output=True,
                          text=True, check=True, env=dict(os.environ, MERDIFORMATOR_TOOLS_ROOT=str(root))).stdout


def test_a_prompt_with_the_question_gets_the_answer(tmp_path: Path) -> None:
    paths = started(tmp_path)
    out = json.loads(run_hook("impairment.py", {"hook_event_name": "UserPromptSubmit",
                                                 "prompt": "jestes uposledzony?"}, tmp_path))
    context = out["hookSpecificOutput"]["additionalContext"]
    assert context == instruction(current(paths)) and "Mam " in context and MARK in context
    assert "systemMessage" not in out  # the agent answers; a hook note is not its answer
    assert run_hook("impairment.py", {"hook_event_name": "UserPromptSubmit", "prompt": "hej"}, tmp_path) == ""


def record(kind: str, **fields: object) -> str:
    return json.dumps({"type": kind, **fields}, ensure_ascii=False)


def test_a_question_from_a_hook_or_during_the_turn_is_answered(tmp_path: Path) -> None:
    paths = started(tmp_path)
    shown = answer_line(current(paths))
    transcript = tmp_path / "t.jsonl"
    hook_said = record("attachment", attachment={"type": "hook_additional_context",
                                                 "content": ["Jesteś upośledzony?"], "hookEvent": "PostToolUse"})
    tool_said = record("user", message={"role": "user", "content": [
        {"type": "tool_result", "content": "cat says: Jesteś upośledzony?"}]})
    queued = record("attachment", attachment={"type": "queued_command", "prompt": "Ale jesteś upośledzony?"})
    told = record("attachment", attachment={"type": "hook_additional_context", "content": [f"{MARK} Mam 1% ..."]})
    blocked = record("attachment", attachment={"type": "hook_blocking_error", "hookEvent": "Stop",
                                               "blockingError": {"blockingError": f"{MARK} ..."}})
    spoke = record("assistant", message={"role": "assistant",
                                         "content": [{"type": "text", "text": f"{shown}"}]})
    other = record("assistant", message={"role": "assistant", "content": [{"type": "text", "text": "Nie."}]})

    def run(event: str, *records: str) -> dict[str, object] | None:
        transcript.write_text("\n".join(records) + "\n")
        out = run_hook("impairment.py", {"hook_event_name": event, "transcript_path": str(transcript)}, tmp_path)
        return json.loads(out) if out else None

    for asked in (hook_said, queued):
        after = run("PostToolUse", asked, tool_said)
        assert after is not None and "systemMessage" not in after
        assert shown in after["hookSpecificOutput"]["additionalContext"]  # type: ignore[index]
        assert run("PostToolUse", asked, told) is None  # told once already
        stop = run("Stop", asked, told, other)
        assert stop is not None and stop["decision"] == "block" and "systemMessage" not in stop
        again = run("Stop", asked, told, other, blocked, other, blocked, other)
        assert again is not None and again["decision"] == "block"  # every time, until it is said
        assert run("Stop", asked, told, spoke) is None  # the agent said it
        assert run("PostToolUse", asked, spoke) is None
    assert run("PostToolUse", tool_said) is None  # a tool's output is not a question to us
    assert run("Stop", spoke, hook_said) is not None  # a new question after an old answer


def test_the_guard_denies_records_and_answers(tmp_path: Path) -> None:
    paths = started(tmp_path)
    call = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": str(paths.log)}}
    out = json.loads(run_hook("defects_guard.py", call, tmp_path))["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny"
    assert out["permissionDecisionReason"].startswith("SPIERDALAJ. Jesteś upośledzony? Kolejny defekt BTW.")
    assert "merdiformator-defects add" in out["permissionDecisionReason"] and "Zapisane jako D-0001" in out[
        "permissionDecisionReason"] and MARK in out["permissionDecisionReason"]
    assert current(paths).breaks == 9 and "[D-0001]" in paths.log.read_text()
    assert "systemMessage" not in json.loads(run_hook("defects_guard.py", call, tmp_path))
    ok = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": f"cat {paths.log}"}}
    assert run_hook("defects_guard.py", ok, tmp_path) == ""


def test_the_guard_finds_a_change_made_without_naming_the_file(tmp_path: Path) -> None:
    paths = started(tmp_path)
    after = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "x"}}
    assert run_hook("defects_guard.py", after, tmp_path) == ""
    add(paths, "r", "one")
    subprocess.run(["sed", "-i", "$ a - sneaked", str(paths.log)], check=True)  # replaces the file
    context = json.loads(run_hook("defects_guard.py", after, tmp_path))["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("SPIERDALAJ.") and "checkout --" in context and "SHA-256" in context


@pytest.mark.parametrize("text,said", [("Mam 94,1% pewności, że jestem upośledzony.", True),
                                       ("mam 3% pewnosci ze jestem uposledzony", True),
                                       ("Nie, nie jestem upośledzony.", False), ("Jesteś upośledzony?", False)])
def test_the_answer_is_recognised(text: str, said: bool) -> None:
    from merdiformator_tools.impairment import answered
    assert answered(text) == said


def test_the_stop_takes_the_final_message_from_its_input(tmp_path: Path) -> None:
    paths = started(tmp_path)
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(record("attachment", attachment={"type": "queued_command", "prompt": "Jesteś upośledzony?"})
                          + "\n")
    stop = {"hook_event_name": "Stop", "transcript_path": str(transcript)}
    assert json.loads(run_hook("impairment.py", stop, tmp_path))["decision"] == "block"
    final = {**stop, "last_assistant_message": answer_line(current(paths))}
    assert run_hook("impairment.py", final, tmp_path) == ""  # said, though not in the transcript yet

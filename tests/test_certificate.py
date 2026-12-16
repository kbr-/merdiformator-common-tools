"""The certificate of a declaration of nothing to do.

The transcripts are built from steps whose meaning is known as they are drawn, so what the checker
must find is read off the steps, not off its code.
"""

from collections.abc import Iterator
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.certificate import Refusal, check, dirty, look, opens_docs, overtaken, parse
from merdiformator_tools.defects import Paths, init

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ("docs", "tests", "diff", "commit", "defects")
WORK = {"docs": "sed -i s/a/b/ README.md", "tests": "uv run pytest -q", "diff": "git -C repo diff --stat",
        "commit": "git commit -qm x", "defects": "uv run merdiformator-defects add --repo r text"}
NONE = {q: "none" for q in QUESTIONS}


def line(**fields: object) -> bytes:
    return json.dumps(fields).encode()


def call(ident: str, command: str, message: str | None = None) -> bytes:
    return line(type="assistant", message={"id": message or f"m-{ident}", "content": [
        {"type": "tool_use", "id": ident, "name": "Bash", "input": {"command": command}}]})


def started(ident: str, command: str) -> bytes:
    """What stands for a call while it runs, until the assistant record comes, seconds later."""
    return line(type="call-started", toolUseId=ident, name="Bash", input={"command": command})


REQUEST = line(type="api-request")  # the session asks for its next message


def result(ident: str, text: str = "ok", background: str | None = None) -> bytes:
    return line(type="user", message={"content": [{"type": "tool_result", "tool_use_id": ident, "content": text}]},
                toolUseResult={"stdout": text} | ({"backgroundTaskId": background} if background else {}))


def notice(task: str) -> str:
    return f"<task-notification>\n<task-id>{task}</task-id>\n<status>completed</status>\n</task-notification>"


def ended(task: str) -> bytes:
    return line(type="queue-operation", operation="enqueue", content=notice(task))


def delivered(task: str, during_turn: bool = True) -> bytes:
    origin = {"kind": "task-notification"}
    if during_turn:
        return line(type="attachment", attachment={"type": "queued_command", "prompt": notice(task), "origin": origin})
    return line(type="user", message={"content": notice(task)}, origin=origin)


def human(text: str = "dawaj", during_turn: bool = False) -> bytes:
    if during_turn:
        return line(type="attachment", attachment={"type": "queued_command", "prompt": text, "origin": {"kind": "human"}})
    return line(type="user", message={"content": text}, origin={"kind": "human"})


def idle(answers: dict[str, str]) -> str:
    return "uv run --project ~/tools merdiformator-idle " + " ".join(f"{q}={a}" for q, a in answers.items())


def errors(records: list[bytes], answers: dict[str, str], tasks: set[str],
           files: dict[str, float] | None = None, tested: bool = True) -> list[Refusal]:
    """The errors found when record number ``i`` came ``i`` seconds after the epoch."""
    timed = [json.dumps({**json.loads(record), "timestamp": datetime.fromtimestamp(i, timezone.utc).isoformat()}).encode()
             for i, record in enumerate(records)]
    seen = look(reversed(timed), answers.values(), files or {})
    assert seen is not None
    return check(answers, frozenset(tasks), seen, files or {}, tested)


def names(refusals: list[Refusal]) -> set[str]:
    return {r.name for r in refusals}


def test_the_declaration_of_d_0102_is_refused() -> None:
    """21:44:42: the tests had ended, unread; one call read them and declared; a Monitor beside it."""
    answers = dict(NONE, commit="shell:90739")
    before = [human(), call("c1", "uv run pytest -q tests/test_review.py"), result("c1", "running in background"),
              call("c2", "sed -i s/x/y/ src/swap.py"), result("c2"), ended("bhojn0beo"),
              call("c3", "cliptool wait", message="m")]
    both = [*before, call("c4", "cat out; " + idle(answers), message="m")]
    assert names(errors(both, answers, {"shell:90739"})) == {"Odczyt i claim naraz", "Nieprzeczytany koniec zadania"}
    assert parse(["Czekam na Wana; testy arkusza backs.png kończą się w tle."]) is None
    # Declared again, the result read, in a call of its own: accepted, with what was left named.
    again = [*both, result("c4"), delivered("bhojn0beo"), call("c5", idle(answers))]
    assert errors(again, answers, {"shell:90739"}) == []
    # And the documentation it had not touched cannot be called done.
    claims = dict(answers, docs="done", tests="done")
    assert [r.todo.split(",")[0] for r in errors([*again[:-1], call("c5", idle(claims))], claims, {"shell:90739"})] == ["docs=done"]


FILES = ("src/a.py", "Proof.lean", "notes.txt", "docs/b.md")
steps = st.lists(st.one_of(
    st.tuples(st.just("work"), st.sampled_from(QUESTIONS)), st.tuples(st.just("other"), st.just("ls")),
    st.tuples(st.just("edit"), st.sampled_from(FILES)),
    st.tuples(st.just("human"), st.booleans()), st.tuples(st.just("end"), st.booleans()),
    st.tuples(st.just("read"), st.booleans())), max_size=14)


@given(steps, st.fixed_dictionaries({q: st.sampled_from(["done", "none", "shell:1", "shell:2"]) for q in QUESTIONS}),
       st.booleans(), st.sampled_from(["assistant", "started", "both"]))
def test_each_error_is_found_exactly_when_it_is_there(drawn: list[tuple[str, object]], answers: dict[str, str],
                                                      tested: bool, own: str) -> None:
    """Over any turn: tests are ``done`` by a receipt alone; another ``done`` needs its work since the user's last message and after the last change
    it is about; ``none`` is false of the session's own changes since then; tests and the commit may
    wait on a task in flight, the rest on nothing; every ended task must have been delivered."""
    records, done, pending = [human(), call("c", "ls"), result("c")], dict[str, int](), list[str]()
    files, mine = dict[str, float](), dict[str, float]()
    for n, (kind, what) in enumerate(drawn):
        if kind in ("work", "other", "edit"):
            command = f"sed -i s/a/b/ {what}" if kind == "edit" else WORK.get(str(what), "ls")
            records += [call(f"c{n}", command), result(f"c{n}")]
            if kind == "work":
                done[str(what)] = len(records) - 1
            elif kind == "edit":
                files[str(what)] = mine[str(what)] = len(records) - 1.5
                if what == "docs/b.md":
                    done["docs"] = len(records) - 1
        elif kind == "human":
            # What was waiting is delivered before the user's message starts or joins a turn.
            records += [*(delivered(t) for t in pending), human(during_turn=bool(what))]
            done, pending, mine = {}, [], {}
        elif kind == "end":
            records.append(ended(f"b{n}"))
            pending.append(f"b{n}")
        elif pending:
            records.append(delivered(pending.pop(0), bool(what)))
    records.append(REQUEST)
    if own != "assistant":
        records.append(started("own", idle(answers)))
    if own != "started":
        records.append(call("own", idle(answers)))
    code = [at for path, at in mine.items() if path in ("src/a.py", "Proof.lean")]
    about = {"docs": code, "tests": code, "diff": list(mine.values()), "commit": list(mine.values()), "defects": []}
    expected = set()
    for q, a in answers.items():
        if a == "none" and about[q]:
            expected.add(("Nieprawda, że nie dotyczy", q))
        elif a == "done" and q == "tests":
            expected |= set() if tested else {("Brak paragonu", q)}
        elif a == "done" and q not in done:
            expected.add(("Brak śladu", q))
        elif a == "done" and any(at > done[q] for at in about[q]):
            expected.add(("Ślad sprzed zmiany", q))
        elif a.startswith("shell") and q in ("docs", "diff", "defects"):
            expected.add(("Na to się nie czeka", q))
        elif a == "shell:2":
            expected.add(("Zadanie nie trwa", q))
    found = errors(records, answers, {"shell:1"}, files, tested)
    assert "Odczyt i claim naraz" not in names(found)
    assert ("Nieprzeczytany koniec zadania" in names(found)) == bool(pending)
    assert {(x.name, x.todo.split("=")[0]) for x in found if x.name != "Nieprzeczytany koniec zadania"} == expected
    # A defect is what the session could know to be false: its own changes, and a task nothing ever
    # showed, unless an end is still unread.
    assert all((x.defect is not None) == (x.name == "Nieprawda, że nie dotyczy" or x.name == "Zadanie nie trwa" and not pending)
               for x in found)


def test_changes_of_others_are_not_held_against_the_session() -> None:
    records = [call("c0", "sed -i s/x/y/ old.py"), result("c0"), human(), call("c", "cat mine.py old.py my-theirs.py"),
               result("c"), call("own", idle(NONE))]
    files = {"old.py": 1.0, "src/theirs.py": 4.0}  # changed before the user's message; never named
    assert errors(records, NONE, {"shell:1"}, files) == []
    refused = errors(records, NONE, {"shell:1"}, {**files, "src/mine.py": 4.0})
    assert len(refused) == 4 and all(r.defect is not None and "src/mine.py" in r.defect and "old.py" not in r.defect for r in refused)


def test_every_change_counts_for_the_diff_and_the_last_one_for_a_trace() -> None:
    edited = [human(), call("c1", "sed -i s/a/b/ notes.txt a.py"), result("c1"), call("c2", "git diff; uv run pytest"), result("c2")]
    nothing = dict(NONE, docs="done")
    records = [*edited, call("c3", "cat README.md"), result("c3")]
    assert [r.todo.split("=")[0] for r in errors([*records, call("own", idle(nothing))], nothing, {"shell:1"}, {"notes.txt": 1.5})] == ["diff", "commit"]
    tested = dict(NONE, tests="done", diff="done")
    again = [*edited, call("c3", "sed -i s/b/c/ a.py"), result("c3"), call("own", idle(tested))]
    stale = [r.todo.split("=")[0] for r in errors(again, tested, {"shell:1"}, {"notes.txt": 1.5, "a.py": 5.5}) if r.name == "Ślad sprzed zmiany"]
    assert stale == ["diff"]


def test_the_trace_that_ended_last_counts_whichever_began_first() -> None:
    answers = dict(NONE, tests="done", docs="done", diff="done", commit="shell:1")
    records = [human(), call("c1", "uv run pytest; git diff; cat README.md"), result("c1", background="b1"),
               call("c2", "uv run mypy; cat a.py"), result("c2"), ended("b1"), delivered("b1"), call("own", idle(answers))]
    assert errors(records, answers, {"shell:1"}, {"a.py": 4.5}) == []  # c2 ended at 4, c1 at 5
    twice = [human(), call("c1", "uv run pytest"), result("c1"), call("c2", "sed -i s/a/b/ a.py"), result("c2"),
             call("c3", "uv run pytest; git diff; cat README.md"), result("c3"), call("own", idle(answers))]
    assert errors(twice, answers, {"shell:1"}, {"a.py": 3.5}) == []  # tested before the change, and after it


@pytest.mark.parametrize("command, opens", [
    ("cat README.md", True), ("sed -n 1,9p docs/a.md | head", True), ("git diff README.md", True), ("git show HEAD:docs/a.md", True),
    ("echo x >> notes.md", True), ("python3 - <<EOF\nopen('README.md').read()\nEOF", True),
    ("timeout 4 ssh host 'cd repo; sed -n 1,9p README.md; ls'", True), ("cat > docs/a.md <<EOF\ntext\nEOF", True),
    ("ls README.md", False), ("git add README.md && git commit -m 'update README.md'", False), ("ls README.md 2>/dev/null", False),
    ("cat > x.txt <<EOF\nsee README.md\nEOF", False), ("ssh host 'ls docs/a.md'", False), ("echo 'see README.md'", False),
    ("cat x.mdx", False)])
def test_documentation_is_opened_not_only_mentioned(command: str, opens: bool) -> None:
    assert opens_docs("Bash", {"command": command}) == opens


def test_file_tools_open_the_file_they_are_given() -> None:
    assert opens_docs("Read", {"file_path": "/r/README.md"}) and opens_docs("Edit", {"file_path": "a.md"})
    assert not opens_docs("Write", {"file_path": "a.py", "content": "cat README.md"})


def test_uncommitted_files_of_a_checkout(tmp_path: Path) -> None:
    assert dirty(tmp_path) == {}  # no checkout
    def git(*arguments: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", *arguments], check=True)
    git("init", "-q")
    (tmp_path / "d").mkdir()
    for name in ("kept", "changed", "gone", "d/staged ą.py"):
        (tmp_path / name).write_text("1")
    (tmp_path / ".gitignore").write_text("ignored\n")
    git("add", "-A")
    git("commit", "-qm", "x")
    assert dirty(tmp_path) == {}
    (tmp_path / "changed").write_text("2")
    (tmp_path / "d/staged ą.py").write_text("2")
    git("add", "d")
    (tmp_path / "gone").unlink()
    (tmp_path / "ignored").write_text("2")
    (tmp_path / "new").mkdir()
    (tmp_path / "new/file").write_text("2")
    for name in ("changed", "d/staged ą.py", "new/file"):
        os.utime(tmp_path / name, (7, 7))
    assert dirty(tmp_path / "d") == {"changed": 7, "d/staged ą.py": 7, "new/file": 7}


@pytest.mark.parametrize("command", ["cat out; {}", "{} | tail -1", "{} && git push", "echo x\n{}"])
def test_anything_else_in_the_command_is_refused(command: str) -> None:
    records = [human(), call("own", command.format(idle(NONE)))]
    assert names(errors(records, NONE, {"shell:1"})) == {"Odczyt i claim naraz"}
    assert errors([human(), call("own", "timeout 30 " + idle(NONE) + " 2>&1")], NONE, {"shell:1"}) == []


@pytest.mark.parametrize("first", [True, False])
def test_a_call_beside_the_declaration_is_refused(first: bool) -> None:
    own, other = call("own", idle(NONE), message="m"), call("c", "cat out", message="m")
    records = [human(), *([other, own] if first else [own, other])]
    assert names(errors(records, NONE, {"shell:1"})) == {"Odczyt i claim naraz"}


@pytest.mark.parametrize("command, logs", [
    ("uv run merdiformator-defects add --repo r x", True),
    ('D="uv run -q merdiformator-defects"\n$D add --repo r x && git push', True),
    ("cd r; D='uv run merdiformator-defects'; git status\n${D} add --repo r x", True),
    ("D=merdiformator-defects\n$D check\ngit add x", False), ('D="merdiformator-defects"\nE=ls\n$E add', False),
    ("uv run merdiformator-defects check\ngit add x", False)])
def test_logging_a_defect_directly_or_through_a_variable(command: str, logs: bool) -> None:
    answers = dict(NONE, defects="done")
    found = errors([human(), call("c", command), result("c"), call("own", idle(answers))], answers, {"shell:1"})
    assert (found == []) == logs


def test_work_still_running_in_the_background_is_not_done() -> None:
    answers = dict(NONE, commit="done")
    edited = {"a.py": 1.0}
    started = [human(), call("c", "git commit -qm x && git push"), result("c", background="b1")]
    assert names(errors([*started, call("own", idle(answers))], answers, {"shell:1"})) == {"Brak śladu"}
    finished = [*started, ended("b1"), delivered("b1"), call("own", idle(answers))]
    assert errors(finished, answers, {"shell:1"}) == []
    # What it did counts from its end (second 3), not from its start (second 2).
    renamed = [*started, ended("b1"), delivered("b1"), call("c2", "cat a.py"), result("c2"), call("own", idle(answers))]
    for at, name in ((2.5, set[str]()), (3.5, {"Ślad sprzed zmiany"})):
        found = errors(renamed, dict(answers, docs="none"), {"shell:1"}, {k: at for k in edited})
        assert names(found) - {"Nieprawda, że nie dotyczy"} == name


def test_only_what_the_session_could_know_to_be_false_is_a_defect() -> None:
    def defect(*records: bytes) -> bool:
        answers = dict(NONE, commit="agent:a1")
        [refusal] = errors([human(), *records, call("own", idle(answers))], answers, {"shell:1"})
        assert refusal.name == "Zadanie nie trwa"
        return refusal.defect is not None
    shown = [call("c", "ls"), result("c", "Zadania w locie:\n  agent:a1")]
    assert defect()  # nothing showed it
    assert defect(*shown, ended("a1"), delivered("a1"))  # its end was read
    assert not defect(*shown)  # it was shown running, and no end has come


good = st.fixed_dictionaries({q: st.sampled_from(["done", "none", "shell:12", "agent:a1-b", "daemon:3", "mcp:k7"]) for q in QUESTIONS})


@given(good)
def test_a_certificate_answers_each_question_once(answers: dict[str, str]) -> None:
    arguments = [f"{q}={a}" for q, a in answers.items()]
    assert parse(arguments) == parse(arguments[::-1]) == answers
    for i in range(len(arguments)):
        assert parse(arguments[:i] + arguments[i + 1:]) is None  # one missing
        assert parse([*arguments, arguments[i]]) is None  # one twice
        question = QUESTIONS[i]
        for wrong in ("", "yes", "frames", "b90739"):
            assert parse([f"{q}={wrong if q == question else a}" for q, a in answers.items()]) is None


def up_to(records: list[bytes], first: int) -> Iterator[bytes]:
    """The records from the last back to number ``first``; reading further fails the test."""
    for i in range(len(records) - 1, -1, -1):
        assert i >= first, f"read record {i}"
        yield records[i]


def test_reads_no_further_back_than_it_needs() -> None:
    old = [human("stare"), call("o1", "git diff"), result("o1"), call("o2", "ls"), result("o2")]
    turn = [human("nowe"), call("n1", "git diff"), result("n1"), call("own", idle(NONE)), result("own")]
    seen = look(up_to([*old, *turn[:-1]], first=3), [])  # the last step before the user's message
    assert seen is not None and set(seen.traces) == {"diff"}
    assert not overtaken(up_to([*old, *turn], first=len(old) + 1), "own")  # as far as the call before it
    assert overtaken(up_to([*old, *turn, call("n2", "ls"), result("n2")], first=len(old) + 5), "own")
    assert overtaken(up_to([*old, *turn, ended("b1")], first=len(old) + 5), "own")


def test_a_call_beside_the_declaration_is_refused_before_the_message_is_written() -> None:
    own = started("own", idle(NONE))
    before = [human(), REQUEST, call("c0", "ls"), result("c0"), REQUEST]
    assert errors([*before, own], NONE, {"shell:1"}) == []
    for beside in ([started("c", "cat out")], [started("c", "cat out"), result("c")], [call("c", "cat out")]):
        assert names(errors([*before, *beside, own], NONE, {"shell:1"})) == {"Odczyt i claim naraz"}
    assert names(errors([*before, own, started("c", "cat out")], NONE, {"shell:1"})) == {"Odczyt i claim naraz"}


def test_a_call_beside_it_found_only_at_the_stop_voids_it() -> None:
    beside = [human(), call("c", "cat out", message="m"), result("c"), REQUEST, call("own", idle(NONE), message="m"), result("own")]
    assert overtaken(reversed(beside), "own")
    alone = [human(), call("c", "cat out"), result("c"), REQUEST, started("own", idle(NONE)), call("own", idle(NONE)), result("own")]
    assert not overtaken(reversed(alone), "own")
    assert overtaken(reversed([*alone, started("c2", "ls")]), "own")
    assert not overtaken(reversed([human(), call("own", idle(NONE)), result("own")]), "own")  # the first call of all


def test_which_earlier_calls_stand_beside_it() -> None:
    own = [started("own", idle(NONE)), call("own", idle(NONE), message="m")]
    earlier = [human(), started("c", "ls"), result("c"), REQUEST]  # its assistant record has not come
    assert errors([*earlier, own[0]], NONE, {"shell:1"}) == []
    same = [human(), call("c", "cat out", message="m"), result("c"), REQUEST]  # a request in between, as happens
    for order in (own, own[::-1]):
        assert names(errors([*same, *order], NONE, {"shell:1"})) == {"Odczyt i claim naraz"}
        assert not overtaken(reversed([*earlier, *order]), "own")
        assert overtaken(reversed([*same, started("c", "cat out"), *order]), "own")


def test_an_end_read_before_the_declaration_does_not_void_it() -> None:
    records = [human(), call("c", "ls"), result("c"), ended("b1"), delivered("b1"), REQUEST, call("own", idle(NONE)), result("own")]
    assert not overtaken(reversed(records), "own")
    assert overtaken(reversed(records), "another") and overtaken([], "own")  # a declaration that is not there


def test_the_declaring_call_must_be_there() -> None:
    assert look(reversed([human(), call("c", "ls"), result("c")]), []) is None
    earlier = [human(), call("c", idle(NONE)), result("c")]  # an earlier declaration is not this one
    assert look(reversed(earlier), []) is None


def test_declared_through_the_program_and_let_through_by_the_hook(tmp_path: Path) -> None:
    session = "7e570000-cert-4000-8000-session00005"
    tools = Paths(tmp_path / "tools")
    (tools.root / "docs").mkdir(parents=True)
    (tools.root / "data").mkdir()
    tools.log.write_text("# Log\n")
    subprocess.run(["git", "init", "-q", str(tools.root)], check=True)
    init(tools, 0, 0, "test")
    job = tmp_path / ".claude" / "jobs" / session[:8]
    job.mkdir(parents=True)
    (job / "state.json").write_text(json.dumps({"sessionId": session, "inFlight": {"tasks": 1},
                                                "fan": [{"id": "b1", "kind": "monitor"}]}))
    transcript = tmp_path / ".claude" / "projects" / "p" / f"{session}.jsonl"
    transcript.parent.mkdir(parents=True)
    env = dict(os.environ, HOME=str(tmp_path), CLAUDE_CODE_SESSION_ID=session, MERDIFORMATOR_STATE=str(tmp_path / "state"),
               MERDIFORMATOR_TOOLS_ROOT=str(tools.root))
    records = [human(), REQUEST]
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", "-q", str(checkout)], check=True)

    def run(ident: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        records.append(call(ident, "merdiformator-idle " + " ".join(arguments)))
        transcript.write_bytes(b"\n".join(records) + b"\n")
        done = subprocess.run([str(ROOT / ".venv" / "bin" / "merdiformator-idle"), *arguments],
                              capture_output=True, text=True, env=env, cwd=checkout)
        records.append(result(ident, done.stdout + done.stderr))
        return done

    def stop() -> str:
        transcript.write_bytes(b"\n".join(records) + b"\n")
        return subprocess.run(["python3", "-I", str(ROOT / "hooks" / "background_work.py")], text=True, env=env, check=True,
                              input=json.dumps({"session_id": session, "transcript_path": str(transcript)}),
                              capture_output=True).stdout

    certificate = [f"{q}=none" for q in QUESTIONS if q != "commit"]
    assert "block" in stop()
    prose = run("c1", "czekam na build")
    assert prose.returncode == 1 and "SPIERDALAJ. To nie jest certyfikat" in prose.stderr
    untrue = run("c2", *certificate, "commit=daemon:b0")
    assert "SPIERDALAJ. Zadanie nie trwa" in untrue.stderr and "Zapisane jako" in untrue.stderr
    assert "commit waits on daemon:b0" in tools.log.read_text()
    log = tools.log.read_text()
    assert "SPIERDALAJ. Brak śladu" in run("c3", *certificate, "commit=done").stderr
    assert tools.log.read_text() == log  # no trace is no proof of a falsehood
    assert "block" in stop()
    good = run("c4", *certificate, "commit=daemon:b1")
    assert good.returncode == 0 and "declared for" in good.stdout, good.stderr
    assert stop() == ""
    assert "block" in stop()  # spent
    # Its call reaches the transcript late, as it does: the program waits for it.
    waiting = subprocess.Popen([str(ROOT / ".venv" / "bin" / "merdiformator-idle"), *certificate, "commit=daemon:b1"],
                               stdout=subprocess.PIPE, text=True, env=env, cwd=checkout)
    with pytest.raises(subprocess.TimeoutExpired):
        waiting.wait(1.5)
    records += [REQUEST, started("c5", "merdiformator-idle " + " ".join(certificate) + " commit=daemon:b1")]
    transcript.write_bytes(b"\n".join(records) + b"\n")
    assert "declared for" in waiting.communicate(timeout=20)[0]
    records.append(result("c5"))
    records += [call("c6", "ls"), result("c6")]
    assert "nieważna" in stop()
    (checkout / "work.py").write_text("x = 1")
    records += [call("c7", "sed -i s/1/2/ work.py"), result("c7")]
    hidden = run("c8", *certificate, "commit=none").stderr
    assert hidden.count("SPIERDALAJ. Nieprawda, że nie dotyczy") == 4 and "work.py" in tools.log.read_text()
    untested = [f"{q}={'done' if q == 'tests' else 'none'}" for q in QUESTIONS]
    assert "SPIERDALAJ. Brak paragonu" in run("c9", *untested).stderr
    subprocess.run([str(ROOT / ".venv" / "bin" / "merdiformator-tests"), "true", "pytest"], env=env, cwd=checkout, check=True)
    assert "Brak paragonu" not in run("c10", *untested).stderr

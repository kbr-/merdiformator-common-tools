"""The certificate of a declaration of nothing to do.

The transcripts are built from steps whose meaning is known as they are drawn, so what the checker
must find is read off the steps, not off its code.
"""

from collections.abc import Iterator
import json
import os
from pathlib import Path
import subprocess

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.certificate import TRACES, Refusal, check, look, overtaken, parse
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


def errors(records: list[bytes], answers: dict[str, str], tasks: set[str]) -> list[Refusal]:
    seen = look(reversed(records), answers.values())
    assert seen is not None
    return check(answers, frozenset(tasks), seen)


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


steps = st.lists(st.one_of(
    st.tuples(st.just("work"), st.sampled_from(QUESTIONS)), st.tuples(st.just("other"), st.just("ls")),
    st.tuples(st.just("human"), st.booleans()), st.tuples(st.just("end"), st.booleans()),
    st.tuples(st.just("read"), st.booleans())), max_size=14)


@given(steps, st.fixed_dictionaries({q: st.sampled_from(["done", "none", "shell:1", "shell:2"]) for q in QUESTIONS}))
def test_each_error_is_found_exactly_when_it_is_there(drawn: list[tuple[str, object]], answers: dict[str, str]) -> None:
    """Over any turn: ``done`` needs its work since the user's last message, an id a task in flight,
    and every ended task must have been delivered."""
    records, since, pending = [human(), call("c", "ls"), result("c")], set[str](), list[str]()
    for n, (kind, what) in enumerate(drawn):
        if kind in ("work", "other"):
            records += [call(f"c{n}", WORK.get(str(what), "ls")), result(f"c{n}")]
            since |= {str(what)} & set(QUESTIONS)
        elif kind == "human":
            # What was waiting is delivered before the user's message starts or joins a turn.
            records += [*(delivered(t) for t in pending), human(during_turn=bool(what))]
            since, pending = set(), []
        elif kind == "end":
            records.append(ended(f"b{n}"))
            pending.append(f"b{n}")
        elif pending:
            records.append(delivered(pending.pop(0), bool(what)))
    records.append(call("own", idle(answers)))
    found = errors(records, answers, {"shell:1"})
    expected = [("Brak śladu", q) for q, a in answers.items() if a == "done" and q not in since]
    expected += [("Zadanie nie trwa", q) for q, a in answers.items() if a == "shell:2"]
    assert sorted((r.name, r.todo.split("=")[0]) for r in found if r.name in ("Brak śladu", "Zadanie nie trwa")) == sorted(expected)
    assert ("Nieprzeczytany koniec zadania" in names(found)) == bool(pending)
    assert "Odczyt i claim naraz" not in names(found)
    # Nothing ever showed shell:2, so naming it is false and recorded, unless an end is still unread.
    assert all((r.defect is not None) == (r.name == "Zadanie nie trwa" and not pending) for r in found)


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


def test_work_still_running_in_the_background_is_not_done() -> None:
    answers = dict(NONE, commit="done")
    started = [human(), call("c", "git commit -qm x && git push"), result("c", background="b1")]
    assert names(errors([*started, call("own", idle(answers))], answers, {"shell:1"})) == {"Brak śladu"}
    finished = [*started, ended("b1"), delivered("b1"), call("own", idle(answers))]
    assert errors(finished, answers, {"shell:1"}) == []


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


good = st.fixed_dictionaries({q: st.sampled_from(["done", "none", "shell:12", "agent:a1-b", "daemon:3"]) for q in QUESTIONS})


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
    assert set(TRACES) == set(QUESTIONS)


def up_to(records: list[bytes], first: int) -> Iterator[bytes]:
    """The records from the last back to number ``first``; reading further fails the test."""
    for i in range(len(records) - 1, -1, -1):
        assert i >= first, f"read record {i}"
        yield records[i]


def test_reads_no_further_back_than_it_needs() -> None:
    old = [human("stare"), call("o1", "git diff"), result("o1"), call("o2", "ls"), result("o2")]
    turn = [human("nowe"), call("n1", "uv run pytest"), result("n1"), call("own", idle(NONE)), result("own")]
    seen = look(up_to([*old, *turn[:-1]], first=3), [])  # the last step before the user's message
    assert seen is not None and seen.traces == {"tests"}
    assert not overtaken(up_to([*old, *turn], first=len(old) + 3), "own")
    assert overtaken(up_to([*old, *turn, call("n2", "ls"), result("n2")], first=len(old) + 5), "own")
    assert overtaken(up_to([*old, *turn, ended("b1")], first=len(old) + 5), "own")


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
    records = [human()]

    def run(ident: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        records.append(call(ident, "merdiformator-idle " + " ".join(arguments)))
        transcript.write_bytes(b"\n".join(records) + b"\n")
        done = subprocess.run([str(ROOT / ".venv" / "bin" / "merdiformator-idle"), *arguments],
                              capture_output=True, text=True, env=env)
        records.append(result(ident, done.stdout + done.stderr))
        return done

    def stop() -> str:
        transcript.write_bytes(b"\n".join(records) + b"\n")
        return subprocess.run(["python3", "-I", str(ROOT / "hooks" / "background_work.py")], text=True, env=env, check=True,
                              input=json.dumps({"session_id": session, "transcript_path": str(transcript)}),
                              capture_output=True).stdout

    certificate = [f"{q}=none" for q in QUESTIONS[:-1]]
    assert "block" in stop()
    prose = run("c1", "czekam na build")
    assert prose.returncode == 1 and "SPIERDALAJ. To nie jest certyfikat" in prose.stderr
    untrue = run("c2", *certificate, "defects=daemon:b0")
    assert "SPIERDALAJ. Zadanie nie trwa" in untrue.stderr and "Zapisane jako" in untrue.stderr
    assert "defects waits on daemon:b0" in tools.log.read_text()
    log = tools.log.read_text()
    assert "SPIERDALAJ. Brak śladu" in run("c3", *certificate, "defects=done").stderr
    assert tools.log.read_text() == log  # no trace is no proof of a falsehood
    assert "block" in stop()
    good = run("c4", *certificate, "defects=daemon:b1")
    assert good.returncode == 0 and "declared for" in good.stdout, good.stderr
    assert stop() == ""
    assert "block" in stop()  # spent
    run("c5", *certificate, "defects=daemon:b1")
    records += [call("c6", "ls"), result("c6")]
    assert "nieważna" in stop()

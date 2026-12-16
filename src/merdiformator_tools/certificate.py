"""The certificate of a declaration of nothing to do: one answer to each of five questions, and the
check that looks for the errors of ``docs/claims.md`` in it.

An answer is ``done``, ``none`` (does not apply) or the id of a task in flight that the work waits
on; documentation, the reading of the diff and the logging of defects wait on nothing. The session gives only these; what can
be read off is read off: the tasks and the uncommitted files (``dirty``) from the machine, what the
session has seen from its transcript (``look``), and whether tests passed on the code as it is now
from their receipts (``merdiformator_tools.receipts``). Whether work really has to wait is not judged.

An uncommitted file counts as the session's change when it changed after the user's last message and
a call of the session since then names it: others may work in the same checkout.

The transcript is read from its end, a record at a time, and no further back than needed: ``look``
stops at the session's last step before the user's last message, ``overtaken`` at the call before
the declaration. A call stands there as a ``call-started`` record from its start, and as part of an
``assistant`` record, with the id of its message, seconds later, or the other way round; either will do.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess

from merdiformator_tools.shell import INTERPRETER, pieces

PROGRAM = "merdiformator-idle"
# What a call must hold to be a trace of the work, for each question, once it has ended.
QUESTIONS = ("docs", "tests", "diff", "commit", "defects")
TRACES = {  # for docs see ``opens_docs``, for tests ``TESTS``
    "diff": re.compile(r"\bgit\b.*\bdiff\b"),
    "commit": re.compile(r"\bgit\b.*\bcommit\b"),
    # Called by its name, or through a variable that holds it: D="... merdiformator-defects", $D add.
    "defects": re.compile(r"\bmerdiformator-defects\b.*\badd\b|"
                          r"\b(\w+)=[\"']?[^\"'\n]*\bmerdiformator-defects\b[\s\S]*\$\{?\1\}? add\b"),
}
TESTS = re.compile(r"\b(pytest|mypy|lake\s+build)\b")  # what a command with a receipt must hold
RECEIPTS = "uv run --project ~/dev/merdiformator-common-tools merdiformator-tests"
DOC = re.compile(r"\S*\.md\b\S*")
FILE_TOOLS = {"Read", "Edit", "MultiEdit", "Write"}
# Programs that read or change the files they are given.
OPENERS = {"cat", "head", "tail", "less", "grep", "egrep", "rg", "awk", "sed", "diff", "show", "cp", "mv", "tee", "patch"}
CODE = (".py", ".lean")
WAITS = ("tests", "commit")  # what may wait on a task
TASK = re.compile(r"(shell|agent|daemon|mcp):\S+")
END = re.compile(r"<task-id>([^<]+)</task-id>.*?<status>", re.S)


@dataclass(frozen=True)
class Refusal:
    """One error: its name, what to do, and, when the claim is false and the session could know it,
    the defect to record."""
    name: str
    todo: str
    defect: str | None = None


@dataclass
class Seen:
    """What the transcript shows of the session since the user's last message."""
    call: str  # the id of the declaring call, and its command
    command: str
    beside: bool = False  # other calls in the same message
    unread: set[str] = field(default_factory=set)  # tasks whose end has come but was not delivered
    read: set[str] = field(default_factory=set)  # tasks whose end was delivered
    traces: dict[str, float] = field(default_factory=dict)  # when the last trace of each question ended
    touched: set[str] = field(default_factory=set)  # uncommitted files that its calls name
    since: float = 0.0  # when the user's last message came
    shown: set[str] = field(default_factory=set)  # ids of ``named`` in what came to the session


def parse(arguments: Iterable[str]) -> dict[str, str] | None:
    """The answers of ``question=answer`` arguments; None unless each question has exactly one."""
    pairs = [a.partition("=") for a in arguments]
    answers = {question: answer for question, _, answer in pairs}
    if len(pairs) != len(QUESTIONS) or answers.keys() != set(QUESTIONS):
        return None
    return answers if all(a in ("done", "none") or TASK.fullmatch(a) for a in answers.values()) else None


def check(answers: dict[str, str], tasks: frozenset[str], seen: Seen, dirty: dict[str, float],
          tested: bool) -> list[Refusal]:
    """The errors of a certificate, given the tasks in flight, what the session has seen, the
    uncommitted files with the times they changed, and whether a test run passed on this code."""
    found = []
    changed = {path: at for path, at in dirty.items() if path in seen.touched and at > seen.since}
    code = {path: at for path, at in changed.items() if path.endswith(CODE)}
    about = {"docs": code, "tests": code, "diff": changed, "commit": changed}  # what each question is about
    alone = pieces(seen.command)
    if seen.beside or alone is None or len(alone) != 1:
        found.append(Refusal("Odczyt i claim naraz", f"puść samo `{PROGRAM}`, osobnym wywołaniem, "
                             "po przeczytaniu wyników poprzednich"))
    if seen.unread:
        found.append(Refusal("Nieprzeczytany koniec zadania", f"skończyło się: {', '.join(sorted(seen.unread))}; "
                             "przeczytaj wynik i zadeklaruj jeszcze raz"))
    for question, answer in answers.items():
        files = about.get(question, {})
        if answer == "none":
            if files:
                names = ", ".join(sorted(files))
                found.append(Refusal("Nieprawda, że nie dotyczy", f"{question}=none, a zmienione i niezacommitowane: {names}",
                                     f"Declared {question}=none through {PROGRAM} with its own uncommitted changes in {names}."))
        elif answer == "done" and question == "tests":
            if not tested:
                found.append(Refusal("Brak paragonu", "tests=done, a na tym kodzie nie ma zielonego przebiegu; puść testy, "
                                     f"których wynik mógł się zmienić, przez `{RECEIPTS} KOMENDA`"))
        elif answer == "done":
            if question not in seen.traces:
                found.append(Refusal("Brak śladu", f"{question}=done, a od ostatniej wiadomości użytkownika nic takiego "
                                     "nie poszło; zrób to"))
            elif files and seen.traces[question] < max(files.values()):
                found.append(Refusal("Ślad sprzed zmiany", f"{question}=done, ale potem zmieniło się "
                                     f"{max(files, key=lambda path: files[path])}; zrób to jeszcze raz"))
        elif question not in WAITS:
            found.append(Refusal("Na to się nie czeka", f"{question}={answer}; zrób to teraz"))
        elif answer not in tasks:
            # False only if the session could know: its end was delivered, or nothing showed it running.
            why = ("its end had been delivered to the session" if answer.partition(":")[2] in seen.read
                   else None if answer in seen.shown else "nothing since the user's last message had shown it")
            defect = (f"Declared through {PROGRAM} that {question} waits on {answer}, which was not in flight; {why}."
                      if why and not seen.unread else None)
            found.append(Refusal("Zadanie nie trwa", f"{question}={answer}; weź id z listy albo zrób to", defect))
    return found


def opens_docs(tool: object, fields: dict[str, object]) -> bool:
    """Whether a call reads or changes a ``.md`` file, not only mentions one: a file tool on it, a
    program of ``OPENERS`` or a redirection given it, code for an interpreter that names it."""
    if tool in FILE_TOOLS:
        return str(fields.get("file_path", "")).endswith(".md")
    return command_opens_docs(str(fields.get("command", "")))


def command_opens_docs(command: str) -> bool:
    for words, fed in pieces(command) or []:
        programs = {os.path.basename(w) for w in words}
        if any(INTERPRETER.match(p) for p in programs) and DOC.search(" ".join([*words, fed])):
            return True
        for before, word in zip(["", *words], words):
            if DOC.fullmatch(word) and (programs & OPENERS or before in (">", ">>")):
                return True
            if " " in word and DOC.search(word) and word != command and command_opens_docs(word):
                return True  # a command given to another, as to ssh
    return False


def dirty(directory: Path) -> dict[str, float]:
    """The files of the git checkout around ``directory`` that are changed or new and not committed,
    with the times they changed; none outside a checkout."""
    def git(*arguments: str) -> str:
        # Without optional locks, so as not to stand in the way of a commit under way.
        return subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, text=True, check=True,
                              env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout
    try:
        root = Path(git("rev-parse", "--show-toplevel").rstrip("\n"))
        entries = git("status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").split("\0")
    except (subprocess.CalledProcessError, OSError):
        return {}
    found = {}
    for path in (entry[3:] for entry in entries if entry):
        try:
            found[path] = (root / path).stat().st_mtime
        except OSError:  # deleted
            continue
    return found


def ends(text: object) -> set[str]:
    return set(END.findall(text)) if isinstance(text, str) else set()


def origin(holder: dict[str, object]) -> object:
    found = holder.get("origin")
    return found.get("kind") if isinstance(found, dict) else None


def blocks(record: dict[str, object], kind: str) -> list[dict[str, object]]:
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind] if isinstance(content, list) else []


def parsed(lines: Iterable[bytes]) -> Iterable[tuple[dict[str, object], bytes]]:
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            yield record, line


def when(record: dict[str, object], key: str = "timestamp") -> float:
    """The time a record gives, in seconds since the epoch; 0 when it gives none."""
    try:
        return datetime.fromisoformat(str(record.get(key))).timestamp()
    except ValueError:
        return 0.0


def calls(record: dict[str, object]) -> list[tuple[str, object, object, object]]:
    """The calls a record holds, the last first: the id of each, the id of its message (None in a
    record that does not give it), the tool and its input."""
    if record.get("type") == "call-started":
        return [(str(record.get("toolUseId")), None, record.get("name"), record.get("input"))]
    if record.get("type") != "assistant":
        return []
    holder = record.get("message")
    message = holder.get("id") if isinstance(holder, dict) else None
    return [(str(b.get("id")), message, b.get("name"), b.get("input")) for b in reversed(blocks(record, "tool_use"))]


def look(backwards: Iterable[bytes], named: Iterable[str], files: Iterable[str] = ()) -> Seen | None:
    """What the session has seen, from its transcript's records, the last first: of the tasks
    ``named`` and the uncommitted ``files``, which came up; None when the
    declaring call, the one still without a result, is not there (yet)."""
    seen: Seen | None = None
    message: object = None  # the message of the declaring call, once a record gives it
    same_step = True  # no request for a message yet, going back from the declaring call
    in_step = False  # another call in that step
    finished: dict[object, float] = {}  # when each call ended: not those at work in the background
    answered: set[object] = set()
    came: dict[str, float] = {}  # when the end of each task came
    names = {path: re.compile(rf"(?<![\w.-]){re.escape(os.path.basename(path))}(?![\w-])") for path in files}
    after = False  # a call was made after the declaring one
    unread: set[str] = set()
    read: set[str] = set()
    ids = set(named)
    shown: set[str] = set()
    this_turn = True
    for record, line in parsed(backwards):
        kind = record.get("type")
        if kind == "queue-operation" and record.get("operation") == "enqueue":
            unread |= ends(record.get("content")) - read
            came |= dict.fromkeys(ends(record.get("content")), when(record))
        elif kind == "api-request":
            same_step = same_step and seen is None
        elif kind in ("assistant", "call-started"):
            if not this_turn:
                break
            for ident, of, tool, given in calls(record):
                fields = given if isinstance(given, dict) else {}
                text = "\n".join(str(v) for v in fields.values())
                if seen is not None and ident == seen.call:
                    message = message or of
                elif seen is not None:
                    seen.beside = seen.beside or (of is not None and of == message)
                    in_step = in_step or same_step
                    seen.touched |= {path for path, name in names.items() if name.search(text)}
                    if ident in finished:
                        left = {question for question, trace in TRACES.items() if trace.search(text)}
                        left |= {"docs"} if opens_docs(tool, fields) else set()
                        for question in left:
                            seen.traces[question] = max(finished[ident], seen.traces.get(question, 0.0))
                elif PROGRAM in text and ident not in answered:
                    seen = Seen(ident, str(fields.get("command", "")), beside=after)
                    message = of
                else:
                    after = True
        elif kind in ("user", "attachment"):
            attachment = record.get("attachment")
            holder = attachment if isinstance(attachment, dict) else record
            results = {b.get("tool_use_id") for b in blocks(record, "tool_result")}
            answered |= results
            outcome = record.get("toolUseResult")
            task = outcome.get("backgroundTaskId") if isinstance(outcome, dict) else None
            if task is None or task in read:
                finished |= dict.fromkeys(results, when(record) if task is None else came.get(str(task), when(record)))
            if origin(holder) == "task-notification":
                body = record.get("message")
                read |= ends(holder.get("prompt")) | (ends(body.get("content")) if isinstance(body, dict) else set())
            if this_turn:
                shown |= {i for i in ids if re.search(re.escape(i.encode()) + rb"(?!\w)", line)}
            if origin(holder) == "human":
                if this_turn and seen is not None:
                    seen.since = when(record)
                this_turn = False
    if seen is not None:
        seen.unread, seen.read, seen.shown = unread, read, shown
        seen.beside = seen.beside or (message is None and in_step)
    return seen


def overtaken(backwards: Iterable[bytes], call: str) -> bool:
    """Whether, after the declaring ``call``, another call was made or a task ended, or another call
    stands before it in the same message."""
    found = False
    message: object = None
    for record, _ in parsed(backwards):
        if record.get("type") == "queue-operation" and record.get("operation") == "enqueue":
            if not found and ends(record.get("content")):
                return True
        for ident, of, _, _ in calls(record):
            if ident == call:
                found, message = True, message or of
            elif not found:
                return True
            elif of is not None:
                return of == message
    return not found

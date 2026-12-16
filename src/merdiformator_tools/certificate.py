"""The certificate of a declaration of nothing to do: one answer to each of five questions, and the
check that looks for the errors of ``docs/claims.md`` in it.

An answer is ``done``, ``none`` (does not apply) or the id of a task in flight that the work waits
on. The session gives only these; what can be read off is read off: the tasks by the caller, what
the session has seen from its transcript (``look``). Whether work really has to wait is not judged.

The transcript is read from its end, a record at a time, and no further back than needed: ``look``
stops at the session's last step before the user's last message, ``overtaken`` at the declaration.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
import json
import re

from merdiformator_tools.guard import pieces

PROGRAM = "merdiformator-idle"
# What a call must hold to be a trace of the work, for each question, once it has ended.
TRACES = {
    "docs": re.compile(r"\.md\b"),
    "tests": re.compile(r"\b(pytest|mypy)\b"),
    "diff": re.compile(r"\bgit\b.*\bdiff\b"),
    "commit": re.compile(r"\bgit\b.*\bcommit\b"),
    "defects": re.compile(r"\bmerdiformator-defects\b.*\badd\b"),
}
TASK = re.compile(r"(shell|agent|daemon):\S+")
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
    traces: set[str] = field(default_factory=set)  # questions with a trace
    shown: set[str] = field(default_factory=set)  # ids of ``named`` in what came to the session


def parse(arguments: Iterable[str]) -> dict[str, str] | None:
    """The answers of ``question=answer`` arguments; None unless each question has exactly one."""
    pairs = [a.partition("=") for a in arguments]
    answers = {question: answer for question, _, answer in pairs}
    if len(pairs) != len(TRACES) or answers.keys() != TRACES.keys():
        return None
    return answers if all(a in ("done", "none") or TASK.fullmatch(a) for a in answers.values()) else None


def check(answers: dict[str, str], tasks: frozenset[str], seen: Seen) -> list[Refusal]:
    """The errors of a certificate, given the tasks in flight and what the session has seen."""
    found = []
    alone = pieces(seen.command)
    if seen.beside or alone is None or len(alone) != 1:
        found.append(Refusal("Odczyt i claim naraz", f"puść samo `{PROGRAM}`, osobnym wywołaniem, "
                             "po przeczytaniu wyników poprzednich"))
    if seen.unread:
        found.append(Refusal("Nieprzeczytany koniec zadania", f"skończyło się: {', '.join(sorted(seen.unread))}; "
                             "przeczytaj wynik i zadeklaruj jeszcze raz"))
    for question, answer in answers.items():
        if answer == "done" and question not in seen.traces:
            found.append(Refusal("Brak śladu", f"{question}=done, a od ostatniej wiadomości użytkownika nic takiego "
                                 "nie poszło; zrób to"))
        elif answer not in ("done", "none") and answer not in tasks:
            # False only if the session could know: its end was delivered, or nothing showed it running.
            why = ("its end had been delivered to the session" if answer.partition(":")[2] in seen.read
                   else None if answer in seen.shown else "nothing since the user's last message had shown it")
            defect = (f"Declared through {PROGRAM} that {question} waits on {answer}, which was not in flight; {why}."
                      if why and not seen.unread else None)
            found.append(Refusal("Zadanie nie trwa", f"{question}={answer}; weź id z listy albo zrób to", defect))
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


def look(backwards: Iterable[bytes], named: Iterable[str]) -> Seen | None:
    """What the session has seen, from its transcript's records, the last first; None when the
    declaring call, the one still without a result, is not there (yet)."""
    seen: Seen | None = None
    message: object = None
    answered: set[object] = set()
    running: set[object] = set()  # calls at work in the background, their end not delivered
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
        elif kind == "assistant":
            if not this_turn:
                break
            holder = record.get("message")
            of = holder.get("id") if isinstance(holder, dict) else None
            for call in reversed(blocks(record, "tool_use")):
                given = call.get("input")
                fields = given if isinstance(given, dict) else {}
                text = "\n".join(str(v) for v in fields.values())
                if seen is not None:
                    seen.beside = seen.beside or of == message
                    if call.get("id") not in running:
                        seen.traces |= {question for question, trace in TRACES.items() if trace.search(text)}
                elif PROGRAM in text and call.get("id") not in answered:
                    seen = Seen(str(call.get("id")), str(fields.get("command", "")), beside=after)
                    message = of
                else:
                    after = True
        elif kind in ("user", "attachment"):
            attachment = record.get("attachment")
            holder = attachment if isinstance(attachment, dict) else record
            results = {b.get("tool_use_id") for b in blocks(record, "tool_result")}
            answered |= results
            outcome = record.get("toolUseResult")
            if isinstance(outcome, dict) and outcome.get("backgroundTaskId") not in {None, *read}:
                running |= results
            if origin(holder) == "task-notification":
                body = record.get("message")
                read |= ends(holder.get("prompt")) | (ends(body.get("content")) if isinstance(body, dict) else set())
            if this_turn:
                shown |= {i for i in ids if re.search(re.escape(i.encode()) + rb"(?!\w)", line)}
            if origin(holder) == "human":
                this_turn = False
    if seen is not None:
        seen.unread, seen.read, seen.shown = unread, read, shown
    return seen


def overtaken(backwards: Iterable[bytes], call: str) -> bool:
    """Whether, after the declaring ``call``, another call was made or a task ended."""
    for record, _ in parsed(backwards):
        if record.get("type") == "queue-operation" and record.get("operation") == "enqueue":
            if ends(record.get("content")):
                return True
        elif record.get("type") == "assistant":
            for used in reversed(blocks(record, "tool_use")):
                return used.get("id") != call
    return True

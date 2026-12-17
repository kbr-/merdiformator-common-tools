"""The question "Jesteś upośledzony?" reaching the agent, and the instruction that answers it.

Whether the author of a text asks it: ``docs/question.md``, read by ``question.Reader`` with the index
``merdiformator-setup`` makes. Without the index only the sentence as our hooks write it is seen.

An instruction made here carries ``MARK``: text with the mark is an answer already, never a question.
"""

from functools import cache
import os
from pathlib import Path

from merdiformator_tools import defect_posterior
from merdiformator_tools.defects import Counters, answer_line
from merdiformator_tools.dictionary import load, stripped
from merdiformator_tools.question import Reader, sent_by_a_hook

MARK = "[impairment-answer]"
DATA = Path(os.environ.get("MERDIFORMATOR_DATA") or Path.home() / ".local" / "share" / "merdiformator")
INDEX = DATA / "polimorf.index"


def natural(text: str) -> list[str]:
    """The words of ``text``, lower case, their letters without marks."""
    return "".join(c if c.isalpha() else " " for c in stripped(text)).split()


@cache
def reader(index: Path = INDEX) -> Reader | None:
    try:
        return Reader(load(index))
    except (OSError, ValueError, KeyError):
        return None


def asks(text: str, by_a_hook: bool = False) -> bool:
    """Whether ``text`` asks "Jesteś upośledzony?" and is not an answer. Our hooks make no typing
    errors: their text asks it letter by letter or not at all."""
    if MARK in text:
        return False
    found = None if by_a_hook else reader()
    return sent_by_a_hook(text) if found is None else found.asks(text)


def answered(text: str) -> bool:
    """Whether ``text`` says the answer: "... pewności, że jestem upośledzony"."""
    return "pewnosci ze jestem uposledzony" in " ".join(natural(text))


def instruction(counters: Counters) -> str:
    """What the agent is told when the question comes: the model's figure and the sentence to answer with."""
    return (f"{MARK} Padło pytanie, czy jesteś upośledzony. Model z merdiformator-common-tools "
            f"(merdiformator-defects stats: {counters.deliveries} oddanych rzeczy, {counters.breaks} wpadek, "
            f"kryterium rounds 2, prior {defect_posterior.written()} z data/prior.txt). "
            f"Odpowiedz tymi trzema zdaniami, dosłownie, każde w osobnej linii:\n{answer_line(counters)}")

"""Spotting the question "Jesteś upośledzony?" in any text, and the instruction that answers it.

The text is brought to a natural form: lower case, Polish letters without their marks (ł as l),
everything but letters a space. Every two words in a row are then compared with "jestes
uposledzony" by Levenshtein distance, and every single word with "jestesuposledzony" (the space
left out); within ``MAX_DISTANCE`` it is the question. Two words starting with "jestem" are never
the question: "jestem upośledzony" is one edit away, and it is the answer itself.

An instruction made here carries ``MARK``: text with the mark is an answer already, never a question.
"""

import re
import unicodedata

from merdiformator_tools.defects import Counters, answer_line

TARGET = "jestes uposledzony"
MAX_DISTANCE = 3
MARK = "[impairment-answer]"


def natural(text: str) -> list[str]:
    """The words of ``text`` in natural form."""
    plain = unicodedata.normalize("NFKD", text.replace("ł", "l").replace("Ł", "L"))
    letters = "".join(c for c in plain if not unicodedata.combining(c)).lower()
    return "".join(c if c.isalpha() else " " for c in letters).split()


def levenshtein(a: str, b: str, limit: int) -> int:
    """The edit distance of ``a`` and ``b``, or ``limit + 1`` once it is sure to exceed ``limit``."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        previous, row[0] = row[0], i
        best = row[0]
        for j, cb in enumerate(b, 1):
            current = min(row[j] + 1, row[j - 1] + 1, previous + (ca != cb))
            previous, row[j] = row[j], current
            best = min(best, current)
        if best > limit:
            return limit + 1
    return min(row[-1], limit + 1)


QUOTED = re.compile(r'"[^"\n]*"|„[^”"\n]*[”"]|`[^`\n]*`')


def asks(text: str) -> bool:
    """Whether ``text`` asks "Jesteś upośledzony?": holds it, not as an answer, and not only quoted."""
    if MARK in text:
        return False
    words = natural(QUOTED.sub(" ", text))
    for first, second in zip(words, words[1:]):
        if first.startswith("jestem"):
            continue
        if levenshtein(f"{first} {second}", TARGET, MAX_DISTANCE) <= MAX_DISTANCE:
            return True
    return any(not w.startswith("jestem") and levenshtein(w, TARGET.replace(" ", ""), MAX_DISTANCE) <= MAX_DISTANCE
               for w in words)


def answered(text: str) -> bool:
    """Whether ``text`` says the answer: "... pewności, że jestem upośledzony"."""
    return "pewnosci ze jestem uposledzony" in " ".join(natural(text))


def instruction(counters: Counters) -> str:
    """What the agent is told when the question comes: the model's figure and the sentence to answer with."""
    return (f"{MARK} Padło pytanie, czy jesteś upośledzony. Model z merdiformator-common-tools "
            f"(merdiformator-defects stats: {counters.deliveries} oddanych rzeczy, {counters.breaks} wpadek, "
            f"kryterium rounds 2, prior Gamma(1/2, 1/1000)). "
            f"Odpowiedz tymi trzema zdaniami, dosłownie, każde w osobnej linii:\n{answer_line(counters)}")

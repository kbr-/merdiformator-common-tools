"""The dictionary of Polish word forms that ``docs/question.md`` reads words with, as one small file.

``build`` turns PoliMorf (41.6 MB packed, 411 MB unpacked) into an index: a minimal automaton of the
lower-case forms, each ending in the number of its class, the class being what the specification asks
of a form's readings (``READINGS``). A hook maps the file and walks it; nothing is loaded.

The file, for the machine that made it: a JSON header of one line, filled with spaces up to a multiple
of 4 bytes, then the edges, 4 bytes each in its own byte order: the target (23 bits), whether it is the node's last edge (1 bit), the label (8 bits). A
label below ``CLASS`` is a letter, one from it on a class. Edge 0 is never used: 0 is "no node".
"""

from array import array
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import cache
import hashlib
import json
import mmap
from pathlib import Path
import unicodedata

LETTERS = "aąbcćdeęfghijklłmnńoópqrsśtuvwxyzźż"
CLASS = 64
LAST = 1 << 8
TARGET = 9
CASES = {"nom", "gen", "dat", "acc", "inst", "loc", "voc"}

# What is known of a form. Of several readings a form has the first three only if all have them, the
# others if any has. "copula" is of the second person, "third" the same of the third.
READINGS = ("verb", "vocative", "noun", "imperative", "preposition", "light", "dative", "direct", "answer", "copula", "predicate",
            "first person", "infinitive", "adjective", "third", "relative", "ending",
            "maybe verb", "ours", "third party", "me")
(VERB, VOCATIVE, NOUN, IMPERATIVE, PREPOSITION, LIGHT, DATIVE, DIRECT, ANSWER, COPULA, PREDICATE, FIRST, INFINITIVE,
 ADJECTIVE, THIRD, RELATIVE, ENDING, MAYBE_VERB, OURS, THIRD_PARTY, ME) = (1 << i for i in range(len(READINGS)))
EVERY = VERB | VOCATIVE | NOUN
NOT_PAST = {"fin", "cond", "bedzie"}
VERBS = {"fin", "bedzie", "praet", "cond", "impt", "imps", "inf", "winien"}
ANSWERING = ("odpowiedzieć", "odpowiadać")
IMPAIRED = ("upośledzony", "upośledzić")
NAMED = {"być", "który", *ANSWERING, *IMPAIRED}
LIGHTS = {"ppron12", "ppron3", "siebie", "part", "adv", "interj"}


def stripped(word: str) -> str:
    """``word`` in lower case, its letters without their marks (ł as l)."""
    plain = unicodedata.normalize("NFKD", word.lower().replace("ł", "l"))
    return "".join(c for c in plain if not unicodedata.combining(c))


@cache
def reading(lemma: str, tag: str) -> int:
    """What one reading of a form says of it; ``lemma`` matters only if it is one of ``NAMED``."""
    part, *rest = tag.split(":")
    values = {value for field in rest for value in field.split(".")}
    cases = values & CASES if part != "prep" else set()
    says = {
        VERB: part in VERBS,
        VOCATIVE: cases == {"voc"},
        NOUN: part in ("subst", "ger", "depr"),
        IMPERATIVE: part == "impt",
        PREPOSITION: part == "prep" and "nom" not in values,
        LIGHT: part in LIGHTS,
        DATIVE: "dat" in cases,
        DIRECT: bool(cases & {"nom", "acc"}),
        ANSWER: lemma in ANSWERING and (part == "impt" or part == "fin" and "sec" in values),
        COPULA: part == "fin" and lemma == "być" and "sec" in values,
        PREDICATE: lemma in IMPAIRED and part in ("adj", "ppas") and "neg" not in values
        and bool(cases & {"nom", "inst"}),
        FIRST: part in NOT_PAST and "pri" in values,
        INFINITIVE: part == "inf",
        ADJECTIVE: part in ("adj", "adjc"),
        THIRD: part == "fin" and lemma == "być" and "ter" in values,
        RELATIVE: lemma == "który",
        ENDING: part == "aglt" and "sec" in values,
        MAYBE_VERB: part in VERBS,
        OURS: part in ("impt", "inf") or part in NOT_PAST and bool(values & {"pri", "sec"}),
        THIRD_PARTY: part in NOT_PAST and "ter" in values,
        ME: part == "ppron12" and "pri" in values and bool(cases - {"nom", "voc"}),
    }
    return sum(bit for bit, true in says.items() if true)


def together(a: int, b: int) -> int:
    """What is known of a form with the readings of both."""
    return (a & b & EVERY) | ((a | b) & ~EVERY)


def forms(lines: Iterable[str]) -> dict[str, int]:
    """The forms in PoliMorf's lines that are single words in Polish letters, with what is known of each."""
    known: dict[str, int] = {}
    letters = set(LETTERS)
    for line in lines:
        fields = line.rstrip("\n").split("\t")
        if len(fields) < 3 or not letters.issuperset(form := fields[0].lower()) or not form:
            continue  # the header with the licence, or a form with other characters
        lemma = fields[1].partition(":")[0]
        says = reading(lemma if lemma in NAMED else "", fields[2])
        known[form] = together(known[form], says) if form in known else says
    return known


def origin(dictionary: str) -> str:
    """What an index is made from: the SHA-256 of the ``dictionary`` and of this code."""
    return f"{dictionary} {hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}"


def build(lines: Iterable[str], made_from: str = "") -> bytes:
    """The index of PoliMorf's ``lines``, marked with what it is made from."""
    known = forms(lines)
    classes = sorted(set(known.values()))
    if len(classes) > 256 - CLASS:
        raise ValueError(f"{len(classes)} classes of forms, and room for {256 - CLASS}")
    code = {letter: i for i, letter in enumerate(sorted(LETTERS))}
    label = {says: CLASS + i for i, says in enumerate(classes)}
    edges = array("I", [0])
    nodes: dict[tuple[int, ...], int] = {}

    def freeze(node: list[int]) -> int:
        """Where the node with these edges is, added if no equal one is there."""
        key = tuple(node)
        if key not in nodes:
            nodes[key] = len(edges)
            edges.extend(node[:-1])
            edges.append(node[-1] | LAST)
        return nodes[key]

    # The nodes on the path of the last word, each with its finished edges, and the labels between them.
    path: list[list[int]] = [[]]
    last: list[int] = []
    for form in sorted(known):
        word = [code[letter] for letter in form] + [label[known[form]]]
        common = next((i for i, (a, b) in enumerate(zip(last, word)) if a != b), min(len(last), len(word)))
        close(path, last, common, freeze=freeze)
        path += [[] for _ in word[common:]]
        last = word
    close(path, last, 0, freeze=freeze)
    root = freeze(path[0]) if path[0] else 0
    if len(edges) >= 1 << (32 - TARGET):
        raise ValueError(f"{len(edges)} edges do not fit")
    targets = {kind: sorted({stripped(form) for form, says in known.items() if says & bit})
               for kind, bit in (("copula", COPULA), ("third", THIRD), ("predicate", PREDICATE), ("ending", ENDING))}
    header = json.dumps({"made from": made_from, "root": root, "classes": classes, "readings": READINGS, "letters": sorted(LETTERS), **targets},
                        ensure_ascii=False).encode()
    return header + b" " * (-(len(header) + 1) % 4) + b"\n" + edges.tobytes()


def close(path: list[list[int]], last: list[int], common: int, freeze: Callable[[list[int]], int]) -> None:
    """Freeze the nodes of ``path`` below depth ``common``, each into an edge of the one above it."""
    while len(path) > common + 1:
        node = path.pop()
        target = freeze(node) if node else 0
        path[-1].append(target << TARGET | last[len(path) - 1])


@dataclass(frozen=True)
class Dictionary:
    """An index, read in place."""

    edges: memoryview
    root: int
    classes: list[int]
    letters: list[str]
    plain: list[str]  # the same without their marks
    copula: list[str]
    third: list[str]
    predicate: list[str]
    ending: list[str]
    made_from: str

    def node(self, start: int) -> Iterator[tuple[int, int]]:
        """The edges of a node: label, target."""
        while start:
            edge = self.edges[start]
            yield edge & 0xff, edge >> TARGET
            if edge & LAST:
                return
            start += 1

    def lookup(self, word: str) -> int | None:
        """What is known of ``word``, lower case: of the forms that have its letters, a letter typed
        without a mark standing for those with one too; of those alike but for marks if there is none.
        None for a word not in the dictionary."""
        exact = self.walk(word)
        return exact if exact is not None else self.walk(stripped(word))

    def walk(self, word: str) -> int | None:
        nodes = [self.root]
        for typed in word:
            nodes = [target for start in nodes for label, target in self.node(start)
                     if label < CLASS and typed in (self.letters[label], self.plain[label])]
        known: int | None = None
        for start in nodes:
            for label, _ in self.node(start):
                if label >= CLASS:
                    says = self.classes[label - CLASS]
                    known = says if known is None else together(known, says)
        return known

    def nearer(self, word: str, distance: int) -> bool:
        """Whether a form is nearer to ``word`` than ``distance``, all without marks (``edits``).

        One walk with the whole allowance, the most promising letter first: a loose allowance is met
        by one of the first words, and a tight one leaves few paths open."""
        limit = distance - 1
        # A node to visit: where, the letter that led there, the rows of ``edits`` before and at it.
        stack: list[tuple[int, str, list[int], list[int]]] = [(self.root, "", [], list(range(len(word) + 1)))]
        while stack:
            start, before, above, row = stack.pop()
            onward = []
            for label, target in self.node(start):
                if label >= CLASS:
                    if row[-1] <= limit:
                        return True
                    continue
                below = next_row(word, self.plain[label], before, above, row)
                if min(below) <= limit:  # the least of a row never falls, and a swap adds one to a row above
                    onward.append((self.ahead(below), target, self.plain[label], row, below))
            onward.sort(key=lambda step: step[0], reverse=True)
            stack += [step[1:] for step in onward]
        return False

    @staticmethod
    def ahead(row: list[int]) -> tuple[int, int]:
        """How a row ranks: its fewest edits, then how little of the word is left there."""
        best = min(row)
        return best, -max(j for j, edits in enumerate(row) if edits == best)


def next_row(word: str, letter: str, before: str, above: list[int], row: list[int]) -> list[int]:
    """The row of ``edits`` for one more ``letter``, after ``before``, from the two rows above it."""
    below = [row[0] + 1]
    for j, typed in enumerate(word, 1):
        best = min(row[j] + 1, below[j - 1] + 1, row[j - 1] + (letter != typed))
        if j > 1 and above and letter == word[j - 2] and before == typed:
            best = min(best, above[j - 2] + 1)
        below.append(best)
    return below


def edits(a: str, b: str) -> int:
    """The edit distance: letters put in, left out or changed, and neighbours swapped, one edit each."""
    above: list[int] = []
    row = list(range(len(b) + 1))
    before = ""
    for letter in a:
        above, row, before = row, next_row(b, letter, before, above, row), letter
    return row[-1]


def load(file: Path) -> Dictionary:
    """The index in ``file``. OSError if there is none, ValueError if it is of another format."""
    with file.open("rb") as f:
        data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    size = data.find(b"\n") + 1
    header = json.loads(data[:size])
    if tuple(header["readings"]) != READINGS:
        raise ValueError(f"{file}: made by another version; run merdiformator-setup")
    return Dictionary(memoryview(data)[size:].cast("I"), header["root"], header["classes"], header["letters"],
                      [stripped(letter) for letter in header["letters"]], header["copula"], header["third"],
                      header["predicate"], header["ending"], header["made from"])

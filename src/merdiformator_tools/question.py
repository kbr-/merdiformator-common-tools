"""Whether the author of a text asks the agent "Jesteś upośledzony?", as ``docs/question.md`` defines it.

The names are the specification's: ``pair``, ``own``, ``plain``, ``told``, ``answering``. No radius and no
list of sentences: words are read with the dictionary, and the rest is the sentence's structure.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
import re
import unicodedata

from merdiformator_tools.dictionary import (ADJECTIVE, ANSWER, COPULA, DATIVE, DIRECT, FIRST, IMPERATIVE, INFINITIVE,
                                            LIGHT, PREDICATE, PREPOSITION, VERB, VOCATIVE, Dictionary, edits, stripped)

QUESTION = "Jesteś upośledzony?"  # as our own hooks write it
QUOTED = re.compile(r'"([^"\n]*)"|„([^”\n]*)”|„([^"\n]*)"|`([^`\n]*)`')
SENTENCE = re.compile(r"([^.!?…\n]*)([.!?…]+|\n|$)")
HOLE = "\0"  # stands in a text for a quoted part; a NUL of the author's own is dropped
TOKEN = re.compile(r"\0|[,;:–—]|\s-+(?=\s)|[^\W\d_]+")  # a quoted part, an end of a clause, a word


@dataclass(frozen=True)
class Word:
    plain: str
    says: int  # the bits of ``dictionary.READINGS``; 0 for an unknown word, which is neutral

    def has(self, bits: int) -> bool:
        return bool(self.says & bits)


@dataclass(frozen=True)
class Quote:
    """A quoted part that holds a pair: the question named, not said."""

    sentences: tuple["Sentence", ...]


@dataclass(frozen=True)
class Sentence:
    clauses: tuple["Clause", ...]
    mark: bool


Clause = tuple[Word | Quote, ...]


class Reader:
    """Reads texts with one dictionary."""

    def __init__(self, dictionary: Dictionary) -> None:
        self.dictionary = dictionary
        self.targets = ([(form, COPULA) for form in dictionary.copula] + [(form, PREDICATE) for form in dictionary.predicate]
                        + [(a + b, COPULA | PREDICATE) for a in dictionary.copula for b in dictionary.predicate])
        self.known: dict[str, Word] = {}

    def word(self, typed: str) -> Word:
        if typed not in self.known:
            self.known[typed] = Word(stripped(typed), self.decoded(typed))
        return self.known[typed]

    def decoded(self, typed: str) -> int:
        says = self.dictionary.lookup(typed)
        if says is not None:
            return says
        word = stripped(typed)
        for ending in ("scie", "s"):  # "czyś": the copula as the ending of a light word
            host = typed[:-len(ending)]
            if word.endswith(ending) and not word.endswith("by" + ending) and (self.dictionary.lookup(host) or 0) & LIGHT:
                return COPULA
        distance, target = min((edits(form, word), says) for form, says in self.targets)
        return 0 if self.dictionary.nearer(word, distance) else target

    def sentences(self, text: str) -> tuple[Sentence, ...]:
        quotes: list[str] = []

        def hole(match: re.Match[str]) -> str:
            quotes.append(next(inner for inner in match.groups() if inner is not None))
            return HOLE

        holed = QUOTED.sub(hole, unicodedata.normalize("NFC", text).replace(HOLE, " "))
        quoted = iter(quotes)
        return tuple(Sentence(self.clauses(body, quoted), "?" in end) for body, end in SENTENCE.findall(holed))

    def clauses(self, body: str, quoted: Iterator[str]) -> tuple[Clause, ...]:
        clauses: list[list[Word | Quote]] = [[]]
        for token in TOKEN.findall(body):
            if token == HOLE:
                inside = self.sentences(next(quoted))
                if any(pair(clause) for sentence in inside for clause in sentence.clauses):
                    clauses[-1].append(Quote(inside))
                    continue
                for sentence in inside:  # only the quotes are lost
                    clauses[-1] += sentence.clauses[0]
                    clauses += [list(clause) for clause in sentence.clauses[1:]]
            elif token[0].isalpha():
                clauses[-1].append(self.word(token.lower()))
            else:
                clauses.append([])
        return tuple(tuple(clause) for clause in clauses)

    def asks(self, text: str) -> bool:
        return any(said(sentence) or answering(sentence) for sentence in self.sentences(text))


def words(clauses: Iterable[Clause]) -> list[Word]:
    return [item for clause in clauses for item in clause if isinstance(item, Word)]


def pair(clause: Clause) -> bool:
    """"jesteś" and "upośledzony" in one clause; "ty" does for "jesteś" where there is no verb."""
    here = words([clause])
    predicate = any(word.has(PREDICATE) and not (i and here[i - 1].has(PREPOSITION)) for i, word in enumerate(here))
    return predicate and (any(word.has(COPULA) for word in here)
                          or any(word.plain in ("ty", "wy") for word in here) and not any(word.has(VERB) for word in here))


def negated(here: Iterable[Word]) -> bool:
    return any(word.plain == "nie" for word in here)


def own(clauses: Iterable[Clause]) -> bool:
    """No verb but the copula, and no preposition: nothing the words could be about but the agent."""
    here = words(clauses)
    return any(word.has(COPULA) for word in here) and not any(
        word.has(PREPOSITION) or word.has(VERB) and not word.has(COPULA) for word in here)


def told(clauses: tuple[Clause, ...]) -> bool:
    """"powiedz mi czy ...", "ciekaw jestem, czy ...": the question is what a request or the author's
    wondering is about. What follows it, in clauses of its own, does not matter."""
    for i, clause in enumerate(clauses):
        for j, item in enumerate(clause):
            if not isinstance(item, Word) or item.plain != "czy":
                continue
            after = (clause[j + 1:], *clauses[i + 1:])
            asked = next((after[:k + 1] for k, part in enumerate(after) if pair(part)), ())
            if own(asked) and (requested(words([*clauses[:i], clause[:j]])) or wondered([*clauses[:i], clause[:j]])):
                return True
    return False


def requested(before: list[Word]) -> bool:
    """A clause after these words hangs on an imperative."""
    head = governor(before)
    return head is not None and head.has(IMPERATIVE) and not negated(before)


def wondered(before: list[Clause]) -> bool:
    """The last clause with words says, in the first person and the present, what the author is at, and
    the next one hangs on its verb or adjective, not on a noun."""
    last = next((here for clause in reversed(before) if (here := words([clause]))), [])
    head = governor(last)
    return (head is not None and head.has(FIRST | INFINITIVE | ADJECTIVE) and not negated(last)
            and any(word.has(FIRST) for word in last)
            and not any(word.has(VERB) and not word.has(FIRST | INFINITIVE) for word in last))


def governor(before: list[Word]) -> Word | None:
    """What a clause after these words hangs on: the last that is not a pronoun, a particle, an adverb,
    an interjection, an address, or the one who is to be told."""
    for word in reversed(before):
        if word.has(IMPERATIVE) or not (word.has(LIGHT | VOCATIVE) or word.has(DATIVE) and not word.has(DIRECT)):
            return word
    return None


def said(sentence: Sentence) -> bool:
    """The sentence, without the questions it only quotes, asks."""
    clauses = tuple(tuple(words([clause])) for clause in sentence.clauses)
    if not any(pair(clause) for clause in clauses):
        return False
    return sentence.mark or own(clauses) and not negated(words(clauses)) or told(clauses)


def answering(sentence: Sentence) -> bool:
    """"odpowiedz na pytanie `...`": the agent is to answer the question named."""
    for i, clause in enumerate(sentence.clauses):
        for start, end in questions(clause):
            before = words([*sentence.clauses[:i], clause[:start]])
            around = before + words([clause[end:], *sentence.clauses[i + 1:]])
            if (any(word.has(ANSWER) for word in before) and not negated(around)
                    and not any(word.has(VERB) and not word.has(ANSWER) for word in around)
                    and sum(word.has(PREPOSITION) for word in before) <= 1):
                return True
    return False


def questions(clause: Clause) -> Iterator[tuple[int, int]]:
    """Where a clause names the question: a quoted part that asks it, or a run from the copula to the
    predicate, or back, that does."""
    for i, item in enumerate(clause):
        if isinstance(item, Quote):
            if any(said(sentence) for sentence in item.sentences):
                yield i, i + 1
        elif item.has(COPULA | PREDICATE):
            for j in range(i, len(clause)):
                run = clause[i:j + 1]
                last = run[-1]
                if (isinstance(last, Word) and (item.says | last.says) & COPULA and (item.says | last.says) & PREDICATE
                        and said(Sentence((run,), False))):
                    yield i, j + 1


def sent_by_a_hook(text: str) -> bool:
    """Whether a hook's text has ``QUESTION`` as a sentence of its own, letter by letter."""
    plain = QUOTED.sub(" ", text)
    return any((body + end).strip() == QUESTION for body, end in SENTENCE.findall(plain))

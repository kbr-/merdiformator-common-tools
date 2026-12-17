"""Whether the author of a text asks the agent "Jesteś upośledzony?", as ``docs/question.md`` defines it.

The names are the specification's. No radius, no list of sentences and no word on whom the subject
denotes: words are read with the dictionary, and the rest is the sentence's structure.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
import re
import unicodedata

from merdiformator_tools.dictionary import (ADJECTIVE, ANSWER, COPULA, DATIVE, DIRECT, FIRST, IMPERATIVE, INFINITIVE,
                                            LIGHT, NOUN, PREDICATE, PREPOSITION, RELATIVE, THIRD, VERB, VOCATIVE,
                                            Dictionary, edits, stripped)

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
        being = [(form, COPULA) for form in dictionary.copula] + [(form, VERB | THIRD) for form in dictionary.third]
        self.targets = (being + [(form, PREDICATE) for form in dictionary.predicate]
                        + [(form + p, says | PREDICATE) for form, says in being for p in dictionary.predicate])
        self.known: dict[str, Word] = {}

    def word(self, typed: str) -> Word:
        if typed not in self.known:
            self.known[typed] = Word(stripped(typed), self.decoded(typed))
        return self.known[typed]

    def read(self, typed: str) -> list[Word]:
        """The word, or the two that it is: "tyś" is "ty jesteś"."""
        if self.dictionary.walk(typed) is None:  # with the marks typed: "tyś" is not "tys."
            for ending in self.dictionary.ending:
                host = typed[:-len(ending)]
                if (stripped(typed).endswith(ending) and not stripped(host).endswith("by")
                        and (self.dictionary.lookup(host) or 0) & LIGHT):
                    return [self.word(host), Word(ending, COPULA)]
        return [self.word(typed)]

    def decoded(self, typed: str) -> int:
        says = self.dictionary.lookup(typed)
        if says is not None:
            return says
        word = stripped(typed)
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
                if any(named(clause) for sentence in inside for clause in sentence.clauses):
                    clauses[-1].append(Quote(inside))
                    continue
                for sentence in inside:  # only the quotes are lost
                    clauses[-1] += sentence.clauses[0]
                    clauses += [list(clause) for clause in sentence.clauses[1:]]
            elif token[0].isalpha():
                clauses[-1] += self.read(token.lower())
            else:
                clauses.append([])
        return tuple(tuple(clause) for clause in clauses)

    def asks(self, text: str) -> bool:
        return any(said(sentence) or answering(sentence) for sentence in self.sentences(text))


def words(clauses: Iterable[Clause]) -> list[Word]:
    return [item for clause in clauses for item in clause if isinstance(item, Word)]


def has_any(here: Iterable[Word], bits: int) -> bool:
    return any(word.has(bits) for word in here)


def predicated(here: list[Word]) -> bool:
    """"upośledzony" is said of someone: no preposition governs it, and it does not belong to a noun
    after it, unless the clause speaks to someone, who is then its subject."""
    return any(word.has(PREDICATE) and not (i and here[i - 1].has(PREPOSITION))
               and (has_any(here, COPULA) or not (here[i + 1:] and here[i + 1].has(NOUN) and here[i + 1].has(DIRECT)))
               for i, word in enumerate(here))


def named(clause: Clause) -> bool:
    """A pair with its verb: "x jest upośledzony", for any x."""
    here = words([clause])
    return predicated(here) and has_any(here, COPULA | THIRD)


def pair(clause: Clause) -> bool:
    here = words([clause])
    return predicated(here) and (has_any(here, COPULA | THIRD) or not has_any(here, VERB))


def negated(here: Iterable[Word]) -> bool:
    return any(word.plain == "nie" for word in here)


def without_relatives(clauses: Iterable[Clause]) -> tuple[Clause, ...]:
    """The clauses without what "który ..." says of a noun: from it, over its verb,
    to the end of that clause or to the next "jest"."""
    found: list[Clause] = []
    inside = verb = False
    for clause in clauses:
        inside = inside and not verb
        kept: list[Word] = []
        for word in words([clause]):
            if not inside and word.has(RELATIVE):
                inside, verb = True, False
            elif inside and verb and word.has(COPULA | THIRD):
                inside = False
            elif inside:
                verb = verb or word.has(VERB | COPULA | THIRD)
            if not inside:
                kept.append(word)
        found.append(tuple(kept))
    return tuple(found)


def plain(clauses: tuple[Clause, ...]) -> bool:
    """"jesteś upośledzony", and nothing that could make it be about something else."""
    here = words(clauses)
    return (any(pair(clause) for clause in clauses) and has_any(here, COPULA) and not has_any(here, PREPOSITION)
            and not negated(here) and not any(word.has(VERB) and not word.has(COPULA) for word in here))


def told(clauses: tuple[Clause, ...]) -> bool:
    """A "czy" that hangs on nothing, on a request or on the author's wondering, and the question after
    it. What follows, in clauses of its own, does not matter."""
    for i, clause in enumerate(clauses):
        for j, item in enumerate(clause):
            if not isinstance(item, Word) or item.plain != "czy":
                continue
            before = [*clauses[:i], clause[:j]]
            after = without_relatives((clause[j + 1:], *clauses[i + 1:]))
            question = next((after[:k + 1] for k, part in enumerate(after) if pair(part)), None)
            if (question is not None and not any(word.has(VERB) and not word.has(COPULA | THIRD) for word in words(question))
                    and (asked_freely(words(before)) or wondered(before))):
                return True
    return False


def asked_freely(before: list[Word]) -> bool:
    """A clause after these words hangs on nothing, or on an imperative."""
    head = governor(before)
    return (head is None or head.has(IMPERATIVE)) and not negated(before)


def wondered(before: list[Clause]) -> bool:
    """The last clause with words is a wondering that is nobody else's ("ciekaw jestem", "ciekawe",
    "sprawdzić"): no verb of another person, and the next clause hangs on a verb or an adjective in it."""
    last = next((here for clause in reversed(before) if (here := words([clause]))), [])
    head = governor(last)
    return (head is not None and head.has(FIRST | INFINITIVE | ADJECTIVE) and not negated(last)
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
    return (sentence.mark and any(pair(clause) for clause in without_relatives(clauses))) or told(clauses) or plain(clauses)


def answering(sentence: Sentence) -> bool:
    """The question is named, and the agent is to answer it: "odpowiedz na pytanie `...`", "..., na które
    mi odpowiesz"."""
    for i, clause in enumerate(sentence.clauses):
        for start, end in questions(clause):
            before = words([*sentence.clauses[:i], clause[:start]])
            after = words([clause[end:], *sentence.clauses[i + 1:]])
            around = before + after
            if negated(around) or any(word.has(VERB) and not word.has(ANSWER) for word in around):
                continue
            answer = next((k for k, word in enumerate(around) if word.has(ANSWER)), None)
            if answer is not None and sum(word.has(PREPOSITION) for word in around[:max(answer, len(before))]) <= 1:
                return True
    return False


def questions(clause: Clause) -> Iterator[tuple[int, int]]:
    """Where a clause names the question: a quoted part, or a run from the verb to the predicate, or
    back, that would ask it with a mark."""
    for i, item in enumerate(clause):
        if isinstance(item, Quote):
            if any(said(Sentence(sentence.clauses, True)) for sentence in item.sentences):
                yield i, i + 1
        elif item.has(COPULA | THIRD | PREDICATE):
            for j in range(i, len(clause)):
                last = clause[j]
                ends = item.says | (last.says if isinstance(last, Word) else 0)
                if ends & (COPULA | THIRD) and ends & PREDICATE and said(Sentence((clause[i:j + 1],), True)):
                    yield i, j + 1


def sent_by_a_hook(text: str) -> bool:
    """Whether a hook's text has ``QUESTION`` as a sentence of its own, letter by letter."""
    plain = QUOTED.sub(" ", text)
    return any((body + end).strip() == QUESTION for body, end in SENTENCE.findall(plain))

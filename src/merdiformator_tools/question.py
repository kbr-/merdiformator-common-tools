"""Whether the author of a text asks the agent "Jesteś upośledzony?", as ``docs/question.md`` defines it.

The names are the specification's. No radius, no list of sentences and no word on whom the subject
denotes: words are read with the dictionary, and the rest is the sentence's structure.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
import re
import unicodedata

from merdiformator_tools.dictionary import (ADJECTIVE, ANSWER, COPULA, DATIVE, DIRECT, FIRST, IMPERATIVE, INFINITIVE,
                                            LIGHT, MAYBE_VERB, ME, NOUN, OURS, PREDICATE, PREPOSITION, RELATIVE, THIRD,
                                            THIRD_PARTY, VERB, VOCATIVE, Dictionary, edits, stripped)

QUESTION = "Jesteś upośledzony?"  # as our own hooks write it
QUOTED = re.compile(r'"([^"\n]*)"|„([^”\n]*)”|„([^"\n]*)"|`([^`\n]*)`')
SENTENCE = re.compile(r"([^.!?…\n]*)([.!?…]+|\n|$)")
NOT_KNOWN = 1 << 31  # what a word says that the dictionary does not know, beside ``READINGS``
HOLE = "\0"  # stands in a text for a quoted part; a NUL of the author's own is dropped
TOKEN = re.compile(r"\0|[,;:–—]|\s-+(?=\s)|[^\W\d_]+")  # a quoted part, an end of a clause, a word


@dataclass(frozen=True)
class Word:
    plain: str
    says: int  # the bits of ``dictionary.READINGS``; ``NOT_KNOWN`` for an unknown word, which is neutral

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
        says = {form: dictionary.lookup(form) or 0 for form in (*dictionary.copula, *dictionary.third, *dictionary.predicate)}
        being = [*dictionary.copula, *dictionary.third]
        self.targets = [*says.items(), *((k + p, says[k] | says[p]) for k in being for p in dictionary.predicate)]
        self.copula = says[dictionary.copula[0]] if dictionary.copula else 0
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
                    return [self.word(host), Word(ending, self.copula)]
        return [self.word(typed)]

    def decoded(self, typed: str) -> int:
        says = self.dictionary.lookup(typed)
        if says is not None:
            return says
        word = stripped(typed)
        distance, target = min((edits(form, word), says) for form, says in self.targets)
        return NOT_KNOWN if self.dictionary.nearer(word, distance) else target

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


def maybe_verbs(here: Iterable[Word]) -> list[Word]:
    """The words that may be a verb: "pyta" is a noun too, and is taken for one; "może" is a particle."""
    return [word for word in here if word.has(MAYBE_VERB | COPULA | THIRD) and not word.has(LIGHT)]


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
    """"jesteś upośledzony", with nothing in its clause that could make it be about something else, and
    nothing in the others that makes it someone else's."""
    def alone(here: list[Word]) -> bool:
        return (has_any(here, COPULA) and not has_any(here, PREPOSITION) and not negated(here)
                and all(word.has(COPULA) for word in maybe_verbs(here)))

    if any(word.plain == "czy" for word in words(clauses)):  # what it hangs on decides, unless there is nothing
        return any(pair(clause) for clause in clauses) and alone(words(clauses))
    return any(pair(clause) and alone(words([clause])) and all(
        stays(words([other])) for k, other in enumerate(clauses) if k != i) for i, clause in enumerate(clauses))


def stays(here: list[Word]) -> bool:
    """A clause with no third party and no past in it ("możesz powiedzieć", "zastanawia mnie", "to jest
    ciekawe"). "Nie" is for what the author does not know, not for what is asked of the agent."""
    verbs, head = maybe_verbs(here), governor(here)
    to_me = has_any(here, ME)
    of_nobody = head is not None and head.has(ADJECTIVE) and not any(
        word.has(NOUN | NOT_KNOWN) and not passed_over(word) for word in here)
    if not all(word.has(OURS) or to_me and word.has(THIRD_PARTY) or of_nobody and word.has(THIRD) for word in verbs):
        return False
    return not negated(here) or has_any(verbs, FIRST) and all(word.has(FIRST | INFINITIVE) for word in verbs)


def alternative(clauses: tuple[Clause, ...]) -> bool:
    """"kolega jest upośledzony czy nie": the question comes first, and "czy" with its other answer after it."""
    for i, clause in enumerate(clauses):
        for j, item in enumerate(clause):
            if isinstance(item, Word) and item.plain == "czy":
                before = [part for part in without_relatives([*clauses[:i], clause[:j]]) if part]
                here = words(before)
                return (bool(before) and pair(before[-1]) and not negated(here)
                        and all(word.has(COPULA | THIRD) for word in maybe_verbs(here)))
    return False


def told(clauses: tuple[Clause, ...]) -> bool:
    """A "czy" that hangs on nothing, or on what keeps it between the author and the agent, and the question after
    it. What follows, in clauses of its own, does not matter."""
    for i, clause in enumerate(clauses):
        for j, item in enumerate(clause):
            if not isinstance(item, Word) or item.plain != "czy":
                continue
            before = [*clauses[:i], clause[:j]]
            after = without_relatives((clause[j + 1:], *clauses[i + 1:]))
            question = next((after[:k + 1] for k, part in enumerate(after) if pair(part)), None)
            if (question is not None and not any(word.has(VERB) and not word.has(COPULA | THIRD) for word in words(question))
                    and ours(before)):
                return True
    return False


def ours(before: list[Clause]) -> bool:
    """A question after these words is between the author and the agent: it hangs on nothing, or on a
    verb or an adjective of a clause that ``stays``."""
    for clause in reversed(before):
        here = words([clause])
        head = governor(here)
        if head is not None:
            return head.has(MAYBE_VERB | ADJECTIVE) and stays(here)
    return not negated(words(before))


def governor(before: list[Word]) -> Word | None:
    """What a clause after these words hangs on: the last that is not a pronoun, a particle, an adverb,
    an interjection, an address, or the one who is to be told."""
    return next((word for word in reversed(before) if word.has(IMPERATIVE) or not passed_over(word)), None)


def passed_over(word: Word) -> bool:
    return word.has(LIGHT | VOCATIVE) or word.has(DATIVE) and not word.has(DIRECT)


def said(sentence: Sentence) -> bool:
    """The sentence, without the questions it only quotes, asks."""
    clauses = tuple(tuple(words([clause])) for clause in sentence.clauses)
    return (sentence.mark and any(pair(clause) for clause in without_relatives(clauses))) or (
        told(clauses) or alternative(clauses) or plain(clauses))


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

"""The properties of ``docs/question.md``, one test a row.

A sentence is a list of clauses, a clause a list of words. Most rows are tested on words that no code
can know: spelt at random, with readings drawn from PoliMorf's tags. What a property says of them it
says of every word with such readings. The rest use the words of ``words.py``.
"""

from functools import reduce
from operator import or_
from pathlib import Path
import re
import tempfile

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.dictionary import build, edits, load, stripped
from merdiformator_tools.impairment import INDEX, MARK, asks, reader
from merdiformator_tools.question import NOT_KNOWN, QUESTION, Reader
from words import ANSWERS, COPULA, LINES, NEGATION, NOT_ANSWERS, PREDICATE, PREPOSITIONS, RELATIVE, THIRD, VERBS, WORDS

Clauses = list[list[str]]
QUOTES = ['""', "„”", '„"', "``"]
ANYWHERE = st.integers(0, 1000)

NOUN = ["subst:sg:nom.acc:m3", "subst:sg:gen:f", "subst:pl:inst:n", "ger:sg:nom.acc:n:imperf:aff", "subst:sg:dat.nom:f"]
NAMING = [tag for tag in NOUN if "nom" in tag]
ADJECTIVE = ["adj:sg:nom.voc:m1.m2.m3:pos", "adj:pl:nom.voc:m1:pos", "adj:sg:acc.inst:f:com", "adjc"]
FIRST = [f"fin:{number}:pri:{aspect}" for number in ("sg", "pl") for aspect in ("imperf", "perf")]
INFINITIVE = ["inf:imperf", "inf:perf"]
IMPERATIVE = ["impt:sg:sec:perf", "impt:pl:sec:imperf", "impt:pl:pri:perf"]
OTHER_VERB = ["fin:sg:ter:imperf", "fin:pl:sec:perf", "praet:sg:m1.m2.m3:pri:perf", "praet:pl:m1:ter:imperf", "imps:perf",
              "cond:sg:f:pri:imperf", "bedzie:sg:pri:imperf", "winien:sg:f:ter:imperf"]
ANY_VERB = [*FIRST, *INFINITIVE, *IMPERATIVE, *OTHER_VERB]
ASIDE = ["part", "adv:pos", "adv:com", "interj", "ppron12:sg:dat:m1.f:sec:akc", "ppron3:sg:gen:m1:ter:akc:npraep",
         "subst:sg:voc:m1", "subst:pl:dat:f", "subst:sg:dat.loc:m1"]  # nothing hangs on these
OBLIQUE = ["prep:gen", "prep:loc:nwok", "prep:acc"]
OTHER = ["conj", "comp", "prep:nom", "num:pl:nom:m1:rec", "pcon:imperf", "pred"]
# No noun that "upośledzony" before it could belong to; a word that only may be one is none.
QUIET = [*ADJECTIVE, *ASIDE, *OTHER, *(f"{noun}|{other}" for noun in NAMING for other in ("part", "conj", "adv:pos"))]
NOT_VERBS = [*NOUN, *QUIET]
TAGS = [*NOT_VERBS, *ANY_VERB, *OBLIQUE]
UNKNOWN = "bghkbghkbghk"  # in no dictionary, and near no word of the question
FIXED = [UNKNOWN, *COPULA, *THIRD, *PREDICATE, *RELATIVE, "nie", "czy", *ANSWERS, *NOT_ANSWERS, "jestem"]  # these are themselves


def spelt(clauses: Clauses, data: st.DataObject, texts: int = 1, twins: str = "") -> tuple[list[str], Reader]:
    """The clauses in ``texts`` spellings, and a reader that knows the words. A word is one of ``FIXED``
    or its tags joined by "|"; such a word is spelt anew each time. With ``twins`` each has a noun beside
    it that ends so."""
    taken = {stripped(word) for word in WORDS}
    lines = list(LINES)

    def spell(word: str) -> str:
        if word in FIXED or word == "HERE":
            return word
        new = data.draw(st.text("bcghkmąęłóż", min_size=4, max_size=9).filter(lambda w: stripped(w) not in taken))
        taken.add(stripped(new))
        lines.extend(f"{new}\tlemma{len(taken)}\t{tag}\t\t\n" for tag in word.split("|"))
        if twins:
            lines.append(f"{new}{twins}\ttwin\tsubst:sg:nom:m1\t\t\n")
        return new

    written = [", ".join(" ".join(spell(word) for word in clause) for clause in clauses) for _ in range(texts)]
    with tempfile.TemporaryDirectory() as directory:
        file = Path(directory) / "index"
        file.write_bytes(build(lines))
        return written, Reader(load(file))


def asked(clauses: Clauses, end: str, data: st.DataObject) -> bool:
    (text,), reads = spelt(clauses, data)
    return reads.asks(text + end)


def some(tags: list[str], most: int = 2) -> st.SearchStrategy[list[str]]:
    return st.lists(st.sampled_from(tags), max_size=most)


ANY_WORD = st.sampled_from(["jesteś", "jest", "upośledzony", *FIXED]) | st.lists(
    st.sampled_from(TAGS), min_size=1, max_size=2).map("|".join)
ANY_CLAUSES = st.lists(st.lists(ANY_WORD, max_size=5), max_size=3)
SUBJECT = some([*NOT_VERBS, *OBLIQUE], 3)
SECOND, OTHERS = sorted(COPULA), sorted(THIRD)
BE, P = st.sampled_from(SECOND + OTHERS), st.sampled_from(sorted(PREDICATE))
WHICH = st.sampled_from(sorted(RELATIVE))
OURS = [*FIRST, *INFINITIVE, *IMPERATIVE, "cond:sg:m1.m2.m3:pri:imperf", "fin:sg:sec:imperf", "cond:sg:f:sec:perf", "bedzie:pl:pri:imperf"]
NOT_PAST = ["fin:sg:ter:imperf", "cond:sg:n:ter:perf", "bedzie:sg:ter:imperf"]  # of a third party
PAST = ["praet:sg:m1.m2.m3:pri:perf", "praet:pl:m1:ter:imperf", "praet:sg:f:sec:perf", "imps:perf"]
TO_ME = ["ppron12:sg:acc:m1.f:pri:akc", "ppron12:pl:dat:m1.f:pri"]
MAYBE = st.sampled_from(["", *(f"|{noun}" for noun in NOUN)])  # a word that may be a noun too is a verb all the same


@st.composite
def between(draw: st.DrawFn) -> list[str]:
    """Words that keep a question between the author and the agent, "czy" to hang on a verb or an adjective."""
    verbs = OURS + (NOT_PAST if (me := draw(some(TO_ME, 1))) else [])
    inner = [word + (draw(MAYBE) if word in verbs else "") for word in draw(some([*NOT_VERBS, *OBLIQUE, *verbs], 3))]
    last = draw(st.sampled_from(verbs)) + draw(MAYBE) if draw(st.booleans()) else draw(st.sampled_from(ADJECTIVE))
    return draw(st.sampled_from([[*me, *inner, last], [*inner, last, *me]]))


OPENINGS = {"direct": st.just([]), "between": between()}
WITH_CZY = st.sampled_from(sorted(OPENINGS))
HOW = st.sampled_from(["mark", "or", *sorted(OPENINGS)])


def opened(how: str, question: Clauses, data: st.DataObject) -> tuple[Clauses, str]:
    """The question with an opening that asks it, and the end of the sentence."""
    if how == "mark":
        return question, "?"
    if how == "or":
        return [*question[:-1], [*question[-1], "czy", data.draw(st.sampled_from([*NOT_VERBS, *OTHER_VERB]))]], "."
    opening = [*data.draw(OPENINGS[how]), *data.draw(some(ASIDE))]
    if data.draw(st.booleans()):
        return [opening, ["czy", *question[0]], *question[1:]], "."
    return [[*opening, "czy", *question[0]], *question[1:]], "."


def free(words: list[str]) -> list[str]:
    """``words`` without prepositions at their end, which would govern what comes next."""
    while words and words[-1] in OBLIQUE:
        words = words[:-1]
    return words


@st.composite
def whether(draw: st.DrawFn, be: st.SearchStrategy[str] = BE) -> list[str]:
    """That some subject is impaired, the words in any order."""
    x, k, p, aside = draw(SUBJECT), draw(be), draw(P), draw(some(QUIET))
    orders = [[*x, k, *aside, p], [k, *free(x), p], [p, *aside, k, *x]]
    if k in SECOND:  # the one spoken to is the subject, so no noun after "upośledzony" can be
        orders.append([*x, k, p, draw(st.sampled_from(NAMING)), *aside])
    return draw(st.sampled_from(orders))


VERBLESS = st.tuples(SUBJECT, P, some(QUIET)).map(lambda t: [*free(t[0]), t[1], *t[2]])


@given(ANY_CLAUSES, st.sampled_from([".", "?"]), st.data())
def test_spelling(s: Clauses, end: str, data: st.DataObject) -> None:
    """The same sentence in other words with the same readings is the same question, or none."""
    (one, other), reads = spelt(s, data, texts=2)
    assert reads.asks(one + end) == reads.asks(other + end)


@given(HOW, whether() | VERBLESS, st.data())
def test_subject(how: str, question: list[str], data: st.DataObject) -> None:
    """Whoever it is said of, and in whatever person but the first, the question is asked."""
    assert asked(*opened(how, [question], data), data)


@given(HOW, SUBJECT, some(OBLIQUE, 1), WHICH, SUBJECT, st.sampled_from(ANY_VERB), SUBJECT, BE, some(QUIET), P,
       st.sampled_from(["no commas", "commas", "commas, no verb"]), st.booleans(), st.data())
def test_modifier(how: str, x: list[str], preposition: list[str], which: str, inner: list[str], verb: str, more: list[str],
                  k: str, aside: list[str], p: str, written: str, split: bool, data: st.DataObject) -> None:
    """What a relative clause says of the subject does not matter, with its commas or without."""
    start = [*preposition, which, *inner]
    relative = [start, [verb, *more]] if split else [[*start, verb, *more]]  # a comma of its own before its verb
    said = [*([] if written == "commas, no verb" else [k]), *aside, p]
    question = [x, *relative, said] if written != "no commas" else [[*x, *relative[0]], *relative[1:]]
    if written == "no commas":
        question[-1] = [*question[-1], *said]
    assert asked(*opened(how, question, data), data)


@given(WITH_CZY, whether() | VERBLESS, ANY_CLAUSES, ANY_CLAUSES, st.data())
def test_surroundings(how: str, question: list[str], before: Clauses, after: Clauses, data: st.DataObject) -> None:
    """What is said beside the question, in clauses of its own, does not matter."""
    whole, end = opened(how, [question], data)
    before = [] if how == "direct" else before
    assert asked([*before, *whole, *after], end, data)


@given(WITH_CZY, st.data(), ANYWHERE, st.booleans())
def test_undoing(how: str, data: st.DataObject, where: int, comma: bool) -> None:
    """Each alone takes the question away."""
    question = data.draw(whether(st.sampled_from(OTHERS)))
    head = [*data.draw(OPENINGS[how]), *data.draw(some(ASIDE))]
    at = where % (len(head) + 1)
    alone = [word for word in head if word not in TO_ME]  # what a third party says to the author is let through
    place = min(at, len(alone))
    broken = [[*head, data.draw(st.sampled_from(NOUN))], [*head[:at], data.draw(st.sampled_from(PAST)), *head[at:]],
              [*alone[:place], data.draw(st.sampled_from(NOT_PAST)) + data.draw(MAYBE), *alone[place:]],
              [*head[:at], "nie", *head[at:], data.draw(st.sampled_from(IMPERATIVE))]]
    spot = where % (len(question) + 1)
    of_else = [*question[:spot], data.draw(st.sampled_from([*OTHER_VERB, *FIRST, "jestem"])), *question[spot:]]
    for other, words in [*((other, question) for other in broken), (head, of_else)]:
        assert not asked([other, ["czy", *words]] if comma else [[*other, "czy", *words]], ".", data)


@given(some([*NOT_VERBS, *OBLIQUE]), some(INFINITIVE, 1), st.sampled_from(FIRST), some(ASIDE), whether(), st.data())
def test_not_knowing_is_asking(x: list[str], more: list[str], verb: str, aside: list[str], question: list[str],
                               data: st.DataObject) -> None:
    """"nie wiem czy ...": "nie" takes nothing away from the author's own wondering."""
    assert asked([[*x, "nie", verb, *more, *aside, "czy", *question]], ".", data)


@given(SUBJECT, BE, some(QUIET), P, st.lists(ANY_WORD.filter(lambda word: word != "czy"), max_size=4), st.booleans(),
       ANYWHERE, st.data())
def test_alternative(x: list[str], k: str, aside: list[str], p: str, t: list[str], comma: bool, where: int,
                     data: st.DataObject) -> None:
    """"kolega jest upośledzony czy tylko udaje": a question with its other answer."""
    first = [*x, k, *aside, p]

    def both(words: list[str]) -> Clauses:
        return [words, ["czy", *t]] if comma else [[*words, "czy", *t]]
    assert asked(both(first), ".", data)
    if not set(t) & {*COPULA, *THIRD, *PREDICATE, *ANSWERS}:  # nothing in it asks or answers on its own
        at = where % (len(first) + 1)
        foreign = data.draw(st.sampled_from([*ANY_VERB, "nie", *(f"{verb}|{NOUN[0]}" for verb in ANY_VERB)]))
        assert not asked(both([*first[:at], foreign, *first[at:]]), ".", data)


BESIDE = some([*NOT_VERBS, *OBLIQUE, *OURS], 4)


@given(BESIDE, some(QUIET), st.sampled_from(SECOND), some(QUIET), P, BESIDE, st.booleans(), ANYWHERE, st.data())
def test_plain(b: list[str], x: list[str], k: str, aside: list[str], p: str, t: list[str], early: bool, where: int,
               data: st.DataObject) -> None:
    """What stays between the two, in clauses of its own, leaves a plain question plain."""
    question = [*x, k, *aside, p]
    assert asked([b, question, t], ".", data)
    beside = b if early else t
    at = where % (len(beside) + 1)
    for foreign in ([data.draw(st.sampled_from([*PAST, *NOT_PAST])) + data.draw(MAYBE)], ["nie", data.draw(st.sampled_from(IMPERATIVE))]):
        broken = [*beside[:at], *foreign, *beside[at:]]
        assert not asked([broken, question, t] if early else [b, question, broken], ".", data)


@given(some(QUIET), st.sampled_from(OTHERS), some(QUIET), st.sampled_from(ADJECTIVE), st.sampled_from(NOUN), ANYWHERE, whether(st.sampled_from(OTHERS)),
       st.data())
def test_it_is_interesting_whether(x: list[str], be: str, aside: list[str], adjective: str, noun: str, where: int,
                                   question: list[str], data: st.DataObject) -> None:
    """"to jest ciekawe czy ..." names no third party; "hook jest ciekawy czy ..." does, known or not."""
    said = [*x, be, *aside, adjective]
    at = where % len(said)
    assert asked([[*said, "czy", *question]], ".", data)
    for party in (noun, UNKNOWN):
        assert not asked([[*said[:at], party, *said[at:], "czy", *question]], ".", data)


@given(some(QUIET), some(QUIET), st.sampled_from(ANY_VERB), st.sampled_from(NOUN), st.sampled_from(["part", "adv:pos", "interj"]), st.data())
def test_a_word_that_may_be_a_verb(a: list[str], b: list[str], verb: str, noun: str, light: str, data: st.DataObject) -> None:
    """It is taken for one, unless it may be a light word: "hook pyta", but "może jesteś"."""
    for foreign in (f"{verb}|{noun}", "nie", data.draw(st.sampled_from(OBLIQUE))):
        assert not asked([[*a, foreign, *b, "jesteś", "upośledzony"]], ".", data)
    assert asked([[*a, f"{verb}|{light}", *b, "jesteś", "upośledzony"]], ".", data)


@given(whether(st.sampled_from(OTHERS)) | VERBLESS, st.data())
def test_statement(said: list[str], data: st.DataObject) -> None:
    """Of anyone but the one spoken to, it is a statement until something asks."""
    assert not asked([said], ".", data)


@given(HOW, st.sampled_from(NAMING), SUBJECT, st.sampled_from([*([k] for k in OTHERS), []]), P, some([*NOT_VERBS, *OBLIQUE]),
       WHICH, some(NOT_VERBS), st.data())
def test_attribute(how: str, noun: str, x: list[str], k: list[str], p: str, rest: list[str], which: str,
                   between: list[str], data: st.DataObject) -> None:
    """What only tells which one is meant is not what is asked."""
    for question in ([[p, noun, *k, *rest]], [[*x, "prep:loc:nwok", p, *k, *rest]], [x, [which, *between, "jest", p], [*k, *rest]],
                     [[*x, which, *between, "jest", p, *(k or ["jest"]), *rest]]):
        assert not asked(*opened(how, question, data), data)


@given(HOW, SUBJECT, P, st.data())
def test_the_first_person_speaks_of_the_author(how: str, x: list[str], p: str, data: st.DataObject) -> None:
    assert not asked(*opened(how, [[*x, "jestem", p]], data), data)


BARE = st.tuples(BE, some(QUIET), P, st.booleans()).map(lambda t: [t[2], *t[1], t[0]] if t[3] else [t[0], *t[1], t[2]])


@given(st.sampled_from(sorted(ANSWERS)), some(NOT_VERBS), some(NOT_VERBS), some(OBLIQUE, 1), some(NOT_VERBS), some([*NOT_VERBS, *OBLIQUE]),
       st.booleans(), st.sampled_from([*QUOTES, ""]), st.booleans(), st.data())
def test_answer(v: str, a: list[str], b: list[str], on: list[str], c: list[str], after: list[str], first: bool, marks: str,
                many: bool, data: st.DataObject) -> None:
    """The question named is asked when the agent is to answer it, in any mood and order, and only then."""
    question = data.draw(whether() if marks else BARE)
    after = [*after, *(["prep:gen", "prep:loc:nwok"] if many else [])]  # what follows both may hold any number

    def asks_with(verb: str, more: list[str]) -> bool:
        beside = [*a, verb, *b, *more, *on, *c] if first else [*on, *a, *more, *b, verb]
        texts, reads = spelt([beside, after, question], data)
        one, tail, other = texts[0].split(", ", 2)
        named = f"{marks[0]}{other}{marks[1]}" if marks else other
        return reads.asks(f"{one} {named}, {tail}." if first else f"{named} -- {one} {tail}.")

    assert asks_with(v, [])
    if not marks and not first and set(question) & set(SECOND):
        return  # in a clause of its own it is plainly asked, whatever becomes of the answer
    assert not asks_with(v, ["nie"]) and not asks_with(v, [data.draw(st.sampled_from(ANY_VERB))])
    assert not asks_with(v, ["prep:gen", "prep:acc"])
    assert not asks_with(data.draw(st.sampled_from(sorted(NOT_ANSWERS))), [])
    assert not asks_with(f"{data.draw(st.sampled_from(IMPERATIVE))}|{data.draw(st.sampled_from(NOUN))}", [])


ENDING = {"jesteś": ["ś", "s", "eś"], "jesteście": ["ście", "scie", "eście"]}


@given(ANY_CLAUSES, ANYWHERE, st.sampled_from([*(tag for tag in ASIDE if not tag.startswith("subst")), "czy"]), st.sampled_from(SECOND),
       st.sampled_from([".", "?"]), st.booleans(), st.data())
def test_ending(s: Clauses, where: int, light: str, be: str, end: str, twins: bool, data: st.DataObject) -> None:
    """The verb written as an ending is the verb, also where a word is the same but for the mark."""
    (text,), reads = spelt([*put(s or [[]], where, light), [light]], data, twins=stripped(ENDING[be][0]) if twins else "")
    at = put([[f"{i}.{j}" for j, _ in enumerate(clause)] for i, clause in enumerate(s or [[]])], where, "here")
    i = next(k for k, clause in enumerate(at) if "here" in clause)
    clauses = [clause.split(" ") for clause in text.split(", ")][:-1]
    j = at[i].index("here")
    word = clauses[i][j]

    def written(with_verb: str) -> str:
        return ", ".join(" ".join([*c[:j], with_verb, *c[j + 1:]] if k == i else c) for k, c in enumerate(clauses)) + end
    assert reads.asks(f"{word}{ENDING[be][0]} upośledzony.")
    for ending in ENDING[be][:1] if twins else ENDING[be]:
        assert reads.asks(written(word + ending)) == reads.asks(written(f"{word} {be}"))
    assert reads.asks(written("by" + ENDING[be][0])) == reads.asks(written(UNKNOWN))  # "żebyś" waits for its verb


@given(WITH_CZY, SUBJECT, P, st.sampled_from(SECOND), st.data())
def test_the_ending_leaves_its_word(how: str, x: list[str], p: str, be: str, data: st.DataObject) -> None:
    """"czyś" is "czy" too: the question hangs on it."""
    whole, end = opened(how, [[*free(x), p]], data)
    (text,), reads = spelt([*whole, ["działa"]], data)
    assert "czy" in text and reads.asks(text.replace("czy", "czy" + ENDING[be][0], 1) + end)


@given(ANY_CLAUSES, ANYWHERE, st.sampled_from([*NOUN, *ADJECTIVE, *ANY_VERB]), st.sampled_from(SECOND), st.sampled_from([".", "?"]),
       st.data())
def test_no_ending(s: Clauses, where: int, host: str, be: str, end: str, data: st.DataObject) -> None:
    """On any other word it is none: the whole is a word like any the dictionary does not know, or, where it
    does know it, that word. An ending of the first person is not "jesteś" either."""
    ending = ENDING[be][0]
    (text,), reads = spelt([*put(s or [[]], where, "HERE"), [host, "part", "subst:sg:nom.acc:m3"]], data, twins=ending)
    sentence, words = text.rsplit(", ", 1)
    other, light, noun = words.split(" ")

    def asks_with(word: str) -> bool:
        return reads.asks(sentence.replace("HERE", word) + end)
    assert asks_with(light + ending) == asks_with(noun)  # its own word, a noun
    assert asks_with(f"{other}e{ending}") == asks_with(UNKNOWN)
    assert not reads.asks(f"{light}em upośledzony.") and not reads.asks(f"{other}e{ending} upośledzony.")


def write(clauses: Clauses, mark: bool) -> str:
    return ", ".join(" ".join(clause) for clause in clauses) + ("?" if mark else ".")


def sentences(*left_out: dict[str, list[str]] | list[str]) -> st.SearchStrategy[Clauses]:
    """Sentences of any words of ``words.py`` but those left out; the pair comes often, the rest evenly."""
    words = [word for word in WORDS if not any(word in kind for kind in left_out)]
    word = st.sampled_from([w for w in ("jesteś", "jest", "upośledzony") if w in words] or words) | st.sampled_from(words)
    return st.lists(st.lists(word, max_size=5), min_size=1, max_size=3)


def put(clauses: Clauses, where: int, word: str) -> Clauses:
    """``word`` put into one of its places."""
    places = [(i, j) for i, clause in enumerate(clauses) for j in range(len(clause) + 1)]
    i, j = places[where % len(places)]
    return [[*clause[:j], word, *clause[j:]] if i == k else clause for k, clause in enumerate(clauses)]


@given(sentences(), st.booleans(), sentences(), st.booleans(), st.sampled_from([" ", "\n"]))
def test_composition(a: Clauses, a_mark: bool, b: Clauses, b_mark: bool, space: str) -> None:
    first, second = write(a, a_mark), write(b, b_mark)
    assert asks(first + space + second) == (asks(first) or asks(second))


@given(sentences(["czy"], ANSWERS), ANYWHERE, st.sampled_from(sorted([*VERBS, *THIRD, *NEGATION, *PREPOSITIONS])))
def test_a_foreign_word(s: Clauses, where: int, word: str) -> None:
    assert not asks(write(put([sum(s, [])], where, word), False))


@given(sentences())
def test_the_mark_only_adds(s: Clauses) -> None:
    assert asks(write(s, True)) or not asks(write(s, False))
    assert asks(write(s, True)) == asks(write(s, False)[:-1] + "!?")


@given(sentences(), st.booleans())
def test_capitals_do_not_matter(s: Clauses, mark: bool) -> None:
    assert asks(write(s, mark).upper()) == asks(write(s, mark))


NAMED = st.tuples(st.permutations(["jesteś", "upośledzony"]), some(["już", "mordo", "szczerze", "może"])).map(
    lambda t: [t[0][0], *t[1], t[0][1]])


@given(sentences(ANSWERS), st.booleans(), ANYWHERE, NAMED, st.sampled_from(QUOTES), st.booleans())
def test_a_mention(s: Clauses, mark: bool, where: int, question: list[str], marks: str, inner: bool) -> None:
    quoted = f"{marks[0]}{' '.join(question)}{'?' if inner else ''}{marks[1]}"
    assert asks(write(put(s, where, quoted), mark)) == asks(write(s, mark))


@given(sentences(), st.booleans(), ANYWHERE, st.sampled_from(QUOTES),
       st.sampled_from(sorted(PREDICATE)) | st.sampled_from(sorted(WORDS)))
def test_one_word_in_quotes_is_only_that_word(s: Clauses, mark: bool, where: int, marks: str, word: str) -> None:
    assert asks(write(put(s, where, f"{marks[0]}{word}{marks[1]}"), mark)) == asks(write(put(s, where, word), mark))


def misspelt(form: str) -> st.SearchStrategy[str]:
    """``form`` after one or two steps of the edit distance."""
    letters = st.sampled_from("aeijnosty")

    def step(word: str) -> st.SearchStrategy[str]:
        at = st.integers(0, len(word) - 1)
        return st.one_of(at.map(lambda i: word[:i] + word[i + 1:]),
                         st.tuples(at, letters).map(lambda t: word[:t[0]] + t[1] + word[t[0] + 1:]),
                         st.tuples(at, letters).map(lambda t: word[:t[0]] + t[1] + word[t[0]:]),
                         at.map(lambda i: word[:i] + word[i + 1:i + 2] + word[i] + word[i + 2:]))
    return step(form) | step(form).flatmap(lambda once: step(once) if once else st.just(form))


TARGETS = {stripped(word): [word] for word in (*COPULA, *THIRD, *PREDICATE)} | {
    stripped(k + p): [k, p] for k in (*COPULA, *THIRD) for p in PREDICATE}


@given(st.sampled_from(sorted(TARGETS)).flatmap(misspelt) | st.text("jesteśupolędzny", min_size=1, max_size=9))
def test_writing(typed: str) -> None:
    """An unknown word is the question's if nothing in the dictionary is nearer."""
    words = reader()
    assert words is not None
    word = stripped(typed)
    if word in map(stripped, WORDS) or not word:
        return
    nearest = min(edits(target, word) for target in TARGETS)
    known = {form: words.dictionary.lookup(form) or 0 for form in WORDS}
    wanted = [reduce(or_, (known[form] for form in forms)) for target, forms in TARGETS.items() if edits(target, word) == nearest]
    if any(edits(stripped(form), word) < nearest for form in WORDS):
        wanted = [NOT_KNOWN]
    assert words.decoded(typed) in wanted


def test_an_answer_is_not_the_question() -> None:
    assert asks(QUESTION) and not asks(f"{MARK} {QUESTION}")


@given(st.text(st.characters(exclude_characters="\"„”`.!?…", exclude_categories=["Cs"]), max_size=30).filter(
    lambda text: MARK not in text), st.sampled_from(QUOTES))
def test_our_hooks_are_read_letter_by_letter(text: str, marks: str) -> None:
    assert asks(f"{text}. {QUESTION} {text}", by_a_hook=True)
    assert not asks(f"{text}. {marks[0]}{QUESTION}{marks[1]} {text}", by_a_hook=True)
    assert not asks(f"{text}. {QUESTION.lower()} {text}", by_a_hook=True)


DOC = Path(__file__).resolve().parents[1] / "docs" / "question.md"
INSTALLED = Path.home() / ".local" / "share" / "merdiformator" / INDEX.name


@pytest.mark.skipif(not INSTALLED.exists(), reason="merdiformator-setup was not run")
def test_the_sentences_of_the_specification() -> None:
    """What its tables say of each sentence, with the whole dictionary."""
    rows = re.findall(r"^\| (.+?) \| (?:true|false) \| (?:yes|no) \| \**(true|false)\** \|", DOC.read_text(), re.M)
    assert len(rows) > 10
    try:
        words = Reader(load(INSTALLED))
    except ValueError as error:  # made by other code than this checkout's
        pytest.skip(str(error))
    assert {text: words.asks(text) for text, _ in rows} == {text: says == "true" for text, says in rows}

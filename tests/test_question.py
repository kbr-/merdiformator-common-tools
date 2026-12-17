"""The properties of ``docs/question.md``, one test a row, on sentences made of the words of ``words.py``.

A sentence is a list of clauses, a clause a list of words. Together the rows settle ``asks``.
"""

from pathlib import Path
import re
import tempfile

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.dictionary import COPULA as COP, PREDICATE as PRED, build, edits, load, stripped
from merdiformator_tools.impairment import INDEX, MARK, asks, reader
from merdiformator_tools.question import QUESTION, Reader
from words import ANSWERS, COPULA, LINES, NEGATION, NEUTRAL, PREDICATE, PREPOSITIONS, REQUESTS, VERBS, WORDS

Clauses = list[list[str]]
FOREIGN: dict[str, list[str]] = VERBS | NEGATION | PREPOSITIONS | {"usuń": []}
SKIPPED = ["już", "mordo", "szczerze", "koledze", "mi", "może"]  # no clause hangs on these
QUOTES = ['""', "„”", '„"', "``"]


def write(clauses: Clauses, mark: bool) -> str:
    return ", ".join(" ".join(clause) for clause in clauses) + ("?" if mark else ".")


def has(clause: list[str], *kinds: dict[str, list[str]]) -> bool:
    return any(word in kind for word in clause for kind in kinds)


def sentences(*left_out: dict[str, list[str]] | list[str]) -> st.SearchStrategy[Clauses]:
    """Sentences of any words but those left out; the pair comes often, the rest evenly."""
    words = [word for word in WORDS if not any(word in kind for kind in left_out)]
    word = st.sampled_from([w for w in ("jesteś", "upośledzony", "ty") if w in words] or words) | st.sampled_from(words)
    return st.lists(st.lists(word, max_size=5), min_size=1, max_size=3)


def put(clauses: Clauses, where: int, word: str) -> tuple[Clauses, int, int]:
    """``word`` put into one of its places; with the clause and the place in it."""
    places = [(i, j) for i, clause in enumerate(clauses) for j in range(len(clause) + 1)]
    i, j = places[where % len(places)]
    return [[*clause[:j], word, *clause[j:]] if i == k else clause for k, clause in enumerate(clauses)], i, j


ANYWHERE = st.integers(0, 1000)
PAIRED = st.permutations(["jesteś", "upośledzony"]).flatmap(
    lambda two: st.lists(st.sampled_from(sorted(NEUTRAL)), max_size=2).map(lambda more: [two[0], *more, two[1]]))


@given(st.sampled_from(sorted(COPULA) + ["ty", "wy", "czyś", "tys"]), st.sampled_from(sorted(PREDICATE)), st.booleans(), st.booleans())
def test_base(subject: str, predicate: str, back: bool, mark: bool) -> None:
    two = [predicate, subject] if back else [subject, predicate]
    assert asks(write([two], mark)) == (mark or subject not in ("ty", "wy"))
    assert not asks(write([[subject], [predicate]], mark))  # not one clause
    assert not asks(write([["kods", predicate]], mark))  # an ending on a noun is none
    assert not asks(write([["byś", predicate]], mark))  # "gdybyś", "żebyś" need a verb of their own
    assert not asks(write([[subject]], mark)) and not asks(write([[predicate]], mark))


@given(sentences(), st.booleans(), sentences(), st.booleans(), st.sampled_from([" ", "\n"]))
def test_composition(a: Clauses, a_mark: bool, b: Clauses, b_mark: bool, space: str) -> None:
    first, second = write(a, a_mark), write(b, b_mark)
    assert asks(first + space + second) == (asks(first) or asks(second))


@given(sentences(["czy"], PREPOSITIONS, ANSWERS), st.booleans(), st.data())
def test_order(s: Clauses, mark: bool, data: st.DataObject) -> None:
    other = [data.draw(st.permutations(clause)) for clause in s]
    assert asks(write(s, mark)) == asks(write(other, mark))


@given(sentences(["czy"]), st.booleans(), ANYWHERE, st.sampled_from(sorted(NEUTRAL) + ["merdiformator"]))
def test_a_neutral_word(s: Clauses, mark: bool, where: int, word: str) -> None:
    more, i, j = put(s, where, word)
    if not (j and s[i][j - 1] in PREPOSITIONS):
        assert asks(write(more, mark)) == asks(write(s, mark))


@given(sentences(["czy"], ANSWERS), ANYWHERE, st.sampled_from(sorted(FOREIGN)))
def test_a_foreign_word_without_the_mark(s: Clauses, where: int, word: str) -> None:
    assert not asks(write(put(s, where, word)[0], False))


@given(sentences(ANSWERS), ANYWHERE, st.sampled_from(sorted(FOREIGN)))
def test_a_foreign_word_with_the_mark(s: Clauses, where: int, word: str) -> None:
    more, i, j = put(s, where, word)
    before_predicate = word in PREPOSITIONS and j < len(s[i]) and s[i][j] in PREDICATE
    if has(s[i], COPULA) and not before_predicate and not (j and s[i][j - 1] in PREPOSITIONS):
        assert asks(write(more, True)) == asks(write(s, True))


@given(st.lists(st.sampled_from(sorted(set(WORDS) - set(NEGATION))), max_size=3), st.sampled_from(sorted(REQUESTS)),
       st.lists(st.sampled_from(SKIPPED), max_size=2), PAIRED, st.booleans(), st.sampled_from([" ", ", "]))
def test_a_request(before: list[str], request: str, told: list[str], asked: list[str], negated: bool, comma: str) -> None:
    head = " ".join([*before, request, *told])
    question = " ".join(["czy", *(["nie"] if negated else []), *asked])
    assert asks(f"{head}{comma}{question}.") and asks(f"{head}{comma}{question}, od kod nie działa.")
    if not set(before) & set(ANSWERS):
        assert not asks(f"{head} nie{comma}{question}.") and not asks(f"{head} pytanie{comma}{question}.")
        assert not asks(f"{head} pani{comma}{question}.")  # a dative, but a nominative too
        assert not asks(f"{head}{comma}{question} działa.")


@given(sentences(ANSWERS, PREDICATE), ANYWHERE, st.sampled_from(sorted(PREPOSITIONS)), st.sampled_from(sorted(PREDICATE)))
def test_a_governed_predicate(s: Clauses, where: int, preposition: str, predicate: str) -> None:
    more, i, j = put(s, where, predicate)
    more[i].insert(j, preposition)
    assert not asks(write(more, True))


@given(sentences(COPULA, ANSWERS), st.sampled_from(sorted(VERBS)))
def test_no_copula(s: Clauses, verb: str) -> None:
    assert not asks(write(s, False))
    assert not asks(write([[*clause, verb] for clause in s], True))


@given(sentences())
def test_the_mark_only_adds(s: Clauses) -> None:
    assert asks(write(s, True)) or not asks(write(s, False))
    assert asks(write(s, True)) == asks(write(s, False)[:-1] + "!?")


@given(sentences(), st.booleans())
def test_capitals_do_not_matter(s: Clauses, mark: bool) -> None:
    assert asks(write(s, mark).upper()) == asks(write(s, mark))


@given(sentences(ANSWERS), st.booleans(), ANYWHERE, PAIRED, st.sampled_from(QUOTES), st.booleans())
def test_a_mention(s: Clauses, mark: bool, where: int, asked: list[str], marks: str, inner: bool) -> None:
    quoted = f"{marks[0]}{' '.join(asked)}{'?' if inner else ''}{marks[1]}"
    assert asks(write(put(s, where, quoted)[0], mark)) == asks(write(s, mark))


@given(sentences(), st.booleans(), ANYWHERE, st.sampled_from(QUOTES), st.sampled_from(sorted(WORDS)))
def test_one_word_in_quotes_is_only_that_word(s: Clauses, mark: bool, where: int, marks: str, word: str) -> None:
    assert asks(write(put(s, where, f"{marks[0]}{word}{marks[1]}")[0], mark)) == asks(write(put(s, where, word)[0], mark))


ASIDE = st.lists(st.sampled_from(sorted(NEUTRAL) + ["pytanie"]), max_size=2)


@given(ASIDE, st.sampled_from(sorted(ANSWERS)), ASIDE, st.booleans(), PAIRED, st.sampled_from([*QUOTES, "  "]), ASIDE)
def test_a_request_to_answer(a: list[str], answer: str, b: list[str], on: bool, asked: list[str], marks: str, c: list[str]) -> None:
    question = f"{marks[0]}{' '.join(asked)}{marks[1]}"
    before = [*a, answer, *(["na", "pytanie"] if on else []), *b]
    assert asks(" ".join([*before, question, *c]))
    assert not asks(" ".join(["nie", *before, question, *c]))
    assert not asks(" ".join([*before, question, *c, "działa"]))
    assert not asks(" ".join([*before, "od", "kod", "od", "kod", question, *c]))
    assert not any(asks(" ".join([*a, other, *b, question, *c])) for other in ("usuń", "powiedz"))
    if marks.strip():  # unquoted, after words that may be nouns, it is simply said
        others = ("popraw", "odpowiedź", "ODPOWIEDŹ")
        assert not any(asks(" ".join([*a, other, *b, question, *c])) for other in others)


def misspelt(form: str) -> st.SearchStrategy[str]:
    """``form`` after one or two steps of the edit distance."""
    letters = st.sampled_from("aeijnosty")

    def step(word: str) -> st.SearchStrategy[str]:
        at = st.integers(0, len(word) - 1)
        return st.one_of(at.map(lambda i: word[:i] + word[i + 1:]),
                         st.tuples(at, letters).map(lambda t: word[:t[0]] + t[1] + word[t[0] + 1:]),
                         st.tuples(at, letters).map(lambda t: word[:t[0]] + t[1] + word[t[0]:]),
                         at.map(lambda i: word[:i] + word[i + 1:i + 2] + word[i] + word[i + 2:]))
    return step(form) | step(form).flatmap(step)


TARGETS = {**{stripped(f): COP for f in COPULA}, **{stripped(f): PRED for f in PREDICATE},
           **{stripped(a + b): COP | PRED for a in COPULA for b in PREDICATE}}


@given(st.sampled_from(sorted(TARGETS)).flatmap(misspelt) | st.text("jesteśupolędzny", min_size=1, max_size=9))
def test_writing(typed: str) -> None:
    """An unknown word is the question's if nothing in the dictionary is nearer."""
    words = reader()
    assert words is not None
    word = stripped(typed)
    if word in map(stripped, WORDS) or word.endswith("s") and word[:-1] in ("czy", "ty", "wy", "mi", "nie", "juz", "na", "moze", "szczerze") \
            or word.endswith("scie") and len(word) < 13:
        return
    nearest = min(edits(stripped(form), word) for form in WORDS)
    wanted = {says for form, says in TARGETS.items() if edits(form, word) <= nearest and
              edits(form, word) == min(edits(target, word) for target in TARGETS)}
    assert words.decoded(typed) in (wanted or {0})


def test_an_answer_is_not_the_question() -> None:
    assert asks(QUESTION) and not asks(f"{MARK} {QUESTION}")


@given(st.text(st.characters(exclude_characters="\"„”`.!?…", exclude_categories=["Cs"]), max_size=30), st.sampled_from(QUOTES))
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
    words = Reader(load(INSTALLED))
    assert {text: words.asks(text) for text, _ in rows} == {text: says == "true" for text, says in rows}


# Words that no code can know: spelt at random, each with readings drawn from PoliMorf's tags. What a
# property says of them it says of every word with such readings.

NOUN = ["subst:sg:nom.acc:m3", "subst:sg:gen:f", "subst:pl:inst:n", "ger:sg:nom.acc:n:imperf:aff", "subst:sg:dat.nom:f"]
ADJECTIVE = ["adj:sg:nom.voc:m1.m2.m3:pos", "adj:pl:nom.voc:m1:pos", "adj:sg:acc.inst:f:com", "adjc"]
FIRST = [f"fin:{number}:pri:{aspect}" for number in ("sg", "pl") for aspect in ("imperf", "perf")]
INFINITIVE = ["inf:imperf", "inf:perf"]
IMPERATIVE = ["impt:sg:sec:perf", "impt:pl:sec:imperf", "impt:pl:pri:perf"]
OTHER_VERB = ["fin:sg:ter:imperf", "fin:pl:sec:perf", "praet:sg:m1.m2.m3:pri:perf", "praet:pl:m1:ter:imperf", "imps:perf",
              "cond:sg:f:pri:imperf", "bedzie:sg:pri:imperf", "winien:sg:f:ter:imperf"]
ASIDE_TAGS = ["part", "adv:pos", "adv:com", "interj", "ppron12:sg:dat:m1.f:sec:akc", "ppron3:sg:gen:m1:ter:akc:npraep",
              "subst:sg:voc:m1", "subst:pl:dat:f", "subst:sg:dat.loc:m1"]
OBLIQUE = ["prep:gen", "prep:loc:nwok", "prep:acc"]
OTHER = ["conj", "comp", "prep:nom", "num:pl:nom:m1:rec", "pcon:imperf", "pred"]
TAGS = [*NOUN, *ADJECTIVE, *FIRST, *INFINITIVE, *IMPERATIVE, *OTHER_VERB, *ASIDE_TAGS, *OBLIQUE, *OTHER]
FIXED = ["jesteś", "upośledzony", "nie", "czy", "ty", "odpowiedz"]  # the words the specification names

Spoken = list[list[str]]  # clauses of words, a word being one of ``FIXED`` or its tags joined by "|"


def spelt(clauses: Spoken, spellings: st.DataObject, texts: int = 1) -> tuple[list[str], Reader]:
    """The clauses in ``texts`` spellings, each word with a new one in each, and a reader that knows them all."""
    taken = {stripped(word) for word in WORDS}
    lines = list(LINES)

    def spell(word: str) -> str:
        if word in FIXED:
            return word
        new = spellings.draw(st.text("bcghkmąęłóż", min_size=4, max_size=9).filter(lambda w: stripped(w) not in taken))
        taken.add(stripped(new))
        lines.extend(f"{new}\tlemma{len(taken)}\t{tag}\t\t\n" for tag in word.split("|"))
        return new

    written = [", ".join(" ".join(spell(word) for word in clause) for clause in clauses) for _ in range(texts)]
    with tempfile.TemporaryDirectory() as directory:
        file = Path(directory) / "index"
        file.write_bytes(build(lines))
        return written, Reader(load(file))


def some(tags: list[str], most: int = 2) -> st.SearchStrategy[list[str]]:
    return st.lists(st.sampled_from(tags), max_size=most)


ANY_WORD = st.sampled_from(["jesteś", "upośledzony", *FIXED]) | st.lists(st.sampled_from(TAGS), min_size=1, max_size=2).map("|".join)
ANY_CLAUSES = st.lists(st.lists(ANY_WORD, max_size=5), max_size=3)
NOT_VERBS = [*NOUN, *ADJECTIVE, *ASIDE_TAGS, *OTHER]
ASKED = st.tuples(st.permutations(["jesteś", "upośledzony"]), some(NOT_VERBS), some(NOT_VERBS), some(NOT_VERBS)).map(
    lambda t: [*t[1], t[0][0], *t[2], t[0][1], *t[3]])
REQUEST = st.tuples(some([*NOT_VERBS, *OTHER_VERB, *OBLIQUE]), st.sampled_from(IMPERATIVE)).map(lambda t: [*t[0], t[1]])
WONDERING = st.one_of(  # a verb of the first person, and the clause after "czy" on it, on an infinitive or an adjective
    st.tuples(some([*NOT_VERBS, *INFINITIVE]), st.sampled_from(FIRST)).map(lambda t: [*t[0], t[1]]),
    st.tuples(some(NOT_VERBS), st.sampled_from(FIRST), some(NOT_VERBS), st.sampled_from([*INFINITIVE, *ADJECTIVE])).map(
        lambda t: [*t[0], t[1], *t[2], t[3]]))
MARKS = st.sampled_from([".", "?"])


@given(ANY_CLAUSES, MARKS, st.data())
def test_only_the_readings_of_a_word_matter(s: Spoken, end: str, data: st.DataObject) -> None:
    """The same sentence in other words with the same readings is the same question, or none."""
    (one, other), reads = spelt(s, data, texts=2)
    assert reads.asks(one + end) == reads.asks(other + end)


@given(ANY_CLAUSES, st.sampled_from(["request", "wondering"]), st.data(), some(ASIDE_TAGS), ASKED, ANY_CLAUSES, st.booleans())
def test_an_embedded_question_is_asked(before: Spoken, kind: str, data: st.DataObject, aside: list[str], asked: list[str],
                                       after: Spoken, comma: bool) -> None:
    """Whoever is told to settle it, or says they want to know, asks it, whatever else is said around."""
    head = [*data.draw(REQUEST if kind == "request" else WONDERING), *aside]
    question = ["czy", *asked]
    if kind == "request":
        before = [[word for word in clause if word != "nie"] for clause in before]
    whole = [*before, *([head, question] if comma else [[*head, *question]]), *after]
    (text,), reads = spelt(whole, data)
    assert reads.asks(text)


@given(st.booleans(), st.data(), some(ASIDE_TAGS), ASKED, st.booleans(), ANYWHERE)
def test_what_undoes_an_embedded_question(request: bool, data: st.DataObject, aside: list[str], asked: list[str],
                                          comma: bool, where: int) -> None:
    """Each alone: "nie" before it, the question hung on a noun, a verb of anyone else beside the first person, no
    first person at all, or a verb or a preposition in the question itself."""
    head = [*data.draw(REQUEST if request else WONDERING), *aside]
    at = where % (len(head) + 1)
    broken = [[*head[:at], "nie", *head[at:]], [*head, data.draw(st.sampled_from(NOUN))]]
    if not request:
        broken.append([*head[:at], data.draw(st.sampled_from(OTHER_VERB)), *head[at:]])
        broken.append([data.draw(st.sampled_from(OTHER_VERB)) if word in FIRST else word for word in head])
        if any(word in INFINITIVE for word in head):
            broken.append([word for word in head if word not in FIRST])  # nobody is said to want it
    place = where % (len(asked) + 1)
    about_else = [*asked[:place], data.draw(st.sampled_from([*OTHER_VERB, *FIRST, *OBLIQUE])), *asked[place:]]
    for other, question in [*((other, asked) for other in broken), (head, about_else)]:
        (text,), reads = spelt([other, ["czy", *question]] if comma else [[*other, "czy", *question]], data)
        assert not reads.asks(text)

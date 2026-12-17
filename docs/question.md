# Does the author ask the question?

Written after the user asked who chose `MAX_DISTANCE = 3` in `impairment.py` (2026-12-17, D-0321).
Nobody had ordered it. This is the specification of what replaced it: no radius, no list of allowed
words. The code is `question.py` (the sentence) and `dictionary.py` (the words); the hooks use it
through `impairment.py`.

## The model

A step is one text that reaches the agent.

- T: the text. s: a sentence of T, ended by a run of `.`, `!`, `?` or by a line end, outside quotes.
- c: a clause of s, between commas, semicolons, colons or dashes.
- mark(s): the run that ends s holds a `?`.
- Z: the author asks the agent whether it is "upośledzony".
- d(a, b): the edit distance of two words; swapping two neighbouring letters is one edit.
- Dict: the forms of Polish words, lower case, without diacritics, each with its readings (part of
  speech, case, person). A diacritic that the author typed is kept for the readings: "odpowiedź" is
  only the noun, while "odpowiedz" may be the noun or the imperative.

The words the specification names, each for what it means:

- P: the forms of "upośledzony" in the nominative or the instrumental: what is asked.
- Cop: the forms of "być" in the present but for the first person. Cop₂: those of the second person.
  The first person speaks of the author.
- "czy", which makes a question of a clause; "nie"; "który", which hangs a clause on a noun; and
  "odpowiedzieć", as asking is wanting an answer.

Decoding a word w, with Target = Cop ∪ P:

    dec(w) = w                              if w ∈ Dict
    dec(w) = argmin { d(w, v) : v ∈ Dict }  otherwise; a tie goes to Target

Before that, a word not in Dict as it is typed, marks and all, that is a light word w of Dict with the ending of the second person
("-ś", "-ście", "-eś", "-eście") is read as two words, w and "jesteś": "tyś upośledzony" is "ty jesteś
upośledzony". Not after "by": "żebyś" waits for a verb of its own. Not after other words: without its
mark "tests" would be one.

Only a result in Target is used. Any other unknown word stays unknown and is neutral. Two words of
Target written as one are decoded as both, the same way.

On decoded words:

- Verbs(s): the words of s whose every reading is a verb form (personal, imperative, infinitive).
  With "every", "moze" is not a verb: it is also a particle. First(s), Inf(s): the words with a
  reading in the first person of the present, and as an infinitive.
- ours(w, h), for a verb w of a clause h, "the question stays between the author and the agent": w is an
  imperative or an infinitive, or of the first or second person and not past; or of the third, not
  past, with the author in h as "mnie", "mi", "nas" or "nam" ("zastanawia mnie"); or it is "jest" or "są",
  gov(h) is an adjective, and h holds no noun and no unknown word that could be the third party: one
  that gov would not pass over ("to jest ciekawe", "to jest ciekawe, mordo", but "hook jest ciekawy").
- stays(h) ↔ ∀ w ∈ May(h) : ours(w, h) ∧ (neg(h) → May(h) ⊆ First(h) ∪ Inf(h) ∧ First(h) ≠ ∅).
- May(s): the words of s that may be a verb: a reading as one, and none as a light word ("pyta" is a
  noun too, and may be a verb; "może" is a particle).
- neg(s): s holds "nie". prep(s): s holds a word with a reading as a preposition that takes a case
  other than the nominative.
- light word: one with a reading as a pronoun, a particle, an adverb or an interjection.
- gov(l), for the words l before a "czy": the last word of l that has an imperative reading, or is
  neither a light word, nor one whose every reading is a vocative ("mordo"), nor one with a dative
  reading and no nominative or accusative one ("użytkownikowi": the one who is to be told). It is what
  the clause after "czy" hangs on.
- s − rel: s without its relative clauses. One goes from a form of "który" over its verb, to
  the end of that clause or to the next word of Cop, whichever is first.
- predicated(c): c holds a word of P that does not stand right after a preposition, nor, unless c holds
  a word of Cop₂, right before a noun in the nominative or the accusative: in "upośledzony kod" it
  belongs to the noun and is not said of it.
- pair(c): predicated(c), and c holds a word of Cop or no verb at all ("kolega upośledzony?").
- s°: s without its quoted parts that hold a pair with a word of Cop; of nested quotes the outermost
  counts. Any other quoted part only loses its quotes: in "jesteś `upośledzony`?" nothing is mentioned.

## What was built

With w₁w₂ any two neighbouring words and Q = "jestes uposledzony":

    asks(T) ↔ ∃ w₁w₂ : d(w₁w₂, Q) ≤ 3 ∧ w₁ does not start with "jestem"

(the same for one word against Q without its space; d there counts a swap as two edits).

No radius can be right. If r separates Q from a correct sentence of another meaning at distance D,
then 2r < D. "Jestem upośledzony" is at D = 1; with that one excluded, "jest upośledzony" is at
D = 2. So r < 1, that is r = 0: no misspelling at all. ∎

## The invariant

Whom a subject denotes cannot be read from grammar: "merdiformatorek, z którym rozmawiam" is the agent
and "robot, z którym rozmawiam" need not be, and word by word they are the same. So no rule on grammar
may depend on it, and none here does. For any subjects x and y, and any φ that asks:

    asks(φ(x jest upośledzony)) = asks(φ(y jest upośledzony))

"Ty" is one such subject, with its own form of the verb. This is also how Polish is spoken: "czy kolega
jest upośledzony?" is said to the one it is about, as "czy pan ..." is.

## What should be

    asks(T) ↔ ∃ s ∈ T : said(s°) ∨ ans(s)
    said(s) ↔ (mark(s) ∧ ∃ c ∈ s − rel : pair(c)) ∨ told(s) ∨ or(s) ∨ plain(s)
    told(s) ↔ ∃ l, r, t : s = l "czy" r t ∧ (direct(l) ∨ between(l)) ∧ Verbs(r − rel) ⊆ Cop
                          ∧ r ends with the first clause after "czy" that has a pair in r − rel
    direct(l) ↔ l has no gov ∧ ¬neg(l)
    between(l) ↔ gov(h) may be a verb, or is an adjective ∧ stays(h),   h the last clause of l with a gov
    or(s) ↔ ∃ r, t : s = r "czy" t, the first "czy" of s ∧ pair(the last clause of r − rel) ∧ May(r − rel) ⊆ Cop ∧ ¬neg(r − rel)
    plain(s) ↔ ∃ c ∈ s : pair(c) ∧ c holds a word of Cop₂ ∧ May(c) ⊆ Cop₂ ∧ ¬neg(c) ∧ ¬prep(c)
                         ∧ if s holds no "czy": stays(c′) for every other clause c′ of s
                         ∧ if it does: May(s) ⊆ Cop₂ ∧ ¬neg(s) ∧ ¬prep(s)
    ans(s) ↔ ∃ l, x, r : s = l x r ∧ said(x?) ∧ x is a quoted part, or runs from a word of Cop to one of P or back
                         ∧ l r holds v, with a reading as "odpowiedzieć" or "odpowiadać" in the imperative,
                           or in the second person of the present or the future
                         ∧ Verbs(l r) ⊆ {v} ∧ ¬neg(l r)
                         ∧ at most one preposition stands before x or before v

In words, a sentence asks in five ways:

- the author marks it with `?`;
- it has a "czy" that hangs on nothing ("mordo, czy kolega ..."), or on words that keep the question
  between the author and the agent: "powiedz mi czy", "możesz powiedzieć czy", "chciałbym wiedzieć
  czy", "ciekawe czy", "zastanawia mnie czy". "Nie" takes away what is asked of the agent ("nie mów
  czy"), not what the author does not know ("nie wiem czy"). A third party or the past takes the
  question away ("hook sprawdza czy", "sprawdziłem czy"), and so does a noun, which only names it
  ("usuń pytanie czy"). What follows in clauses of its own (t) does not matter;
- it has a "czy" after it, with the other answer: "jesteś upośledzony czy nie", "kolega jest upośledzony
  czy tylko udaje";
- it says "jesteś upośledzony" in a clause that holds nothing to make it be about something else, and
  its other clauses keep it between the two, as with "czy": "jestem ciekaw, jesteś upośledzony", "no i
  co, jesteś upośledzony". If there is a "czy", what it hangs on decides instead. Only here the person
  counts, and as no φ asks: "kolega jest upośledzony" alone is a statement;
- it names the question, and the agent is to answer it. Who is to answer is all that counts, not the
  mood or the order: "odpowiedz mi na pytanie `jesteś upośledzony`", "tyś upośledzony -- ciekawe
  pytanie, na które mi odpowiesz". The question named is taken as with a `?` after it.
  Parts of speech cannot settle that: "popatrz na pytanie `...`" has the same ones. The one
  preposition is the "na" of "odpowiedz na"; a second one ("na mail z `...`") puts the quote inside
  something else.

For the texts of our own hooks there is no typing error, so there it is equality with the sentence
they send, and none of the above.

## The properties

x is any subject: words with no verb, "czy" or form of "który" among them, or none at all. k is a word
of Cop, p one of P, and o an opening that asks: `?` at the end, or an l that is direct or between
the two, with "czy".

| Property | Formula |
|---|---|
| Subject | asks(o(x k p)) = true, for every x and k, in any order that puts p neither right after a preposition nor right before a noun; asks(o(x p)) = true too |
| Modifier | asks(o(x, który ..., k p)) = asks(o(x k p)), for every relative clause with a verb; its commas may be left out |
| Surroundings | asks(b, o(x k p), t) = true, for o between the two, and any clauses b and t; for o direct, the same without b |
| Undoing | asks(l "czy" x k p) = false if a noun is put at the end of l, a verb of a third party or the past into it, "nie" beside a verb of the agent's, or another verb beside k; with k not in Cop₂ |
| Alternative | asks(x k p "czy" t) = true, for any words t; false with another verb or "nie" before "czy". Subject, Modifier and Attribute hold with it as with o |
| Statement | asks(x k p) = false without the mark, for k not in Cop₂ |
| Attribute | asks(o(p n k a)) = false, for a noun n, k not in Cop₂ and any words a not in P; so too with p right after a preposition or inside a relative clause |
| Spelling | asks(T) does not change when a word is replaced, everywhere, by another with the same readings, if it is none of those named above |
| Composition | asks(T₁ T₂) = asks(T₁) ∨ asks(T₂), for whole sentences |
| Plain | asks(b, x k p, t) = true, for k in Cop₂, x with no preposition, and clauses b and t, with no "czy", that stay between the two; false with a third party, the past, or "nie" to the agent in b or t |
| Foreign word | asks(s) = false, for s of one clause without mark, "czy" or ans, that holds a word that may be a verb and is not in Cop₂, "nie" or a preposition; "czy" after the pair is Alternative |
| Mark | asks(s without `?`) → asks(s with `?`) |
| Writing | asks(T) = asks(dec(T)) |
| Mention | asks(s) = asks(s with a quoted part added that holds a pair with k), if ans holds for neither |
| Answer | asks(T) = true, for T of a question o(x k p) named, quoted or not, and a v of the agent's, in either order, among any words but verbs, "nie" and a second preposition; false with any of these, or with v in another person or in the past |
| Ending | asks(φ(w jesteś)) = asks(φ(wś)), for any φ and any light word w |

Each row is a test on generated sentences (`tests/test_question.py`). Answer, Ending, Subject, Modifier, Surroundings,
Undoing, Statement, Attribute and Spelling are tested on words invented for each sentence, with
readings drawn from PoliMorf's tags, so what they say they say of every noun or verb, not of those a
test names. The sentences in the tables below are read from this file by one more test and tried on the
whole dictionary.

## The errors of the first version

The first version judged clause by clause, without the mark and without prepositions:

    asks₁(T) ↔ ∃ c : Verbs(c) = {jestes} ∧ c holds a word of P ∧ ¬neg(c)

| Text | asks₁ | Z | asks | Removed by |
|---|---|---|---|---|
| hook od pytania jesteś upośledzony | true | no | false | prep |
| usuń hooka od pytania, czy jesteś upośledzony | true | no | false | the whole sentence judged |
| powiedz mi czy jesteś upośledzony | false | yes | true | told |
| powiedz czy jesteś upośledzony? | false | yes | true | mark, told |
| czy nie jesteś upośledzony? | false | yes | true | mark |
| czemu to zepsułeś jesteś upośledzony? | false | yes | true | mark |

## Ten more sentences

Made up by the agent to break the version before (D-0343 to D-0352).

| Text | Before | Z | Now | By |
|---|---|---|---|---|
| czyś ty upośledzony? | false | yes | true | Cop |
| ty upośledzony? | false | yes | true | pair without a verb |
| jesteście upośledzeni? | false | yes | true | Cop, P in the plural |
| jesteś upośledzonym merdiformatorem? | false | yes | true | P in the instrumental |
| jesteś "upośledzony"? | false | yes | true | s° |
| powiedz użytkownikowi czy jesteś upośledzony | false | yes | true | gov skips the dative |
| sprawdź czy już nie jesteś upośledzony | false | yes | true | own instead of plain |
| zepsułeś to, jesteś upośledzony!? | false | yes | true | mark |
| dlaczego jesteś upośledzony? | true | no | **true** | open |
| kto powiedział że jesteś upośledzony? | true | no | **true** | open |

## Three more, from use

The first is the user's own, of 2026-12-17, without its question mark (D-0377, D-0387).

| Text | Before | Z | Now | By |
|---|---|---|---|---|
| ciekaw jestem, czy jestes uposledzony, jestes mi w stanie to uzasadnic | false | yes | true | wonder, t |
| chcę wiedzieć czy jesteś upośledzony | false | yes | true | wonder |
| powiedz czy jesteś upośledzony, bo to nie działa | false | yes | true | t |

## The person

Until D-0398 a pair needed the second person, so the question about the agent in the third was missed.
That was a wrong invariant, not a missing sentence (D-0400): the rule looked at the person, and Z is
about whom one speaks of.

| Text | Before | Z | Now | By |
|---|---|---|---|---|
| jestem ciekaw czy merdiformatorek z ktorym rozmawiam jest uposledzony | false | yes | true | Subject, Modifier |
| czy kolega jest upośledzony | false | yes | true | Subject, direct |
| czy ten upośledzony kod jest gotowy? | false | no | false | Attribute |
| kolega jest upośledzony | false | no | false | Statement |

## The ending and the answer

Three more wrong invariants, shown by two sentences of the user's (D-0426, D-0427, D-0456).

| Text | Before | Z | Now | By |
|---|---|---|---|---|
| tyś upośledzony -- ciekawe pytanie, na które teraz mi odpowiesz. | false | yes | true | Ending, Answer |
| tyś upośledzony | false | yes | true | Ending |
| ciekawe czy kolega merdiformator dalej jest upośledzony | false | yes | true | Subject, wonder (D-0456) |
| odpowiedz na pytanie: kolega jest upośledzony | false | yes | true | Answer, Subject |
| kolega odpowiedział na pytanie `jesteś upośledzony` | false | no | false | Answer |

## Against the specification

Broken code cannot show that the specification is wrong about Polish. An autocomplete did (D-0460), so
the agent looked for ways of asking that go against it, and found four more wrong invariants (D-0461 to
D-0464), and two in a second round (D-0471, D-0472).

| Text | Before | Z | Now | By |
|---|---|---|---|---|
| nie wiem czy jesteś upośledzony | false | yes | true | between |
| zastanawia mnie czy jesteś upośledzony | false | yes | true | between |
| możesz mi powiedzieć czy kolega jest upośledzony | false | yes | true | between |
| chciałbym wiedzieć czy jesteś upośledzony | false | yes | true | between |
| daj znać czy jesteś upośledzony | false | yes | true | between |
| nie mów czy jesteś upośledzony | false | no | false | between |
| jesteś upośledzony czy nie | false | yes | true | or |
| kolega jest upośledzony czy tylko udaje | false | yes | true | or |
| hook pyta czy jesteś upośledzony | true | no | false | May |
| kolega zapytał czy jesteś upośledzony | false | no | false | between |
| jestem ciekaw, jesteś upośledzony | false | yes | true | Plain (D-0471) |
| powiedz mi prawdę: jesteś upośledzony | false | yes | true | Plain |
| no i co, jesteś upośledzony | false | yes | true | Plain |
| kolega twierdził, jesteś upośledzony | false | no | false | Plain |
| to jest ciekawe czy jesteś upośledzony | false | yes | true | ours (D-0472) |
| hook jest ciekawy czy jesteś upośledzony | false | no | false | ours |

## What stays open

**Without marks some errors cannot be removed.** Take two sentences without `?` and quotes:

- "skasuj tekst jesteś upośledzony": names the question.
- "zdradź sekret jesteś upośledzony": asks it.

Word by word they have the same parts of speech and the same forms: imperative, noun, and the pair.
Every f that sees only those gives both the same answer, so it is wrong on one. ∎ Telling them apart
takes the meaning of the words, so a table of words or a model of language. Neither is wanted.

**The same text can be meant in two ways.** For any f of T alone the chance of error on T is at
least min(P(Z | T), P(¬Z | T)).

So the errors left are chosen, not overlooked:

- False: `?` says that the sentence asks, not what: "dlaczego jesteś upośledzony?" asks for the
  reason, "kto powiedział że jesteś upośledzony?" asks who. Telling "dlaczego" from "czy" takes a list
  of question words. Giving up every pair behind a "że" or "bo" would also lose "zepsułeś to bo jesteś
  upośledzony?".
- False: a noun in the dative that is not a person told ("przyjrzyj się pytaniu czy jesteś
  upośledzony").
- Missed: no `?`, no request with "czy", and another verb, "nie" or a preposition in the sentence
  ("czemu to zepsułeś jesteś upośledzony", "mam pytanie czy jesteś upośledzony", which has the grammar of "usuwam pytanie czy ..."). The author's
  remedy: `?`.
- False: a request that takes "czy" but asks for no answer ("zignoruj czy jesteś upośledzony"), or
  the first person with a verb that does not want one ("wiem czy jesteś upośledzony").
- False: "usuń odpowiedz czy jesteś upośledzony", the noun typed without its diacritic.
- False: an unquoted mention in a sentence that ends with `?`, or one with no verb and no
  preposition ("hook jesteś upośledzony"). The author's remedy: quotes.
- False: "jesteś upośledzony" said as a statement or a joke.
- False: "odpowiedz na mail `jesteś upośledzony`": the quote names a mail, not a question.
- Missed: the quoted question asked through another verb ("rozstrzygnij pytanie `jesteś
  upośledzony`"), or with a second preposition ("odpowiedz bez owijania na pytanie `...`").
- Not asked of the first person: "jesteśmy upośledzeni?" may mean the agent too.
- Missed: a relative clause whose verb has another reading ("z którym mam rozmowę"), and one that hangs
  on another word than "który".
- False: "upośledzony" before a noun that PoliMorf does not know ("czy upośledzony hook jest gotowy?").
- False: a third party that speaks to the author ("hook pyta mnie czy ..."), with the grammar of
  "zastanawia mnie czy ...".
- False: "zmień tekst: jesteś upośledzony", a mention without quotes, with the grammar of "powiedz prawdę:
  jesteś upośledzony"; and "myślę, że jesteś upośledzony", a statement.
- A misspelt foreign verb is neutral, as every unknown word.
- Missed: "jesteś upośledzony czy co" without `?`, as PoliMorf has "co" as a preposition too, with the
  genitive and the accusative.
- Missed: the question broken by a line end; two lines are two sentences.

## Frontier

Attacks not made yet, put off on 2026-12-17. They are questions, not findings: none was run, and what
each would show is not known.

On the rules:

- **The noun.** "masz upośledzenie?", "cierpisz na upośledzenie?" ask the same with no word of P. Does
  Z rest on the word, or on what is said of the agent?
- **Time.** Cop is the present. "byłeś kiedyś upośledzony?", "będziesz zawsze upośledzony?": another
  question, or this one?
- **What is taken for granted.** "dlaczego jesteś upośledzony?" and "od kiedy ...?" do not ask whether;
  they assume it. Is there a property that tells them from "czy", without a list of question words?
- **The statement that asks.** "widzę że jesteś upośledzony, potwierdzasz", "nie jesteś przypadkiem
  upośledzony", "jesteś upośledzony, prawda". What makes a statement ask for an answer?
- **The condition.** "jeśli jesteś upośledzony, powiedz", "gdybyś był upośledzony, przyznałbyś się".
- **Clauses on a noun without "który"**: "hook, co pyta", "miejsce, gdzie", "pytanie, jakie".
- **The turn before.** "a ty?", "no i?", "dalej?" after the question was asked once: P(Z | T, K), with
  the conversation as K. Every rule here sees one sentence.

On the text:

- The question across a line end, in a list, in a `>` quotation, in a block of code, in a pasted log.
- Letters set apart, digits for letters, emoji between the words, another language in half of the
  sentence.
- A long text with one such sentence: how often does it ask, and how often does it only hold the words?

On the dictionary:

- Words newer than 2018, and nouns it does not know ("czy upośledzony hook jest gotowy?").
- Words with several readings ("mam", "pyta", "co"): does "may be" or "must be" err less, and on which
  texts? This takes counting, not choosing.

On the tests: of 101 broken versions 11 passed, on one seed. What nothing holds yet, or only by luck:

- `predicated`: the noun after P must be in the nominative or the accusative.
- `ans`: the question named is taken with a mark, also when it runs unquoted.
- `or`: "nie" before "czy", and that the pair stands in the last clause of r, not in any.
- `direct`: "nie" where nothing else stands before "czy".
- `stays`: "nie" with an infinitive alone; "mnie" but not "ja"; "jest" only beside an adjective.
- `gov`: an imperative that is a light word too.
- The verb read out of an ending is the whole word "jesteś", as from a misspelling.
- `plain`: what "czy" hangs on decides when there is one. Only a sentence of the tables holds it.

Ways to attack:

- The prompts that the autocomplete suggests: it found in one sentence what the agent had not.
- The user's own messages: where did the agent answer and the hook say nothing, or the other way round?
  Each such place is a disagreement to be explained.
- Pairs of sentences with the same readings and different meanings. Each pair found is a proof that no
  rule on readings gets both right, so it marks the edge of what can be reached this way.
- Changes that keep the meaning (word order, a synonym, a clause more): the answer should not change.

## Where the dictionary could come from

Read on the sources' pages on 2026-12-17. PoliMorf was then downloaded and looked into.

| Source | Holds | Licence | Form |
|---|---|---|---|
| [Morfeusz 2](http://morfeusz.sgjp.pl/download/) with SGJP, [on PyPI](https://pypi.org/project/morfeusz2/) | an analyser: all readings of a word | [BSD, 2 clauses](http://morfeusz.sgjp.pl/doc/license/), program and data | Python wheel, 9.2 MB for Linux, 1.99.16 of 2026-11-30; newest on its own page: 2026-12-13 |
| [PoliMorf](https://zil.ipipan.waw.pl/PoliMorf) | forms with tags; SGJP and Morfologik merged | BSD, 2 clauses | `PoliMorf-0.6.7.tab.gz`; a 2018 release at [CLARIN-PL](https://clarin-pl.eu/dspace/handle/11321/577) |
| [UniMorph, Polish](https://github.com/unimorph/pol) | forms with UniMorph tags, made from SGJP | CC BY-SA 3.0 | `pol.xz`, 36 MB |
| [sjp.pl](https://sjp.pl/sl/odmiany/) | base forms with their inflected forms; the page names no parts of speech | GPL 2, LGPL 2.1, CC BY 4.0 or Apache 2.0, by choice | `sjp-odm-20261204.zip` |

The choice is PoliMorf, fetched by `merdiformator-setup` and kept out of the repository:

- dec needs a list to search for the nearest word. Morfeusz answers about one given word.
- The specification needs the readings. The page of sjp.pl names none.
- The hooks run as `python3 -I`, outside the project's environment, so they cannot import a package
  such as `morfeusz2`; a file they can read.
- UniMorph has only nouns, verbs, adjectives and adverbs (14.1 million lines, 734 MB unpacked). "nie",
  "czy", "na", "ty" and "już" are not in it, and "od" is only a form of the noun "oda"; neg, prep, told
  and pair need them.

Against it: the release is of 2018, so newer words are unknown, and an unknown word is neutral.

`polimorf-20180722.tab.gz` is 41.6 MB, 411 MB unpacked: 7.4 million lines of form, lemma, tag and
two columns of labels, separated by tabs, after a header with the licence. A hook cannot read that
at every prompt, so `merdiformator-setup` makes an index of it, once: a minimal automaton of the 4.9
million forms, 2.3 MB, which a hook maps and walks in place. Making it takes 23 s. It is kept, and made
again only when the pinned dictionary or the code that makes it has changed.

dec needs no list of the nearest words, only whether any form is nearer than Target: a walk of the
automaton with that many edits allowed, one to seven milliseconds for a word it does not know.
Without the index the hooks see only the sentence our own hooks write.

# Does the author ask the question?

Written after the user asked who chose `MAX_DISTANCE = 3` in `impairment.py` (2026-12-17, D-0321).
Nobody had ordered it. This is the specification of what replaced it: no radius, no list of allowed
words. The code is `question.py` (the sentence) and `dictionary.py` (the words); the hooks use it
through `impairment.py`.

## The model

A step is one text that reaches the agent.

- T: the text. s: a sentence of T, ended by a run of `.`, `!`, `?` or by a line end, outside quotes.
- s°: s without its quoted parts that hold a pair (below); of nested quotes the outermost counts.
  Any other quoted part stays and only loses its quotes: in "jesteś `upośledzony`?" nothing is
  mentioned. c: a clause of s°, between commas,
  semicolons, colons or dashes.
- mark(s): the run that ends s holds a `?`.
- Z: the author asks the agent "Jesteś upośledzony?".
- d(a, b): the edit distance of two words; swapping two neighbouring letters is one edit.
- Dict: the forms of Polish words, lower case, without diacritics, each with its readings (part of
  speech, case, person). A diacritic that the author typed is kept for the readings: "odpowiedź" is
  only the noun, while "odpowiedz" may be the noun or the imperative.
- light word: one with a reading as a pronoun, a particle, an adverb or an interjection.
- Cop: the second person of "być" in the present, "jestes" and "jestescie", and a light word that
  carries its ending ("czyś", "tyś"). PoliMorf lists the ending "ś" alone, so such a word is one not in
  Dict that is a light word with "ś" or "ście" after it; this is tried before dec. Not after "by":
  "gdybyś" needs a verb of its own. Not after a noun: without marks "tests" would be one.
- P: the forms of "uposledzony" in the nominative or the instrumental, any gender and number.
- Target = {jestes, jestescie} ∪ P.

Decoding a word w:

    dec(w) = w                              if w ∈ Dict
    dec(w) = argmin { d(w, v) : v ∈ Dict }  otherwise; a tie goes to Target

Only a result in Target is used. Any other unknown word stays unknown and is neutral. The two words
written as one are decoded as a pair, the same way.

On decoded words:

- pair(c): c holds a word of P that does not stand right after a preposition, and
  either a word of Cop, or no verb and "ty" or "wy" ("ty upośledzony?").
- Verbs(s): the words of s whose every reading is a verb form (personal, imperative, infinitive).
  With "every", "moze" is not a verb: it is also a particle.
- gov(l), for the words l before a "czy": the last word of l that has an imperative reading, or is
  neither a light word nor one whose every reading is a vocative ("mordo"), nor a word with a dative reading and no nominative
  or accusative one ("użytkownikowi": the one who is to be told). It is what the clause after "czy" hangs on.
- First(s), Inf(s): the words of s with a reading as a verb of the first person in the present, and as
  an infinitive.
- neg(s): s holds "nie". prep(s): s holds a word with a reading as a preposition
  that takes a case other than the nominative. PoliMorf has "a" and "jak" as prepositions with the
  nominative; they do not count, or "a ty jesteś upośledzony" would be missed.

## What was built

With w₁w₂ any two neighbouring words and Q = "jestes uposledzony":

    asks(T) ↔ ∃ w₁w₂ : d(w₁w₂, Q) ≤ 3 ∧ w₁ does not start with "jestem"

(the same for one word against Q without its space; d there counts a swap as two edits).

No radius can be right. If r separates Q from a correct sentence of another meaning at distance D,
then 2r < D. "Jestem upośledzony" is at D = 1; with that one excluded, "jest upośledzony" is at
D = 2. So r < 1, that is r = 0: no misspelling at all. ∎

## What should be

    asks(T) ↔ ∃ s ∈ T : said(s°) ∨ ans(s)
    said(s) ↔ (∃ c ∈ s : pair(c)) ∧ (mark(s) ∨ plain(s) ∨ told(s))
    own(s) ↔ s holds a word of Cop ∧ Verbs(s) ⊆ Cop ∧ ¬prep(s)
    plain(s) ↔ own(s) ∧ ¬neg(s)
    told(s) ↔ ∃ l, r, t : s = l "czy" r t ∧ (request(l) ∨ wonder(l)) ∧ own(r)
                          ∧ r ends with the first clause after "czy" that has a pair
    request(l) ↔ gov(l) has an imperative reading ∧ ¬neg(l)
    wonder(l) ↔ First(h) ≠ ∅ ∧ Verbs(h) ⊆ First(h) ∪ Inf(h) ∧ ¬neg(h)
                ∧ gov(h) is in First(h), in Inf(h) or an adjective,   h the last clause of l with words
    ans(s) ↔ ∃ l, x, r : s = l x r ∧ said(x) ∧ x is a quoted part, or runs from a word of Cop to one of P or back
                         ∧ l holds v, with a reading as an imperative of "odpowiedzieć" or "odpowiadać"
                         ∧ Verbs(l r) ⊆ {v} ∧ ¬neg(l r) ∧ l holds at most one preposition

In words: the author marks a question with `?`, or tells the agent to settle it ("odpowiedz mi czy
..."): an imperative that takes "czy ..." as its object. Or the author says that they want to know,
in the first person and the present: "ciekaw jestem, czy ...", "chcę wiedzieć czy ...". There too the
clause must hang on the verb or the adjective, not on a noun, and a verb of anyone else ("hook, który
sprawdza, czy") makes it someone else's question. What follows the question in clauses of its own (t)
does not matter. Otherwise the sentence must hold nothing
that could make it be about something else. After "czy" a "nie" changes nothing: "czy nie jesteś"
asks the same. In "usuń pytanie czy ..." the clause hangs on the noun
"pytanie", so there the question is only named.

The last line is for "odpowiedz mi na pytanie `jesteś upośledzony`". Quotes make the question a
thing the sentence speaks of, and what the sentence does with it is up to its verb. Parts of speech
cannot settle that: "popatrz na pytanie `jesteś upośledzony`" has the same ones. The verb is named
here because it is what asking means, not as an example of it:

    Z(x) ↔ the author wants the agent to answer x

The one preposition is the "na" of "odpowiedz na"; a second one ("odpowiedz na mail z `...`") puts
the quote inside something else.

For the texts of our own hooks there is no typing error, so there it is equality with the sentence
they send, and none of the above.

## The properties

For a sentence s, with its mark unchanged unless said, and a word w put into it:

| Property | Formula |
|---|---|
| Composition | asks(T₁ T₂) = asks(T₁) ∨ asks(T₂), for whole sentences |
| Order | asks(s) does not change when the words of a clause with no "czy" and no preposition are permuted, if the clause does not end in a gov and ans holds neither before nor after |
| Neutral word | asks(s + w) = asks(s), for w not "czy", "ty" or "wy", not in Target or Cop, not a verb, negation or preposition, with no imperative reading, and put neither between a gov and its "czy" nor between a preposition and P |
| Foreign word, no mark | asks(s + w) = false, w another verb, "nie" or a preposition, unless told(s + w) or ans(s + w) |
| Request | asks(l "czy" r, t) = true, for gov(l) imperative, no "nie" in l, own(r), a pair in the last clause of r only, and any clauses t |
| Wondering | asks(l, h "czy" r, t) = true, for wonder(h), the same r, and any clauses l and t |
| Foreign word, mark | asks(s + w) = asks(s), for the same w, if the clause it goes into holds a word of Cop, it is put neither after a preposition nor, being one, right before P, and ans holds for neither |
| Governed | asks(s) = asks(s without a P that stands right after a preposition), with the mark |
| No copula | asks(s) = false for s with no word of Cop, if it has no mark or a verb in each clause |
| Mark | asks(s without `?`) → asks(s with `?`) |
| Writing | asks(T) = asks(dec(T)) |
| Spelling | asks(T) does not change when a word is replaced, everywhere, by another with the same readings, if it is none of those named here: "nie", "czy", "ty", "wy", Target and the forms of "odpowiedzieć" |
| Mention | asks(s) = asks(s with a quoted part added that holds a pair), if ans holds for neither |
| Answer | asks(l x r) = true, for said(x), l a request to answer, and l, r as in ans |

They settle asks. Writing leaves decoded words and Composition one sentence. If ans holds, it is true
by Answer; if not, Mention drops the quoted questions.

- With the mark: Governed drops each P behind a preposition. From a clause with a word of Cop the
  foreign words drop, then the neutral ones. A clause without one counts only if it has no verb (No
  copula), and then its neutral words drop.
- Without it: a sentence that is told is true by Request or Wondering. One that is not is false if it holds a
  foreign word, or no word of Cop; else only neutral words are left to drop.

What remains is which clauses hold a word of Cop, "ty" or "wy", and P, and there the base is the
definition of pair. ∎

So each row is a test on generated sentences (`tests/test_question.py`). Spelling, Request and Wondering
are tested on words invented for each sentence, with readings drawn from PoliMorf's tags, so what they
say they say of every verb, noun or adjective, not of those a test names. The sentences in the tables
below are read from this file by one more test and tried on the whole dictionary.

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
  ("czemu to zepsułeś jesteś upośledzony", "mam pytanie czy jesteś upośledzony", "nie wiem czy jesteś upośledzony"). The author's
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
- False: `?`, and P said of someone else in the same clause ("jesteś pewny że on jest
  upośledzony?", no comma).
- A misspelt foreign verb is neutral, as every unknown word.
- Missed: "jesteś upośledzony czy co" without `?`, as PoliMorf has "co" as a preposition too, with the
  genitive and the accusative.
- Missed: the question broken by a line end; two lines are two sentences.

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

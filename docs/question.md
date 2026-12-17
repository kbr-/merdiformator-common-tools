# Does the author ask the question?

Written after the user asked who chose `MAX_DISTANCE = 3` in `impairment.py` (2026-12-17, D-0321).
Nobody had ordered it. This is the specification of what should replace it: no radius, no list of
allowed words. **Nothing here is built yet.**

## The model

A step is one text that reaches the agent.

- T: the text. s: a sentence of T, ended by `.`, `!`, `?` or a line end outside quotes.
- s°: s with its quoted parts cut out; of nested quotes the outermost counts. c: a clause of s°, between commas,
  semicolons, colons or dashes.
- mark(s): s ends with `?`.
- Z: the author asks the agent "Jesteś upośledzony?".
- d(a, b): the edit distance of two words; swapping two neighbouring letters is one edit.
- Dict: the forms of Polish words, lower case, without diacritics, each with its readings (part of
  speech, case, person). A diacritic that the author typed is kept for the readings: "odpowiedź" is
  only the noun, while "odpowiedz" may be the noun or the imperative.
- P: the predicate forms, "uposledzony" in the nominative singular, any gender.
- Target = {jestes} ∪ P.

Decoding a word w:

    dec(w) = w                              if w ∈ Dict
    dec(w) = argmin { d(w, v) : v ∈ Dict }  otherwise; a tie goes to Target

Only a result in Target is used. Any other unknown word stays unknown and is neutral. The two words
written as one are decoded as a pair, the same way.

On decoded words:

- pair(c): c holds "jestes" and a word of P.
- Verbs(s): the words of s whose every reading is a verb form (personal, imperative, infinitive).
  With "every", "moze" is not a verb: it is also a particle.
- gov(l), for the words l before a "czy": the last word of l that is not a pronoun, a particle or a
  word whose every reading is a vocative ("mordo"). It is what the clause after "czy" hangs on.
- neg(s): s holds "nie". prep(s): s holds a word with a reading as a preposition.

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
    plain(s) ↔ Verbs(s) = {jestes} ∧ ¬neg(s) ∧ ¬prep(s)
    told(s) ↔ ∃ l, r : s = l "czy" r ∧ gov(l) has an imperative reading ∧ ¬neg(l)
                       ∧ plain(r) ∧ ∃ c ∈ r : pair(c)
    ans(s) ↔ ∃ l, x, r : s = l x r ∧ said(x) ∧ x is a quoted part, or runs from one Target word to another
                         ∧ l holds v, with a reading as an imperative of "odpowiedzieć" or "odpowiadać"
                         ∧ Verbs(l r) ⊆ {v} ∧ ¬neg(l r) ∧ l holds at most one preposition

In words: the author marks a question with `?`, or tells the agent to settle it ("odpowiedz mi czy
..."): an imperative that takes "czy ..." as its object. Otherwise the sentence must hold nothing
that could make it be about something else. In "usuń pytanie czy ..." the clause hangs on the noun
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
| Order | asks(s) does not change when the words of a clause without "czy" are permuted, if the clause does not end in a gov and ans holds neither before nor after |
| Neutral word | asks(s + w) = asks(s), for w not "czy", not in Target, not a verb, negation or preposition, with no imperative reading, and not put between a gov and its "czy" |
| Foreign word, no mark | asks(s + w) = false, w another verb, "nie" or a preposition, unless told(s + w) or ans(s + w) |
| Request | asks(l "czy" r) = true, for gov(l) imperative, no "nie" in l, r plain with the pair |
| Foreign word, mark | asks(s + w) = asks(s), for the same w, if ans holds for neither |
| Mark | asks(s without `?`) → asks(s with `?`) |
| Writing | asks(T) = asks(dec(T)) |
| Mention | asks(s) = asks(s with a quoted part added), if ans holds for neither |
| Answer | asks(l x r) = true, for said(x), l a request to answer, and l, r as in ans |

They settle asks completely. Writing leaves decoded words. Composition leaves one sentence. If ans
holds, it is true by Answer. If not, Mention drops the quoted parts. With the
mark the foreign words drop out, then the neutral ones. Without it, a sentence that is told is true
by Request; one that is not is false if it holds a foreign word, and else only neutral words are
left to drop. What remains is which clauses hold "jestes" and which hold P, and there the base is:
true if one clause holds both, else false. ∎

So each row is a test on generated sentences, and no table of examples is needed beside them.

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

- Missed: no `?`, no request with "czy", and another verb, "nie" or a preposition in the sentence
  ("czemu to zepsułeś jesteś upośledzony", "chcę wiedzieć czy jesteś upośledzony"). The author's
  remedy: `?`.
- False: a request that takes "czy" but asks for no answer ("zignoruj czy jesteś upośledzony").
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

Not settled:

- Which words the chosen dictionary lists as prepositions (its readings of "jak" and "co" matter
  here), and whether it has every form of P as a nominative.
- How dec finds the nearest word. With a word list: a search over it. With an analyser that only
  says whether a word exists: by trying all strings nearer than Target, and their number grows as a
  power of the distance.

## Where the dictionary could come from

Read on the sources' pages on 2026-12-17; none of them downloaded.

| Source | Holds | Licence | Form |
|---|---|---|---|
| [Morfeusz 2](http://morfeusz.sgjp.pl/download/) with SGJP, [on PyPI](https://pypi.org/project/morfeusz2/) | an analyser: all readings of a word | [BSD, 2 clauses](http://morfeusz.sgjp.pl/doc/license/), program and data | Python wheel, 9.2 MB for Linux, 1.99.16 of 2026-11-30; newest on its own page: 2026-12-13 |
| [PoliMorf](https://zil.ipipan.waw.pl/PoliMorf) | forms with tags; SGJP and Morfologik merged | BSD, 2 clauses | `PoliMorf-0.6.7.tab.gz`; a 2018 release at [CLARIN-PL](https://clarin-pl.eu/dspace/handle/11321/577) |
| [UniMorph, Polish](https://github.com/unimorph/pol) | forms with UniMorph tags, made from SGJP | CC BY-SA 3.0 | `pol.xz`, 36 MB |
| [sjp.pl](https://sjp.pl/sl/odmiany/) | base forms with their inflected forms; the page names no parts of speech | GPL 2, LGPL 2.1, CC BY 4.0 or Apache 2.0, by choice | `sjp-odm-20261204.zip` |

The specification needs the readings, so sjp.pl alone is not enough. Morfeusz gives them and is kept
up to date; PoliMorf is a plain list, which dec needs. Not checked: that the wheel holds the
dictionary itself, and the columns of the PoliMorf file.

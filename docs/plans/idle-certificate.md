# Plan: deklaracja „nic do roboty” z certyfikatem

Stan: zbudowane (`merdiformator_tools.certificate`). Podstawa: D-0102 i `docs/claims.md`.

**Cel:** fałszywa albo niesprawdzona deklaracja dostaje SPIERDALAJ z nazwą błędu. Morda podaje dane, nie dowody.

## Jak to wygląda
- `merdiformator-idle docs=done tests=done diff=done commit=shell:90739 defects=none`
- Każde z pięciu pytań musi dostać odpowiedź: `done`, `none` (nie dotyczy) albo, dla `tests` i `commit`, id trwającego zadania. Dokumentacja, przegląd diffa i logowanie defektów na nic nie czekają.
- Wolny tekst powodu znika: nikt go nie sprawdza, a to w nim było „testy kończą się w tle”.

## Co sprawdza checker
1. **Zadania w locie** ustala sam i wypisuje z komendą obok id. Morda nic o nich nie twierdzi.
2. **Osobne wywołanie:** w poleceniu jest tylko `merdiformator-idle`, a obok nie leci żadne inne wywołanie.
3. **Wszystko przeczytane:** żadne zakończone zadanie nie czeka z nieprzeczytanym powiadomieniem.
4. **`done`** wymaga śladu w wywołaniach od ostatniej wiadomości użytkownika, późniejszego niż ostatnia niezacommitowana zmiana, której dotyczy: `git diff`, plik `.md` czytany albo zmieniany (sama wzmianka nie wystarcza), `git commit`, `merdiformator-defects add`. Wywołanie, które jeszcze działa w tle, śladem nie jest. Dla `tests` ślad nie wystarcza, potrzebny jest paragon z `merdiformator-tests`: komenda (`pytest`/`mypy`/`lake build`), hash kodu taki jak teraz i kod wyjścia 0. Puszcza się tylko testy, których wynik mógł się zmienić; czy wybrano właściwe, checker nie ocenia.
5. **Id zadania** musi być na liście trwających.
6. **`none`** jest obalone, jeśli git pokazuje niezacommitowane zmiany tej sesji: pliki zmienione po ostatniej wiadomości użytkownika i wymienione w jej wywołaniach. Dla `docs` i `tests` liczy się kod (`.py`, `.lean`).
7. **Rewizja:** stop hook unieważnia deklarację, jeśli po niej skończyło się zadanie albo poszło inne wywołanie. Dalej jedna deklaracja to jeden stop.

Odczyt transkryptu jest lokalny: od końca, rekord po rekordzie, do ostatniej wiadomości użytkownika, a w stop hooku do wywołania przed deklaracją.

## Kiedy co
- Odmowa: „SPIERDALAJ.” + nazwa błędu + co zrobić.
- Automatyczny defekt tylko wtedy, gdy claim jest obalony: fałszywe `none`, albo wskazane zadanie nie trwa, a morda widziała już jego koniec albo od ostatniej wiadomości użytkownika nic go nie pokazało. Brak śladu to nie dowód fałszu, więc sama odmowa.

## Kroki
1. Czysta funkcja `check(certyfikat, zadania, zdarzenia) → błędy` w nowym `certificate.py`, czytanie transkryptu osobno.
2. Nowa składnia `merdiformator-idle`. Stara dostaje odmowę z instrukcją.
3. Unieważnianie w stop hooku i nowa treść blokady.
4. Testy: odtworzony przypadek z 21:44:42 ma dostać odmowę, a do tego po jednym złym certyfikacie na każdy błąd.
5. Pomiar ceny: długość certyfikatu i czas działania checkera na transkrypcie 88 MB.
6. `docs/claims.md`, `docs/declarations.md`, README, commit, push. Hooki działają z repo, więc zmiana od razu obejmie wszystkie sesje.

## Czego nie robimy
- Provera, dowodów pisanych przez mordę, oceny, czy robota naprawdę musi czekać.

## Co zostaje otwarte
- `commit=shell:90739` przejdzie, nawet gdy commit nie musi czekać. Zostaje po nim konkretne zdanie w dzienniku deklaracji.
- Dokumentację można otworzyć na pokaz.
- Zmian na innej maszynie lokalny git nie widzi.
- Robota spoza pięciu pytań jest niewidoczna.

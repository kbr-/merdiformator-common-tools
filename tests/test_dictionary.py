"""The index answers as the plain list of forms it is made from; a setup run makes it once."""

from functools import cache
import gzip
from pathlib import Path
import tempfile

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools import dictionary, setup
from merdiformator_tools.dictionary import VERB, VOCATIVE, Dictionary, build, edits, load, reading, stripped
from words import LINES

TAGS = ["być fin:sg:sec:imperf", "x subst:sg:voc:f", "x subst:sg:nom.dat:f", "x prep:gen", "x prep:nom", "x part", "x inf:perf",
        "odpowiadać impt:sg:sec:imperf", "upośledzić ppas:sg:nom:f:perf:aff"]
FORM = st.text("aąsśzźż", min_size=1, max_size=5)
FORMS = st.dictionaries(FORM, st.lists(st.sampled_from(TAGS), min_size=1, max_size=3), max_size=12)
TYPED = st.text("aąsśzźżt", min_size=1, max_size=6)


def indexed(forms: dict[str, list[str]], directory: str) -> Dictionary:
    file = Path(directory) / "index"
    file.write_bytes(build(f"{form}\t{r.replace(' ', chr(9))}\t\t\n" for form, rs in forms.items() for r in rs))
    return load(file)


@given(st.text("abc", max_size=5), st.text("abc", max_size=5))
def test_edits_is_the_fewest_steps(a: str, b: str) -> None:
    @cache
    def fewest(i: int, j: int) -> int:  # the definition, from the ends of both words
        if not i or not j:
            return i + j
        ways = [fewest(i - 1, j) + 1, fewest(i, j - 1) + 1, fewest(i - 1, j - 1) + (a[i - 1] != b[j - 1])]
        if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
            ways.append(fewest(i - 2, j - 2) + 1)
        return min(ways)
    assert edits(a, b) == fewest(len(a), len(b))


@given(FORMS, TYPED, st.integers(0, 7))
def test_the_index_answers_as_the_list(forms: dict[str, list[str]], typed: str, distance: int) -> None:
    def fits(form: str, strictly: bool) -> bool:
        return len(form) == len(typed) and all(
            t == f or t == stripped(f) or not strictly and stripped(t) == stripped(f) for t, f in zip(typed, form))

    with tempfile.TemporaryDirectory() as directory:
        index = indexed(forms, directory)
        alike = [f for f in forms if fits(f, True)] or [f for f in forms if fits(f, False)]
        says = [reading(*r.split(" ")) for f in alike for r in forms[f]]
        known = index.lookup(typed)
        assert (known is None) == (not says)
        for bit in (1 << i for i in range(len(dictionary.READINGS))) if says else ():
            assert bool((known or 0) & bit) == (all if bit in (VERB, VOCATIVE) else any)(s & bit for s in says)
        word = stripped(typed)
        assert index.nearer(word, distance) == any(edits(stripped(f), word) < distance for f in forms)


def test_setup_makes_the_index_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def packed(name: str, lines: list[str]) -> setup.Download:
        with gzip.open(tmp_path / name, "wt", encoding="utf-8") as f:
            f.writelines(lines)
        return setup.Download(name, "", name)

    file = tmp_path / "index"
    first, second = packed("first", LINES), packed("second", LINES[:-1])
    assert setup.index(first, tmp_path, file)
    made = file.read_bytes()
    with monkeypatch.context() as patched:
        patched.setattr(setup, "build", None)  # not called again
        assert not setup.index(first, tmp_path, file)
    assert setup.index(second, tmp_path, file) and file.read_bytes() != made  # another dictionary
    assert setup.index(first, tmp_path, file) and file.read_bytes() == made
    with monkeypatch.context() as patched:
        patched.setattr(setup, "origin", lambda sha: f"{sha} other code")
        assert setup.index(first, tmp_path, file)
    before = dictionary.origin("sha")
    with monkeypatch.context() as patched:
        patched.setattr(dictionary, "__file__", __file__)  # other code
        assert dictionary.origin("sha") != before != dictionary.origin("other")
    file.write_bytes(b"not an index\n")
    assert setup.index(first, tmp_path, file) and file.read_bytes() == made
    assert {f.name for f in tmp_path.iterdir()} == {"first", "second", "index"}

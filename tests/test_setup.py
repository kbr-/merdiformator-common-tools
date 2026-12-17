"""merdiformator-setup: whatever the source serves, the directory holds the pinned content or nothing new."""

import hashlib
from pathlib import Path
import tempfile

from hypothesis import given, strategies as st
import pytest

from merdiformator_tools.setup import BLOCK, Download, fetch

CONTENT = st.binary(max_size=64) | st.integers(BLOCK - 1, BLOCK + 1).map(lambda n: b"x" * n)


def served(directory: Path, content: bytes, pinned: bytes) -> Download:
    source = directory / "source"
    source.write_bytes(content)
    return Download("dictionary", source.as_uri(), hashlib.sha256(pinned).hexdigest())


@given(pinned=CONTENT, other=CONTENT, before=st.none() | CONTENT)
def test_the_directory_holds_the_pinned_content_or_what_it_held(pinned: bytes, other: bytes, before: bytes | None) -> None:
    with tempfile.TemporaryDirectory() as name:
        home = Path(name)
        target = home / "new" / "data"
        file = target / "dictionary"
        if before is not None:
            target.mkdir(parents=True)
            file.write_bytes(before)
        if other != pinned and before != pinned:
            with pytest.raises(ValueError):
                fetch(served(home, other, pinned), target)
            assert (file.read_bytes() if file.exists() else None) == before
        assert fetch(served(home, pinned, pinned), target) == (before != pinned)
        assert file.read_bytes() == pinned
        # Now it is there: the source is not asked again, not even when it is gone.
        gone = served(home, pinned, pinned)
        (home / "source").unlink()
        assert not fetch(gone, target)
        assert [f.name for f in target.iterdir()] == ["dictionary"]


def test_a_source_that_cannot_be_read_leaves_nothing(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        fetch(Download("dictionary", (tmp_path / "missing").as_uri(), "0" * 64), tmp_path / "data")
    assert list((tmp_path / "data").iterdir()) == []

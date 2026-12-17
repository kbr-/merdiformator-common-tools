"""``merdiformator-setup``: fetch what the tools need and ``uv sync`` cannot install.

That is one file, the PoliMorf dictionary of Polish word forms (BSD, 2 clauses, Institute of Computer
Science PAS, http://hdl.handle.net/11321/577), for ``docs/question.md``. It stays out of the repository,
in ``~/.local/share/merdiformator``. Only a file with the pinned SHA-256 is ever put there, in one
step, so an interrupted run leaves nothing that looks finished; a second run downloads nothing.
"""

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import sys
import tempfile
from typing import IO
import urllib.request

DATA = Path.home() / ".local" / "share" / "merdiformator"
BLOCK = 1 << 20


@dataclass(frozen=True)
class Download:
    name: str
    url: str
    sha256: str


POLIMORF = Download(
    "polimorf-20180722.tab.gz",
    "https://clarin-pl.eu/server/api/core/bitstreams/8e213589-3130-4e58-a4c8-96e723661e2a/content",
    "2b1f07224c434c8710def382d497cf8221d5764e8d683d2ad34242810ab72746",
)


def copy(source: IO[bytes], target: IO[bytes]) -> str:
    """Copy ``source`` to ``target`` block by block; the SHA-256 of what went through."""
    digest = hashlib.sha256()
    while block := source.read(BLOCK):
        digest.update(block)
        target.write(block)
    return digest.hexdigest()


def present(file: Path, sha256: str) -> bool:
    """Whether ``file`` is there with the content pinned."""
    if not file.is_file():
        return False
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == sha256


def fetch(download: Download, directory: Path) -> bool:
    """Put ``download`` into ``directory``; False if it was there already. ValueError on other content."""
    file = directory / download.name
    if present(file, download.sha256):
        return False
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as partial:
        try:
            with urllib.request.urlopen(download.url) as source:
                got = copy(source, partial)
            if got != download.sha256:
                raise ValueError(f"{download.url}: SHA-256 {got}, expected {download.sha256}")
            partial.flush()
            os.replace(partial.name, file)
        except BaseException:
            Path(partial.name).unlink(missing_ok=True)
            raise
    return True


def main() -> None:
    try:
        new = fetch(POLIMORF, DATA)
    except (OSError, ValueError) as error:
        sys.exit(f"merdiformator-setup: {error}")
    print(f"{DATA / POLIMORF.name}: {'downloaded' if new else 'already there'}")

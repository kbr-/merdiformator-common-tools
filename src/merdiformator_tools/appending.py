"""A file of records that only grows: an addition under the lock of the defects log, committed alone and pushed."""

from collections.abc import Callable
from pathlib import Path
import subprocess

from merdiformator_tools.defects import Paths, locked, read_text, write_atomically


def grow(paths: Paths, file: Path, added: Callable[[str], tuple[str, str]]) -> str:
    """Put at the end of ``file`` (a path in the root) what ``added`` makes of what it holds, and commit that file alone
    under the message ``added`` gives with it, which is returned. Nothing is written when ``added`` raises."""
    git = ["git", "-C", str(paths.root)]
    with locked(paths):
        held = read_text(paths.root / file)
        addition, message = added(held)
        write_atomically(paths.root / file, held + addition)
        subprocess.run([*git, "commit", "-q", "-m", message, "--", str(file)], check=True, timeout=30)
    subprocess.run([*git, "push", "-q", "origin", "HEAD"], check=True, timeout=60)
    return message

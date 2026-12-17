"""Git checkouts for the tests."""

from pathlib import Path
import subprocess


def git(root: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout


def checkout(root: Path, remote: Path | None = None) -> Path:
    """An empty checkout at ``root``, with someone to commit as, and an empty ``remote`` as its origin if one is named."""
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t"), ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
        git(root, "config", key, value)
    if remote is not None:
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        git(root, "remote", "add", "origin", str(remote))
    return root

"""Whether a Claude Code tool call opens an editor, found without anyone at the screen.

An interactive Claude Code session runs in a detached tmux session, with every way to open an
editor replaced by a stub that only records its call: ``EDITOR`` and ``VISUAL``, and ``code``,
``xdg-open``, ``gio`` and the usual terminal editors first on ``PATH``. The session is asked to use
one tool (Write by default) on a file in the probe's folder; after ``--wait`` seconds the stubs'
calls, the end of the session's screen and the file are reported, and the tmux session is closed.
Nothing reaches the desktop, and nothing waits for a person.
"""

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import time

STUBBED = ("code", "code-insiders", "codium", "xdg-open", "gnome-open", "gio", "vim", "vi", "nano", "emacs",
           "editor", "sensible-editor")
STUB = """#!/bin/sh
echo "$(basename "$0") $*" >> "$(dirname "$0")/../calls.log"
exit 0
"""


@dataclass(frozen=True)
class Result:
    calls: list[str]
    screen: str
    written: bool


def stubs(folder: Path) -> Path:
    """A bin folder in ``folder`` whose every editor records its call in ``folder/calls.log``."""
    bin_dir = folder / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    stub = bin_dir / "stub"
    stub.write_text(STUB)
    stub.chmod(0o755)
    for name in STUBBED:
        link = bin_dir / name
        if not link.exists():
            link.symlink_to("stub")
    return bin_dir


def calls(folder: Path) -> list[str]:
    log = folder / "calls.log"
    return log.read_text().splitlines() if log.exists() else []


def tmux(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux", *args], capture_output=True, text=True, check=False)


def probe(folder: Path, tool: str, model: str, wait: float, session: str) -> Result:
    bin_dir = stubs(folder)
    target = folder / "probe.txt"
    env = (f"export PATH={shlex.quote(str(bin_dir))}:\"$PATH\" EDITOR={shlex.quote(str(bin_dir / 'stub'))} "
           f"VISUAL={shlex.quote(str(bin_dir / 'stub'))}")
    command = (f"cd {shlex.quote(str(folder))}; {env}; claude --model {shlex.quote(model)} "
               f"--permission-mode acceptEdits; sleep 3600")
    started = tmux("new-session", "-d", "-s", session, "-x", "220", "-y", "50", command)
    if started.returncode != 0:
        raise RuntimeError(f"tmux could not start the session: {started.stderr.strip()}")
    try:
        time.sleep(15)
        request = (f"Use the {tool} tool (not Bash) to create the file probe.txt in the current directory, "
                   f"containing the word hello. Then say done.")
        tmux("send-keys", "-t", session, "-l", request)  # typed as text
        time.sleep(2)
        tmux("send-keys", "-t", session, "Enter")  # sent apart: an Enter typed with the text is taken in with it
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline and not target.exists():
            time.sleep(2)
        time.sleep(5)  # what the session does right after the write
        screen = tmux("capture-pane", "-p", "-t", session).stdout
    finally:
        tmux("kill-session", "-t", session)
    return Result(calls(folder), screen, target.exists())


def report(result: Result) -> str:
    if not result.written and not result.calls:
        lines = ["UNDECIDED: the file was not written and no editor was called; the tool may never have run"]
    else:
        lines = ["editor calls: " + ("none" if not result.calls else str(len(result.calls)))]
    lines += [f"  {call}" for call in result.calls]
    lines.append(f"file written: {'yes' if result.written else 'no'}")
    lines.append(f"'close the editor' on screen: {'yes' if 'close the editor' in result.screen else 'no'}")
    lines.append("screen (last lines):")
    lines += [f"  {line}" for line in [x for x in result.screen.splitlines() if x.strip()][-15:]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="editor-probe", description=__doc__.split("\n\n")[0])
    parser.add_argument("--tool", default="Write", help="the tool the session is asked to use (default Write)")
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--wait", type=float, default=60.0, help="seconds to wait after the request")
    parser.add_argument("--keep", type=Path, help="a folder to probe in and keep (default: a temporary one)")
    args = parser.parse_args(argv)
    session = f"editor-probe-{os.getpid()}"
    if args.keep is not None:
        args.keep.mkdir(parents=True, exist_ok=True)
        print(report(probe(args.keep.resolve(), args.tool, args.model, args.wait, session)))
        return
    with tempfile.TemporaryDirectory(prefix="editor-probe-") as folder:
        print(report(probe(Path(folder), args.tool, args.model, args.wait, session)))


if __name__ == "__main__":
    main()

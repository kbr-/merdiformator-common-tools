"""Whether a tool call would change the defects log or its counters around merdiformator-defects.

File tools (Write, Edit, MultiEdit, NotebookEdit) are judged by the path they write. A Bash command
is cut into pieces at ``;``, ``&``, ``|`` and new lines (so a heredoc's body is pieces too); every
piece that names a protected file must be a reading (``READERS``, ``sed`` without ``-i``, a git
subcommand in ``GIT_READERS``) or a call of merdiformator-defects, without ``>`` or ``tee``.
Anything else that names one (``python <<PY``, ``cp``, ``mv``, ``sed -i``, a redirection) is a
violation. A change made without naming the file is beyond this check: the counters' record of the
log's SHA-256 finds it afterwards (``merdiformator-defects check``).
"""

from pathlib import Path
import re
import shlex

from merdiformator_tools.defects import Paths

FILE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
NAMES = ("defects.md", "counters.json", "deliveries.log")
READERS = {"cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "wc", "diff", "cmp", "sha256sum",
           "md5sum", "stat", "ls", "file", "awk", "sort", "uniq", "cut", "nl", "echo", "printf", "cd", "test", "["}
GIT_READERS = {"log", "diff", "show", "status", "add", "commit", "blame", "restore", "checkout", "ls-files", "grep",
               "cat-file", "rev-list", "hash-object", "pull", "fetch", "push", "stash"}
CLI = "merdiformator-defects"


def pieces(command: str) -> list[str]:
    return [p.strip() for p in re.split(r"&&|\|\||[;&|\n]", command) if p.strip()]


def names_protected(text: str) -> bool:
    return any(name in text for name in NAMES)


def program(piece: str) -> list[str]:
    """The words of ``piece`` from its program on (variable assignments, sudo, env, time dropped)."""
    try:
        words = shlex.split(piece, comments=False)
    except ValueError:
        words = piece.split()
    while words and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]) or words[0] in ("sudo", "env", "time",
                                                                                          "command", "exec")):
        words = words[1:]
    return words


def piece_violates(piece: str) -> bool:
    if CLI in piece:
        return False
    if not names_protected(piece):
        return False
    if ">" in piece or re.search(r"(^|\s)tee(\s|$)", piece):
        return True
    words = program(piece)
    if not words:
        return True
    name = Path(words[0]).name
    if name == "git":
        sub = next((w for w in words[1:] if not w.startswith("-") and w not in ("-C",)), "")
        args = words[1:]
        if "-C" in args:  # git -C DIR SUB: the word after the directory
            i = args.index("-C")
            rest = [w for w in args[i + 2:] if not w.startswith("-")]
            sub = rest[0] if rest else ""
        return sub not in GIT_READERS
    if name == "sed":
        return any(w == "-i" or w.startswith("-i") or w == "--in-place" for w in words[1:])
    return name not in READERS


def violation(tool: str, tool_input: dict[str, object], paths: Paths) -> str | None:
    """What the call would change around the CLI, or None when it changes nothing protected."""
    key = FILE_TOOLS.get(tool)
    if key is not None:
        target = tool_input.get(key)
        if isinstance(target, str) and target:
            resolved = Path(target).expanduser().resolve()
            if resolved in {p.resolve() for p in paths.protected()}:
                return f"{tool} on {target}"
        return None
    if tool == "Bash":
        command = tool_input.get("command")
        if isinstance(command, str):
            bad = [p for p in pieces(command) if piece_violates(p)]
            if bad:
                return f"Bash: {bad[0][:200]}"
    return None

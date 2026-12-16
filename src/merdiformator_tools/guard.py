"""Whether a tool call would change the defects log or its counters around merdiformator-defects.

File tools (Write, Edit, MultiEdit, NotebookEdit) are judged by the path they write. A Bash command
is cut into commands the way the shell cuts it: by ``shlex`` with the operators ``; & | ( )`` and
new lines as separators and quotes respected, so a ``|`` or ``;`` inside quotes cuts nothing. A
heredoc's body is the input of its command: code when the command runs an interpreter (python3,
bash, perl, ...), and then it may not name a protected file; data otherwise (cat > README.md
<<EOF), and then only where the command writes counts. Every command that names a protected file
must then be a reading (its program, after shell keywords such as ``do``/``then`` and variable
assignments, is in ``READERS``, ``sed`` without ``-i``, or git with a subcommand in
``GIT_READERS``) or a call of merdiformator-defects; and no redirection (``>``, ``>>``, ``>|``)
and no ``tee`` may write to a protected file. A redirection elsewhere (``> /tmp/out``) or to a file
descriptor (``2>&1``) is not a write to the log. Anything else that names one (``python <<PY``,
``cp``, ``mv``, ``sed -i``) is a violation. A
command whose quotes do not close cannot be judged, and is a violation if it names a protected file. A change made without naming the file is beyond
this check: the counters' record of the log's SHA-256 finds it afterwards.
"""

from pathlib import Path
import re
import shlex

from merdiformator_tools.defects import Paths

FILE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
NAMES = ("defects" + ".md", "counters" + ".json", "deliveries" + ".log")
READERS = {"cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "wc", "diff", "cmp", "sha256sum",
           "md5sum", "stat", "ls", "file", "awk", "sort", "uniq", "cut", "nl", "echo", "printf", "cd", "test", "[",
           "true", "false"}
GIT_READERS = {"log", "diff", "show", "status", "add", "commit", "blame", "restore", "checkout", "ls-files", "grep",
               "cat-file", "rev-list", "hash-object", "pull", "fetch", "push", "stash"}
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "done", "fi", "sudo", "env", "time",
            "command", "exec", "nohup", "xargs"}
SEPARATORS = {";", "&", "&&", "|", "||", "|&", ";;", "(", ")", "\n"}
REDIRECTS = re.compile(r"^\d*(>|>>|>\||&>|&>>)$")
CLI = "merdiformator-defects"


HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
INTERPRETER = re.compile(r"^(python[0-9.]*|pypy[0-9.]*|perl|ruby|node|deno|bun|php|lua|Rscript|sh|bash|zsh|dash|ksh|"
                         r"fish|osascript)$")


def heredocs(command: str) -> tuple[str, list[str]]:
    """``command`` without its heredocs' bodies, and the bodies in the order their ``<<`` stand."""
    lines = command.split("\n")
    kept: list[str] = []
    bodies: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        for match in HEREDOC.finditer(line):
            body: list[str] = []
            while i < len(lines) and lines[i].strip() != match.group(2):
                body.append(lines[i])
                i += 1
            i += 1  # the delimiter
            bodies.append("\n".join(body))
    return "\n".join(kept), bodies


def tokens(command: str) -> list[str] | None:
    """The words and operators of ``command``, quotes respected; None when its quotes do not close."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return None


Piece = tuple[list[str], str]


def pieces(command: str) -> list[Piece] | None:
    """``command`` cut into simple commands, each its words and redirections with the bodies of its
    heredocs (its input); None when it cannot be cut (its quotes do not close)."""
    text, bodies = heredocs(command)
    words = tokens(text)
    if words is None:
        return None
    found: list[tuple[list[str], list[str]]] = [([], [])]
    taken = 0
    for token in words:
        if token in SEPARATORS or set(token) <= set(";&|()\n"):
            found.append(([], []))
            continue
        found[-1][0].append(token)
        if token in ("<<", "<<-") and taken < len(bodies):
            found[-1][1].append(bodies[taken])
            taken += 1
    return [(piece, "\n".join(inputs)) for piece, inputs in found if piece]


def names_protected(text: str) -> bool:
    return any(name in text for name in NAMES)


def piece_violates(words: list[str], fed: str = "") -> bool:
    """Whether a simple command writes a protected file: ``fed`` is what its heredocs feed it, code
    for an interpreter (judged), data for anything else (only where the command writes counts)."""
    if any(CLI in w for w in words):
        return False
    if names_protected(fed) and any(INTERPRETER.match(Path(w).name) for w in words):
        return True
    if not any(names_protected(w) for w in words):
        return False
    for i, word in enumerate(words):
        if REDIRECTS.match(word) and i + 1 < len(words) and names_protected(words[i + 1]):
            return True  # a redirection into a protected file
        if word in (">", ">>", ">|") and i + 1 == len(words):
            return True
    inputs = ("<", "<<", "<<<", "<&", ">&")
    rest = [w for i, w in enumerate(words)
            if not REDIRECTS.match(w) and not (i > 0 and REDIRECTS.match(words[i - 1]))
            and not (i > 0 and words[i - 1] in inputs)  # an input's source, a heredoc's delimiter
            and not re.match(r"^\d*[<>]&\d+$", w) and w not in inputs]
    while rest and (rest[0] in KEYWORDS or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", rest[0])):
        rest = rest[1:]
    if not rest or not any(names_protected(w) for w in rest):
        return False  # what names the file was only a redirection's source or target elsewhere
    name = Path(rest[0]).name
    if name == "tee":
        return True
    if name == "git":
        args = rest[1:]
        if "-C" in args:
            i = args.index("-C")
            args = args[:i] + args[i + 2:]
        sub = next((w for w in args if not w.startswith("-")), "")
        return sub not in GIT_READERS
    if name == "sed":
        return any(w == "-i" or w.startswith("-i") or w == "--in-place" for w in rest[1:])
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
            cut = pieces(command)
            if cut is None:
                return f"Bash: quotes do not close, so it cannot be judged: {command[:200]}" \
                    if names_protected(command) else None
            bad = [words for words, fed in cut if piece_violates(words, fed)]
            if bad:
                return f"Bash: {' '.join(bad[0])[:200]}"
    return None

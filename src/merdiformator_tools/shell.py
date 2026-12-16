"""A Bash command cut into its simple commands, as the shell cuts it.

The operators ``; & | ( )`` and new lines separate, quotes are respected, so a ``|`` or ``;`` inside
quotes cuts nothing, and the body of a heredoc is the input of its command.
"""

import re
import shlex

SEPARATORS = {";", "&", "&&", "|", "||", "|&", ";;", "(", ")", "\n"}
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

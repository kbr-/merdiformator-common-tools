"""Whether a file tool would change the defects log or its counters around merdiformator-defects.

A file tool (Write, Edit, MultiEdit, NotebookEdit) names the file it writes, so it is judged before it
runs. A Bash command is not judged by its text, which does not say what it will write: the files
themselves are read-only (``merdiformator_tools.defects``), and what replaces them whole is found by
the counters' record of the log's SHA-256.
"""

from pathlib import Path

from merdiformator_tools.defects import Paths

FILE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}


def violation(tool: str, tool_input: dict[str, object], paths: Paths) -> str | None:
    """What the call would change around the CLI, or None when it changes nothing protected."""
    target = tool_input.get(FILE_TOOLS.get(tool, ""))
    if isinstance(target, str) and target:
        if Path(target).expanduser().resolve() in {p.resolve() for p in paths.protected()}:
            return f"{tool} on {target}"
    return None

"""Reading a Claude Code transcript from its end, and the text of its records that come from outside the agent."""

from collections.abc import Iterator
import json
import os
from pathlib import Path


def backwards(path: Path, chunk: int = 1 << 20) -> Iterator[bytes]:
    """The records (non-empty lines) of a file from the last back, ``chunk`` bytes at a time."""
    try:
        f = path.open("rb")
    except OSError:
        return
    with f:
        position = f.seek(0, os.SEEK_END)
        rest = b""
        while position > 0:
            size = min(chunk, position)
            position -= size
            f.seek(position)
            pieces = (f.read(size) + rest).split(b"\n")
            rest = pieces[0]
            yield from (line for line in reversed(pieces[1:]) if line)
        if rest:
            yield rest


def strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def incoming_text(record: object) -> str:
    """The text of a record that reaches the agent from the user or from a hook: a message the user
    sent during a turn (``queued_command``), a hook's context or block, a user message's text.
    Tool results and the agent's own messages give nothing."""
    if not isinstance(record, dict):
        return ""
    kind = record.get("type")
    if kind == "attachment":
        attachment = record.get("attachment")
        if isinstance(attachment, dict) and (attachment.get("type") == "queued_command"
                                             or str(attachment.get("type", "")).startswith("hook_")):
            return "\n".join(strings(attachment))
        return ""
    if kind == "user":
        message = record.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "\n".join(b["text"] for b in content
                             if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    return ""


def from_a_hook(record: object) -> bool:
    """Whether the text of a record is a hook's."""
    attachment = record.get("attachment") if isinstance(record, dict) else None
    return isinstance(attachment, dict) and str(attachment.get("type", "")).startswith("hook_")

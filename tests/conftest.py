"""Every test, and every hook a test runs, reads a small dictionary of its own (``WORDS``), not the installed one."""

import os
from pathlib import Path
import tempfile

from words import LINES

_data = tempfile.TemporaryDirectory()
os.environ["MERDIFORMATOR_DATA"] = _data.name

from merdiformator_tools.dictionary import build  # noqa: E402

(Path(_data.name) / "polimorf.index").write_bytes(build(LINES))

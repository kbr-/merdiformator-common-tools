"""The guard cuts a command the way the shell does: quotes, keywords, redirections."""

from pathlib import Path

import pytest

from merdiformator_tools.defects import Paths
from merdiformator_tools.guard import NAMES, violation

LOG = f"docs/{NAMES[0]}"
COUNTERS = f"data/{NAMES[1]}"


def judged(command: str) -> bool:
    return violation("Bash", {"command": command}, Paths(Path("/repo"))) is not None


@pytest.mark.parametrize("command", [
    f"for id in D-0023 D-0031; do grep -A4 \"^- \\[$id\\]\" {LOG}; done",  # do is a keyword (D-0039)
    f"grep -E -A4 '^- \\[(D-0023|D-0031|D-0032)\\]' {LOG} | cut -c1-140",  # a | inside quotes (D-0040)
    f"grep -c x {LOG} 2>&1", f"grep x {LOG} > /tmp/out", f"if grep -q x {LOG}; then echo yes; fi",
    f"cat {LOG} | wc -l", f"X=1 cat {LOG}", f"git -C /repo add {LOG} {COUNTERS}",
    f"while read l; do echo \"$l\"; done < {LOG}", f"uv run merdiformator-defects add --repo r 'about {LOG}'"])
def test_readings_the_old_cut_took_for_writes(command: str) -> None:
    assert not judged(command)


@pytest.mark.parametrize("command", [
    f"cat {LOG}\nsed -i s/a/b/ {LOG}",  # a second line of its own
    f"echo x >> {LOG}", f"echo x >{LOG}", f"printf x | tee -a {COUNTERS}", f"cp /tmp/x {LOG}",
    f"python3 - <<'PY'\nopen('{LOG}', 'a').write('x')\nPY", f"for f in a; do sed -i s/a/b/ {LOG}; done",
    f"echo 'unclosed {LOG} > x", f"git rm {LOG}", f"cd /repo && mv x {COUNTERS}", f"echo x 1> {LOG}",
    f"cat x >| {LOG}", f"cat x &> {LOG}"])
def test_writes_stay_writes(command: str) -> None:
    assert judged(command)


@pytest.mark.parametrize("command,writes", [
    (f"cat > README.md <<'EOF'\nThe graveyard is {LOG}.\nEOF", False),  # data for cat (D-0050)
    (f"git commit -q -m 'docs: the graveyard\n\nnames {LOG} on its second line'", False),
    (f"python3 - <<'PY'\nimport pathlib\npathlib.Path('{LOG}').write_text('x')\nPY", True),
    (f"bash <<'SH'\nsed -i s/a/b/ {LOG}\nSH", True),
    (f"uv run python - <<PY\nopen('{COUNTERS}', 'w')\nPY", True),
    (f"cat > {LOG} <<'EOF'\nx\nEOF", True),
    (f"tee {LOG} <<'EOF'\nx\nEOF", True),
    (f"cat <<'EOF' | wc -l\n{LOG}\nEOF", False),
])
def test_a_heredoc_is_code_for_an_interpreter_and_data_for_the_rest(command: str, writes: bool) -> None:
    assert judged(command) == writes

# Defects

The defects log of this repository, of results and of reasoning. A defect seen gets an entry here
before any fix.

## Open

- The stop hook (`hooks/background_work.py`) covers only a subset of the background tasks it is for,
  a subset chosen by the agent and asked for by nobody. First it saw a task only when a process held
  the task's `tasks/*.output` open, so a running Monitor (which writes to sockets) did not count, and
  a session with a monitor going stopped unchallenged. The fix for that left out background agents
  of an ordinary (non-daemon) session, and the agent reported the gap as a known limit instead of
  covering it. Check: the hook counts every kind of task Claude Code can have in flight (background
  commands, monitors, agents, and any other kind), in every kind of session, each with a test, and a
  gap is closed, not reported as a limit.

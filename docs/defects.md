# Defects

The defects log of this repository, of results and of reasoning. A defect seen gets an entry here
before any fix.

## Open

- The stop hook (`hooks/background_work.py`) is not yet shown to see two kinds of background task
  in an ordinary (non-daemon) session: an MCP call moved to the background (an MCP task) and a
  Workflow run. Both run inside the Claude Code process, like an agent, and no file of their state
  has been found yet: an MCP call did not go to the background even with
  `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS=1` (RunPod `list-data-centers` returned at once), and a
  Workflow is not run without the user's opt-in. In a daemon session both are counted through
  `inFlight.tasks`. Check: start each in an ordinary session, see what it leaves, cover it with a
  test, and check the hook blocks while it runs and lets the stop through after.

## Fixed

- A commit with a failing test: `e79b410` (credible intervals) was committed by the same command
  that printed `1 failed, 29 passed`, so the result was read only after the commit. Check: the
  checks and the commit are separate steps, and the commit comes only after reading that they pass.
  Fixed in the commit after `e79b410`; the checks run three times, 30 passed each.
- The hook tests used real session ids (this session's and another's), so the hook under test saw
  the real background shells of a running session and blocked where the test wanted a pass; the
  test failed only while that session had something in the background. Check: tests use made-up
  session ids that no running session can have.
  Fixed in the commit after `e79b410`; the checks run three times, 30 passed each.
- `Beta.quantile` bisected to a fixed width of 1e-12, too coarse where the CDF is steep: for
  Beta(1, 0.0625) the 75% quantile is 1 - 2.3e-10, and the CDF at the result was off by 3e-5.
  Check: bisect down to adjacent floats; the interval property test covers small shapes. Then two
  more: the bisection returned the middle point, which could be the left end (CDF below q), not the
  smallest float with CDF >= q; and the test demanded the CDF at the quantile within 1e-6 of q,
  which no float can meet where adjacent floats differ in CDF by more (Beta(7, 0.0547), 1 - q =
  8.8e-13: 1.7e-6). Check: the quantile is the right end of the bracket, and the test checks the
  bracket (CDF of the float before < q <= CDF of the quantile), with that case as an example.
  Fixed in the commit after `e79b410`; the checks run three times, 30 passed each.
- The stop hook loads whole transcripts into memory. Looking for its last block it read the last
  4 MB, and the whole transcript when the block was not in them (71 MB in a long session); looking
  for the end of a background agent it read the session's transcript and every agent's transcript
  whole into one list. Check: the hook reads a transcript as a stream, backwards from the end for
  its last block (stopping at the first record that decides), forwards line by line for agents'
  ends, so its memory is bounded by one chunk and the longest record, whatever the transcript's
  size; a test shows the backward read stops at the deciding record.
  Fixed: `backwards` reads a transcript from the end in 1 MB chunks and the search for the last
  block stops at the first record that decides; `forwards` reads agents' transcripts line by line
  in one pass for all agents. On the 71 MB transcript of a long session: 4 MB of extra peak memory
  instead of 136 MB, 0.24 s instead of 0.42 s.

- The stop hook let a session stop with a monitor still running after it had done work. It blocked
  a stop once; the session then ran two commands and stopped again, and the hook let that stop
  through because `stop_hook_active` was true. Claude Code keeps `stop_hook_active` true for the
  whole continuation after a block, work done in it included, so "a stop after a block" let through
  every later stop of the continuation, not only the stop that comes straight after the block with
  nothing done. Check: a stop is let through only when the session has used no tool since the last
  block by this hook; after any tool use, a stop with a task in flight is blocked again.
  Fixed: a stop with `stop_hook_active` goes through only when the transcript, read back to this
  hook's last block, shows no tool call of the session (an agent's calls do not count) after it.
  The left session's stop of 16:00:04, replayed with its monitor running, is now blocked.

- The stop hook (`hooks/background_work.py`) covers only a subset of the background tasks it is for,
  a subset chosen by the agent and asked for by nobody. First it saw a task only when a process held
  the task's `tasks/*.output` open, so a running Monitor (which writes to sockets) did not count, and
  a session with a monitor going stopped unchallenged. The fix for that left out background agents
  of an ordinary (non-daemon) session, and the agent reported the gap as a known limit instead of
  covering it. Check: the hook counts every kind of task Claude Code can have in flight (background
  commands, monitors, agents, and any other kind), in every kind of session, each with a test, and a
  gap is closed, not reported as a limit.
  Fixed: the hook counts a task in flight from Claude Code's state of a daemon session
  (`inFlight.tasks`, every kind), from the session's running tool shells (background commands and
  monitors, wherever they write), and from the session's background agents (`subagents/*.meta.json`
  not marked `finished`, with no end written down after their last message, so a resumed agent
  counts again and one stopped by TaskStop does not). Each with a test; checked live on a monitor of
  a daemon session, a background command and a background agent of an ordinary session. MCP tasks
  and workflows of an ordinary session: the open entry above.

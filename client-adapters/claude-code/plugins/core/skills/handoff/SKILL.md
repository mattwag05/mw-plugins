---
name: handoff
description: "Catch up on or hand off work: write HANDOFF.md so a fresh session can continue from files alone, or resume paused work by rechecking the handoff and deciding continue or DROP. Use when context is long, work pauses, or the human says catch up, hand off, or continue."
---

# Handoff

Goal: leave state in a file a new session can continue from. To resume work, go to `## Resuming ("catch up")`.

## Should you hand off? (decide first)

- The next step is small and the context is still clear: continue, write nothing.
- The next phase is unrelated, or context is long and noisy: write a handoff, then start a fresh session.
- A side job needs only a few paths and a done-check: give it to a subagent.

## Steps

1. Get the facts by command: `git status --short`, `git log --oneline -5`, `ls`, and the project's `verify` (if none exists, run its documented test, lint or build and say `verify` is missing). Record the real results.
2. Write `HANDOFF.md` in the project root with these headings, in order:
   - `## Goal` (one sentence)
   - `## Done-check` (the exact command or file test that proves the task is finished)
   - `## Done so far` (each item with evidence: a path, commit hash, or command and result)
   - `## Next` (numbered; step 1 startable at once)
   - `## Open gates` (failing checks, open decisions, actions needing approval; or `none`)
   - `## Read first` (paths to open, one per line)
   Put the date and time on line 1. Record every branch, worktree, PID or temp path you started, by its exact name.
3. Point, do not paste. Give a path (and line range) or the command that prints it, never file contents, logs, or diffs.
4. Keep it under 400 words. Remove secrets: no keys, tokens, passwords, or personal data.
5. Run `wc -w HANDOFF.md` and `ls` on each path under `## Read first`. Fix any that fail.
6. Tell the human the path and that a fresh session starts by reading it.

State only what you verified; write `unverified` otherwise. Push or merge follows `../ship-ready/SKILL.md`; a deploy or force push goes under `## Open gates`.

## Resuming ("catch up")

A handoff was true when written. Recheck every claim before acting on it.

1. Read `HANDOFF.md` if it exists. Recheck each claim (branch, commit, check result) by command and note any that changed.
2. Run `git fetch` (skip if `git remote` prints nothing). `<base>` is `origin/<default>`, or the local default branch with no remote. Test whether the work is still needed:
   - merged: `git branch -a --merged <base>` lists the branch;
   - fixed another way: rerun the done-check on `<base>`;
   - superseded: a newer branch or PR covers the same goal.
3. If any of these holds, write `DROP:` and the command output that proves it. You may close this work's stale PR and delete a branch this work created. A force push still needs the human's approval.
4. Clean up only what the handoff records by name (a path, branch, PID or worktree). Never select by port number or name pattern.
5. If the work is still needed, before a rebase run `git diff HEAD...<base> -- <files you touch>`. Name any change that breaks your plan's intent (a renamed function, a changed rule), not only text conflicts.
6. End with four lines:
   - `What this is:` one sentence.
   - `Where it stands:` branch, last check result.
   - `What is left:` one to three items, or `nothing (DROP)`.
   - `Next step:` one action.

## Done when

- Writing: `HANDOFF.md` has all six headings, every `## Read first` path exists, and `wc -w HANDOFF.md` is under 400.
- Resuming: each handoff claim was rechecked by a command, the reply says DROP with evidence or names the next step, and it ends with the four lines.

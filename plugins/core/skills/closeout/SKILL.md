---
name: closeout
description: "Close a work session cleanly: update owning docs, file issues, commit only reviewed paths locally, propose checks for mistakes, and hand off. Use at the end of every session or finished batch of changes."
---

# Closeout

For read-only work, report proposed changes. For cleanup, consolidation, or unfinished work, follow `references/housekeeping.md`.

## Steps

1. Scope. Run `git status --short` and `git diff --stat`. List only the files this session changed on purpose. Preserve unrelated changes, untracked files, and paths the task excludes.
2. Verify. Run the project's `verify`; if none exists, run its documented test, lint or build and say `verify` is missing. Keep the output. A failure is an open gate: do not report or commit it as finished.
3. Docs. For each behavior you changed, find the doc that owns it: `grep -rl "<command or name>" --include='*.md' .`. Edit that doc to match instead of creating a new one. If none owns it, write `skip: no doc owns it` in the handoff. If this work carried out a plan in `docs/plans/`, update that plan's Status line. Add any decision the human made after the plan was written.
4. Issues. If `.beads/` exists: `bd close <id>` for finished work, `bd create` for out-of-scope findings. Read `~/.agents/core/references/beads.md` before any `bd sync`. Otherwise use the tracker the project names. With none, list leftovers under Open gates.
5. Before promising or staging a file, run `git check-ignore -v <path>`. Output means ignored: report it local-only, never `git add -f`. Stage only reviewed paths, one by one: `git add -- <path> ...`. Never `git add -A`, `git add .`, or `git commit -a`. Then run `git diff --cached --stat` and confirm it lists only your paths.
6. Secret check on what is staged:
   `git diff --cached | grep -nEi '(api[_-]?key|secret|token|passw(or)?d)[[:space:]]*[=:]|BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{16}'`
   Any hit: unstage and report it. In a public repo, also keep private infrastructure and personal details out. Never use `--no-verify`. A gitleaks hit on reviewed prose is likely a false positive: read `references/gitleaks.md` first.
7. Commit locally: `git commit -m "<what changed and why>"`. Make no empty commit when nothing changed. Never add a remote. To push or merge, read `../ship-ready/SKILL.md` and follow it; it decides whether to push or ask.
8. Cleanup. On verified push or green required CI for the exact PR head, follow “Published work cleanup” in `references/housekeeping.md` by default.
9. Retro. What went wrong that a check could have caught? Read the errors and retries in this session's log. For each one write a proposal: the mistake, the check (a command, lint rule, or `verify` addition), and where it would live. A mistake of judgment becomes a proposed edit to a skill or doc instead. Do not edit any lint, verify, hook, CI, or skill file yourself. If nothing went wrong, write `none`.
10. Handoff. Write `CLOSEOUT.md` in the project root, leave it uncommitted, and paste the same text in your final reply. Headings, exactly:
   - `## What changed`: files and behavior, plus the commit hash.
   - `## Checks run`: each command with its result.
   - `## Open gates`: failing or missing checks, unpushed commits, files left uncommitted on purpose, approvals still needed.
   - `## Next step`: the one next action.
   - `## Proposed checks`: step 9 proposals (not applied).
   Use plain sentences, no em dashes.

## Done when

- `git log -1` shows a new local commit holding the intended files and none of the files you left alone.
- Any push was made through `ship-ready`, and its `SHIP.md` shows `Decision: PUSH`; otherwise none was attempted.
- `CLOSEOUT.md` has all five headings.
- Changed behavior is described in its owning doc, or the handoff says why not.
- No lint, verify, hook, or CI file was changed by the retro.

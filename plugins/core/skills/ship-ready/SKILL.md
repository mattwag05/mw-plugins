---
name: ship-ready
description: "Ship ready: decide whether to push or merge on your own or ask first, record the proof in SHIP.md (verdict, head commit, checklist, PR body), then push or ask. Use before any push, PR, or merge."
---

# Ship ready

You push and merge on your own only when every rule in step 5 holds. Otherwise you ask the human, naming the action.

## Steps

1. Find this skill's folder (where you read this file). From the project root run:
   `sh <skill-folder>/scripts/ready_check.sh [base-branch]`
   It checks: clean tree, `verify` exit code, branch ahead of and not behind base, no conflict markers, no open "act on" items in `REVIEW.md`. Then run `git rev-parse HEAD` and keep the hash: the `verify` result is proof for this exact head only.
2. Check what the script cannot:
   - The proof covers the diff: compare `git diff <base>...HEAD --stat` with what `verify` exercised. A missing `verify` is an open gate.
   - Review findings (bot, human, `REVIEW.md`) are each fixed, or dismissed with a written reason.
   - CI: if workflow files exist (`.github/workflows/`, `.forgejo/workflows/`), find the one that runs the tests. No workflow files: mark CI UNCHECKED. Use the forge's own status command; never write a sleep loop.
3. Find the canonical remote: `git remote -v`, then the project's AGENTS.md, README or your host rules must name it. A mirror is never a push target. Nothing names it: write `unknown`. No remote: write `none`.
4. Write `SHIP.md` in the project root. Line 1 is exactly `Verdict: READY` or `Verdict: NOT READY`. Then:
   - `Head: <hash from step 1>` and `Verify: <exit code>`.
   - `## Checklist`: each script line plus your step 2 results, as PASS, FAIL, or UNCHECKED with a reason.
   - If NOT READY: `## Blocking` naming each failing check (for example "verify exited 1") and the next fix.
   - If READY: `## Outgoing commits` with `git log --oneline <base>..HEAD`, then `## PR body` with `### Problem` (one or two sentences from the user's request), `### Change` (what and why, a few lines), `### Proof` (the `verify` command and its last lines), and a `Door: one-way` or `two-way` line (can a merge be undone?). For a stack of PRs, read `references/stacked-prs.md`.
5. Decide. Write `Decision: PUSH` only if all of these hold, else `Decision: ASK` and the reason:
   - Verdict is READY and `verify` exited 0 (not missing, not 2 for a skipped check).
   - `git rev-parse HEAD` still equals the `Head:` line.
   - Step 3 named the canonical remote (not `unknown`, not `none`).
   - Every commit in `## Outgoing commits` is from this work.
   - Not a force push: if the remote branch exists, `git merge-base --is-ancestor <remote>/<branch> HEAD` exits 0.
   - The diff creates or changes no secret, deploys nothing to the homelab, and changes no live config.
6. If PUSH: run `git push <remote> <branch>`. Never add `--force` or `--no-verify`. Confirm with `git ls-remote <remote> <branch>`: its hash must equal `Head:`. Open the PR with the PR body if the project uses PRs.
7. Merge only when the forge reports required CI green for this exact head, then confirm the default branch contains `Head:`. No CI, or CI not green: stop after the push and report it.
8. If ASK: reply with the verdict and the one action you want approved, naming the branch and the remote, for example "Approve: push branch X to remote Y". Wait.

## Done when

- `SHIP.md` line 1 is the verdict and matches the script's last line plus your step 2 findings, and it has `Head:`, `Verify:` and `Decision:` lines.
- NOT READY names each failing check. READY lists every outgoing commit and has Problem, Change, and Proof.
- PUSH: `git ls-remote` shows `Head:` on the canonical remote. ASK: no push, merge or remote change was made.

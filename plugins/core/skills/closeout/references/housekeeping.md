# Housekeeping, records, and memory

Read this when closeout includes cleanup, consolidation, memory updates, or unfinished Git work. It keeps the rules of the retired `session-closeout` and `project-housekeeping` skills. Nothing here allows a push, deploy, restart, or config change.

## Scope

1. Work on one bounded target: the project or repository at hand. If you were started at a home or workspace root with no clear project, ask which one.
2. Inventory before changing anything. For each repository: `git worktree list`, `git status --short`, `git diff --cached --stat`, `git log --oneline @{u}..HEAD`. Note which changes are this session's and which are someone else's.
3. A read-only audit or plan mode allows recommendations only. List proposed changes and uncertain items, and stop.

## Records and memory

- Correct a stale fact only from current evidence (code, a command, a live read-only check).
- Put the fact in the record that already owns it. Merge verified duplicates into that record, keep any unique content, and fix incoming links and indexes. Keep pointer-only instruction files as pointers.
- Keep operative rules short. Put incident detail in a reference file and link it.
- Follow each memory system's own write rules. If you lack permission to write memory, propose the note and ask. Never store credentials, patient data, or session transcripts. A private memory does not belong in a public repo.
- Do not invent a lesson on a run where nothing was learned.

## Cleanup

- Age, a `.bak` suffix, an AI-looking name, or being git-ignored does not prove a file is disposable. Check its contents, who reads it, and whether it can be rebuilt.
- Remove a proven-disposable file recoverably: `/usr/bin/trash` or a named quarantine folder outside the repo. For a tracked file, first confirm its contents exist in a reachable commit. Report the original path and the recovery path.
- Ask before touching backups, unique data, ignored secrets, active worktrees, runtime state, or files with unclear owners. Never prune backup stores, volumes, service identities, or databases. Never run `git clean`, a broad recursive delete, or a cache prune.
- Report reclaimed space only after a real deletion, measured with `du`. Moving files to quarantine reclaims nothing.
- Do not rewrite working code for looks.

## Published work cleanup

1. When a push succeeds or required PR checks pass, record the exact commit from that event and confirm it is the local branch tip. For CI, check the PR head rather than a merge-result SHA or a previous run. Keep a worktree needed for review, follow-up work, or a running job. In a controller-owned ephemeral checkout, leave cleanup to the job controller after publication. The inference step must preserve work needed by later gates.
2. From outside the linked checkout, verify agent ownership, no active task or build, and the canonical remote and default branch from project bindings. Inventory ignored paths with `git status --porcelain=v1 --untracked-files=all --ignored=matching`. Name only build outputs, dependency trees, logs, and scratch files that this task created and can rebuild or recover. Keep unknown ignored files, shared caches, secrets, and user data. A directory name alone does not prove ownership.
3. From a stable checkout, invoke the helper bundled with this skill. Use a private, local, same-filesystem recovery directory outside all checkouts and cloud-synced folders. Repeat `--artifact` for every verified ignored path inside the worktree. Omit it when there are none.

   ```sh
   python3 "$closeout_skill/scripts/retire_worktree.py" \
     --repo "$repo" --worktree "$worktree" --branch "$branch" --head "$published_head" \
     --remote "$canonical_remote" --default-branch "$default_branch" \
     --quarantine "$local_recovery_dir" --artifact .build
   ```

   If the verified push or PR uses a different branch name on the canonical remote, pass it as `--published-branch`. The helper checks live refs, the registered worktree, and open files with `lsof`. It keeps named artifacts in recovery and requires the exact tip on the canonical publication branch or in the canonical default branch history. A failed check leaves cleanup deferred. If interrupted, inspect the reported recovery directory and Git registration before retrying.
4. Record the removed local ref and worktree, the recovery path, and any pending cleanup. Remove task-owned scratch files outside the checkout recoverably using the existing cleanup rules. For a main checkout, retain the checkout itself. Switch to an existing safe branch only if idle and clean, recheck the exact published tip from the canonical forge, then retire the task branch locally. Keep the existing approval gates for remote changes. Do not run a broad clean, prune, or shared cache deletion.

## Unfinished Git work

- Commit only work you understand and that is finished, in coherent groups. Do not adopt or finish someone else's changes.
- Keep the human's staged selection. If one file mixes your change with another's, ask.
- Never reset, stash, discard, rebase, amend, or rewrite history just to get a clean status.
- Outgoing commits older than this session are the human's call: list them (`git log --oneline @{u}..HEAD`) and say a push would carry them.

## Report

End with: records updated, items removed and their recovery paths, space reclaimed, checks run, commit hashes, work left uncommitted or unpushed, local-only memory notes (listed apart from published records), and items still needing a decision.

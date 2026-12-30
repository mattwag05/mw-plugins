# Reading a Forgejo commit's checks

After a push or a question about a commit, query the canonical Forgejo repository. Give the full commit, each workflow result and any failed job or verified step. Keep credentials and log content private.

1. Get the exact commit with `git rev-parse HEAD` or resolve the requested ref. Use the canonical repository name without its owner or a URL.
2. Run `vaultctl checks REPO FULL_SHA` or use the vault's `checks` operation. It uses the registered read-only receiver. The token stays in the broker. Never read it into a shell or create a curl configuration file.
3. Check every matching workflow. A waiting or running workflow is pending. A skipped, cancelled or missing run does not establish success. Check again when an active run should have finished. Inspect the project's workflow triggers if the response is empty. `more_history` means the result does not cover every page.
4. For a failure, report the failed job returned by the broker. Verify the step from the matching workflow definition if it has only one possible failing step. Otherwise report that the step is unconfirmed. An operator can inspect the trusted Actions UI without copying private logs into a model. Do not equate a failed job with a confirmed cause.
5. If the receiver is missing, disabled or unavailable, report the check as unverified. Do not bypass the broker. A project with no workflow definitions has no Actions checks.

## Interpreting runs

The broker reads paginated `actions/runs` and matches `commit_sha`. It uses the run's `status` and `workflow_id`. The commit status endpoint may be empty when workflows exist. A tasks query also misses unclaimed work. Check the workflow path on the exact commit before concluding there is no CI.

A truncated log can indicate an interrupted runner. A failed upstream checkout can reflect a temporary DNS problem. Use the owning system to tell those cases apart before considering a rerun. A later post-job cleanup step does not establish which earlier step failed.

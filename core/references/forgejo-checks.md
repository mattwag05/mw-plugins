# Reading a Forgejo commit's checks

After you push to one of Matt's Forgejo repos, or when Claude asks how a commit's checks went, look the runs up yourself. Do not hand the lookup back or tell anyone to open the web UI.

Report the commit, each run's result and any failed step. Nothing else, and never the token.

## Token

`get-secret "Homelab - Forgejo mac-ci-readonly"` (vault-serve). The read-only token is enough to read runs, jobs and logs. Put it in a mode-600 `curl -K` file:

    CFG=$(mktemp) && umask 077
    T="$(get-secret 'Homelab - Forgejo mac-ci-readonly')"
    printf 'header = "Authorization: token %s"\n' "$T" > "$CFG" && unset T && chmod 600 "$CFG"

Never print, log or pass the token on, and never put it in a command line or a URL.

Base URL: `https://forgejo.tail6e035b.ts.net/api/v1`. Anonymous calls return 403 instance-wide.

## Runs for a commit

    GET /repos/matthewwagner/<repo>/actions/runs?page=1&limit=50

Match the commit on `commit_sha` (verified 2026-12-29). Runs come back newest-first, and each run has `status` (`failure`, `success`, `cancelled`, `skipped`, `waiting`), `workflow_id` (the `.yml` filename) and `prettyref` (a branch, `#N` for a PR). There is no `conclusion` field.

Two things that look right and are not:

- `GET /repos/<o>/<r>/commits/<sha>/status` returns `state: ""` and `statuses: null` for a repo with no workflows. That means no checks, not pending ones.
- `/actions/tasks` lists only jobs a runner has claimed, so a queued run is invisible there. Use `/actions/runs` to see `waiting`.

Paging needs `page` as well as `limit`: `?limit=20` alone is silently ignored and returns the whole history.

## The failed step

Run-level status does not name it. Two more calls do:

    GET /repos/matthewwagner/<repo>/actions/runs/<run_id>/jobs
    GET /repos/matthewwagner/<repo>/actions/jobs/<job_id>/logs

The jobs call returns one entry per job, each with its own `status` and `name`. Report the failed job by that name. The logs call returns the job log as plain text (200), and the log is where the failing command shows.

What the log gives you, verified across failure runs on 2026-12-29:

- `⚙️ [runner]: RUN exit status <n>` marks the step that exited non-zero. The error text sits just above it.
- `⭐ Run Main <step>` names a step only when that step is a `uses:` action. A `run:` step gets no such line.
- `🏁 Job failed` ends the job, and the line after it repeats the job name and failure.
- A `⭐ Run Post <step>` line usually follows the failure, because post steps still run. Do not read the last `⭐` line as the failed step.

So: name the failed job from `/jobs`, and quote the failing line from the log. If the line does not name a workflow step, match it to a step in the workflow file (`GET /repos/<o>/<r>/contents/.forgejo/workflows/<file>?ref=<sha>`, base64 decode `.content`).

## Two known signatures

Read the log tail before diagnosing. Two failure shapes on this instance are not regressions, and both come from `OPERATIONS.md`, not from a run I checked:

- A job whose log truncates mid-execution, with no `🏁` line, was killed by a runner interruption. Say it needs a rerun rather than diagnosing it.
- A checkout step failing after about 40 seconds with `Could not resolve host: data.forgejo.org` is the upstream DNS flake behind the Tailscale resolver. Sibling workflows usually pass on the same commit. It self-recovers in about 10 minutes.

A `cancelled` run is a different thing: its job log ends with `🏁 Job failed` and then `context canceled` (run 2773 on `homelab`, 2026-12-16). Say the run was cancelled, not that it failed a step.

## When there are no runs

A fresh push can sit `waiting` while the runner picks it up. If the commit has no run at all and the repo has no `.forgejo/workflows/`, say the repo has no CI. Do not write a sleep loop.

Full operational detail, including the runner setup: `~/Projects/homelab/mac-extras/forgejo-ci/OPERATIONS.md`.

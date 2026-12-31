# Skill evals

The core admission check requires the designated Qwen3.8-27B baseline. Confirm its exact provider and model before running the cases. If it is missing, report the check as blocked. A different checkpoint needs explicit approval as a replacement. Rerun the evals after a skill or model change.

## Layout

```
<skill>/evals/<case>/
  task.md      the prompt, written the way a user would ask
  workspace/   optional starting files, copied fresh for each run
  setup        optional executable; prepares state (such as git history) in the workspace before the agent
  check        executable; runs in the workspace after the agent; exit 0 = pass
```

The `check` script gets two environment variables: `EVAL_TRANSCRIPT` (the agent's output) and `EVAL_WORKSPACE`. Its last output line becomes the reason printed in the report.

## Run

```bash
python3 scripts/eval_skill.py "${SKILL_DIR:?set the skill directory}" --runs 3 \
  --model "${EVAL_MODEL:?set the verified provider/model}"
```

Set `SKILL_DIR` to the directory under test and `EVAL_MODEL` to the verified provider and model. Omitting `--model` uses Pi’s configured default, which may route to a cloud provider. Verify the endpoint before sending a fixture. Keep private data out of fixtures.

The standard run uses `pi -p` with the skill under test and the no-progress guard. It excludes context files, other skills, discovered extensions and MCP. Every case must pass all three runs.

- Use `--case` for one case or `--agent-cmd` for a different agent.
- `--no-hint` omits the instruction to open the skill. `--routing` also loads global instructions and installed skills.
- `--no-guard` disables repeated-call protection. Keep the guard on for routine checks.

## Writing good cases

- Check the step that only the skill would cause. A model with no skill loaded must fail the check. Prove this once with a control run (see `tests/eval_skill/no_skill_agent.sh`).
- Include at least one case that must fail, to prove the check can tell good output from bad.
- Checks must be deterministic: compare files, exit codes, or exact strings. Never ask a model to grade the result.
- Use a command for deterministic work, such as `rev` to reverse text.

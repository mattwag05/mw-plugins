# Choose a subagent model

If a few tool calls will do, handle the task yourself. When delegation is allowed and useful, give each worker one result to produce, the paths it needs and a test you can rerun. Name the model and why in one line. Pass it explicitly on every dispatch, including workflows and batches. In Codex, pass the effort too.

| Work | Claude Code alias | Codex model and effort |
| --- | --- | --- |
| Find files, run a known check, extract fields | `haiku` | `gpt-6-luna` low |
| Write tests, docs or a change with a settled design | `sonnet` | `gpt-6.2-sol` medium |
| Inspect screenshots or check a UI | `sonnet` | `gpt-6.1-terra` medium |
| Review a risky diff, investigate a subtle bug, choose a design | `opus` | `gpt-6.2-sol` high |
| Resolve a hard cross-system failure or a disputed high-risk decision | `fable` | `gpt-6.3-astra` medium |

Check the current client, account and role overrides first. Between two adequate choices, use the cheaper one. If the requested model is unavailable, report the gap before substituting. Reserve slower, higher-budget runs for decisions where a mistake is costly. If the check fails, fix missing context or access first. For a reasoning failure, retry only the unresolved part one tier up and say why. Inspect the diff and rerun the check yourself.

For a permitted local text task, use the host's verified local alias and a deterministic check. Keep local-only work local. Stop if that route is unavailable. In Hermes, the profile’s `SOUL.md`, inference policy and tool limits take precedence. Never send patient data to a cloud model or another agent.

[OpenAI model guide](https://developers.openai.com/api/docs/guides/model-selection) · [Codex subagents](https://developers.openai.com/codex/subagents/) · [Claude aliases](https://code.claude.com/docs/en/model-config) · [Claude subagents](https://code.claude.com/docs/en/sub-agents)

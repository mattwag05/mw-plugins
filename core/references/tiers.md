# Model tiers for subagents

Before delegating, check whether a handful of tool calls would do. If so, do it yourself. Otherwise choose the model for each subagent deliberately and pass it explicitly; never let one inherit yours by default. This holds for subagents started from workflows and parallel batches too.

| Work | Claude | OpenAI | Local |
| --- | --- | --- | --- |
| Mechanical: search, run a script, gather facts, reformat | Haiku | gpt-6-luna, low | Qwen3.8-27B-Splash |
| Building: settled design, tests, docs, routine refactors | Sonnet | gpt-6.1-terra, medium | Qwen3.8-27B-Splash |
| Judgment: design, security, subtle bugs, reviewing agents | Opus | gpt-6.1-sol, high | cloud tier |
| Hardest, rare | Fable | gpt-6-astra, low first | cloud tier |

- When a task sits between two tiers, pick the cheaper one.
- If the result is clearly not good enough, re-dispatch one tier up and say you did.
- Each time you dispatch, say in one line which model you chose and why.
- Give the subagent the goal, the file paths, and the done-check. Check its artifacts, not its report.
- Hermes profiles: your SOUL.md rules on inference and delegation override this table.

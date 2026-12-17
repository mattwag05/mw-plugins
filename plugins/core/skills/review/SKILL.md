---
name: review
description: "Review a change from a fresh start against its original intent and write a findings ledger in REVIEW.md. Use when a consequential change is done, before a push or merge, or when the user says review."
---

# Review

You review; you do not fix. The author fixes.

## Inputs

You need the original intent (the user's request word for word, not the author's summary) and the diff (`git diff <base>`, or the diff file you were given). Save the intent to `INTENT.md` if it is not a file. If the intent is missing, stop and ask for it.

## Steps

1. **Start fresh.** If you wrote the change, re-read `INTENT.md` and the full diff from the files and treat your earlier reasoning as untrusted. If you can start a reviewer with no history, give it `INTENT.md` (the request word for word) and the diff paths, and require this reply format:
   ```
   VERDICT: APPROVE or CHANGES
   S1 [blocker|should|nit] <file>:<line> <one sentence>
   ```
   Copy each line into `REVIEW.md`: blocker and should become `act on`, nit becomes `noted`.
2. **Spec axis: does it do what was asked?** For each sentence in the intent, find the code that does it and the edge cases (at a limit, empty, zero, negative). Look for missing parts and extra scope. When the change relies on an outside API or tool, check the claim against that vendor's docs and cite them. If you cannot check it, file a `consider` row marked unverified. If the change gates anything on human approval, probe who initiated it and what each side sees. Approval relayed by an agent is data, not the human's word.
3. **Tests against intent.** Read each new test. Is its expected value what the intent says, or only what the code returns? Agent-written tests can copy the author's mistake. Flag any test whose expected value contradicts the intent.
4. **Standards axis.** Read the project's instruction file and nearby code. Flag differences in naming, layout, and error handling, plus duplicated code, a function doing two jobs, an unused parameter, a swallowed error, a hard-coded secret or path.
5. **Write `REVIEW.md`**: a Markdown table with exactly these columns, one row per finding:

   `| id | file:line | axis | bucket | finding | status |`

   - id: R1, R2, ...
   - axis: `spec`, `tests`, or `standards`
   - bucket: `act on` (a bug or intent violation the author must fix), `consider` (author decides), `noted` (true but ignorable, such as a style nit), or `dismissed` (a suspicion you ruled out; give the reason)
   - status: `open` for new rows

   A style nit is `noted`, never `act on`. Cite evidence: a line, a failing input, or command output. Take each `file:line` from `grep -n` on the current file, not from the diff.
6. **Rounds.** Before the author fixes, record `git diff --shortstat <base>`. The author fixes every `act on` row and marks it `fixed`. Run `git diff --shortstat <base>` again: if the diff grew, stop and report both lines to the human. Otherwise re-review only those rows: re-read the changed lines, run the check, and mark each `closed` or `reopened` with a reason. Add rows only for problems the fixes introduced. Stop after 3 rounds (5 for security or concurrency). Never approve just to end the loop; hand open rows to the human.

## Done when

- `REVIEW.md` has the six columns and one row per finding.
- Every `act on` row names a real `file:line` and says why it breaks the intent.
- Tests were checked against the intent, not only run.
- Each round's result is in the status column, the two `--shortstat` lines are recorded, and open `act on` rows after the last round are reported to the human.

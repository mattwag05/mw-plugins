# Provenance

- mattpocock/skills @ 5863806, skills/engineering/tdd/SKILL.md, MIT: red before green; one behavior per cycle (not all tests first); test at the public entry point; anti-tautology rule (expected values from an independent source); single test file often, full suite once at the end.
- poteto/plugins pstack @ 74dd229, feature and refactoring playbooks, MIT: failing check committed first and guardrail idea for refactors (tests before changing structure).
- kunchenguid/kun @ d87b129, no license: idea only, no text copied: before a refactor add guardrail tests that pass on the current code first; agent-written tests can copy the agent's own misunderstanding.
- Plan decision D10 (mw-plugins core plan): expected values come from outside the agent's reasoning.

Adapted for small models: the seam-agreement dialogue with the user reduced to naming one public entry point; "seam", "tracer bullet", and "horizontal slicing" replaced with plain wording; mocking guide and glossary lookups dropped; explicit single-file test command named; refactor path made a numbered list.
- kunchenguid/no-mistakes @ 91d52d7, skills/no-mistakes/SKILL.md, MIT: independent oracle for expected values, and naming a plausible wrong behavior the test rejects (as a one-line comment here).

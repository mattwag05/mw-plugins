# Provenance

- Private homelab operations policy (author's own document, not published): only generic rules were taken: the owning record beats copied lists, evidence over "it's running", source-specific backup and proven restore before change, capture then `trap restore EXIT` and re-read for reversible experiments, acceptance by real behavior, batch restarts, never clear identity-bearing state (restore it), test alerts on a test channel, named approval for each live write. All hostnames and infrastructure specifics were left out.
- Authority and reversible-experiment rules also appear in core/AGENTS.md.

Adapted for small models: the restore pattern is a runnable subshell snippet that prints a fixed `RESTORED: identical` line; backup is a named command with a `cmp` check; acceptance output must be quoted in the final reply.
- Own pilot finding (mw-plugins-private phase 7 pilot findings, P6, 2026-11-15): the baseline reads live settings (provider, model, flags) from the running system or its settings store, not code or env defaults.
- mw-plugins core/AGENTS.md before 2026-12-17 (Evidence section): prove the instrument with fault injection, `curl -fsS`, show each new check failing once, verify alerters by delivery. Moved here when the core was cut down; the guard-hook-fails-closed rule added at the same time.

# Gitleaks false positives

The global pre-commit hook runs the secret check above plus gitleaks, and `--no-verify` is never the answer.

A gitleaks hit on reviewed prose or a JSON key is a false positive, not grounds to bypass. JSON, HTML and YAML cannot carry a trailing `# pragma: allowlist secret` without breaking the file, so add a repo `.gitleaks.toml` instead: `[extend] useDefault = true` plus a `[[allowlists]]` block whose `paths` name the exact files.

- Gitleaks discovers that file on its own. `.gitleaksignore` is not read under `--staged`.
- Anchored `^...$` path regexes failed to match where unanchored ones worked (8.30.1).
- Scope to files, never a directory.
- Prove the scope before committing: a real private key must still fail the scan in an ordinary file and in a new file inside the allowlisted folder.
- Read the flagged lines first; "the hook is noisy" is not a finding until you have looked.

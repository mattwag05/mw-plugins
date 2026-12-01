# Pippin

Use [Pippin](https://github.com/mattwag05/pippin) for Apple mail, calendar, reminders, contacts, notes, memos, messages, audio, browser work, and diagnostics.

`mcp.json` starts `pippin mcp-server` for clients that support Agent Plugins v1, preferring `~/.local/bin/pippin` (the path `make install` uses, which keeps macOS permissions across upgrades), then Homebrew. Desktop apps such as Claude Desktop and Cowork do not inherit your shell `PATH`, so the plugin looks in those places itself. The generated Claude Code adapter exposes the same server through `.mcp.json`.

## Skills

- `pippin-cli` documents MCP use, command-line fallback, response envelopes, permissions, and command syntax.
- `pippin-release` contains the release procedure for the Pippin repository and Homebrew tap.

## Requirements

- Pippin installed with `make install` (`~/.local/bin/pippin`) or Homebrew.
- macOS privacy permissions appropriate to the requested data.
- Mail.app open for mail commands.

Run `pippin doctor` to inspect dependencies and permission state.

Cloud clients (Claude Duet, cloud Cowork sessions, claude.ai) cannot start a local server. Use `pippin remote setup` and add its URL as a custom connector; see [remote access](https://github.com/mattwag05/pippin/blob/main/docs/remote-access.md).

# Changelog

## Unreleased

- Render an existing resume packet as Markdown via MCP or CLI with priority steps, acceptance criteria, readiness, and freshness. The JSON and snapshot contracts are unchanged.

## 0.2.0

- Added deterministic readiness findings over caller-supplied facts and evidence links.
- Added explicit snapshot and file-fingerprint comparison; no filesystem reads.
- Added review-only candidate resume packets with prioritized pending steps.
- Retained schema 1, revision history, and all six 0.1 tools.
- Expanded local regression tests and real MCP client coverage.

## 0.1.0

- Initial offline handoff state, immutable-by-value revisions, diff and fast-forward merge.
- Compact/full Markdown, bounded input/output, CLI and MCP stdio.

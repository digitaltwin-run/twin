# Ticket 022: Add CLI --version introspection to twin-standard

- **ID**: ticket-022
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-26

## Goal and scope

Add `--version` introspection to `twin-standard` (`src/twin_standard.py`) reporting `STANDARD_VERSION` and installed package metadata (`PYTHON-DIST-002`).

## Acceptance criteria

- [x] AC-01: `twin-standard --version` exits 0 and reports source version and installed metadata; `PYTHON-DIST-002` warning cleared.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

# Ticket 020: Close landed adoption tickets ticket-014 and ticket-015

- **ID**: ticket-020
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-25

## Goal and scope

Both `ticket-014` (PR #20, `1405ca9`) and `ticket-015` (PR #21, `858744e`) already
landed on `main`, yet remained `IN_PROGRESS`. The governance gate therefore fails
every pull request (including `#23` and `#24`) with `GOV-SYNC-001`:
`Atomic standard adoption must resolve to exactly one active ticket`.
Mark both landed tickets `DONE` / `CLOSED` while preserving their history verbatim.

## Acceptance criteria

- [x] AC-01: `project/ticket-014/README.md` and `project/ticket-015/README.md` marked `DONE` / `CLOSED` with history preserved.
- [x] AC-02: `./project/governance-check.sh --actor ci` passes cleanly with zero `GOV-SYNC-001` errors.

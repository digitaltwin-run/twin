# Ticket 021: Restore twin-standard console entry point in pyproject.toml

- **ID**: ticket-021
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-26

## Goal and scope

Restore `[project.scripts]` entry `twin-standard = "twin_standard:main"` in `pyproject.toml`, which was overwritten with `"0.20.35"` in commit `858744e5` during `new-project 0.20.35` adoption (`PYTHON-DIST-002`).

## Acceptance criteria

- [x] AC-01: `pyproject.toml` declares `twin-standard = "twin_standard:main"`, matching `def main(...)` in `src/twin_standard.py`.
- [x] AC-02: `wellman check` no longer reports `PYTHON-DIST-002`, and `pytest` + `./project/governance-check.sh` pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

"""Tests for twin-standard CLI --version introspection."""

from __future__ import annotations

import pytest

from twin_standard import STANDARD_VERSION, main


def test_cli_reports_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    out = capsys.readouterr().out.strip()
    assert out.startswith(f"twin-standard {STANDARD_VERSION} (installed: ")

"""Tests for twin-standard CLI --version introspection."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import unittest

from twin_standard import STANDARD_VERSION, main


class CliVersionTests(unittest.TestCase):
    def test_cli_reports_version(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            with self.assertRaises(SystemExit) as exc:
                main(["--version"])
        self.assertEqual(exc.exception.code, 0)
        self.assertTrue(buf.getvalue().strip().startswith(f"twin-standard {STANDARD_VERSION} (installed: "))


if __name__ == "__main__":
    unittest.main()

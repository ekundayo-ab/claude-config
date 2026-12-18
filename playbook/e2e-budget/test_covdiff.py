"""covdiff.py: lists blocks only the browser profile covers; exit 0 when none."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("covdiff.py")
BROWSER = """mode: set
app/pay.go:10.2,14.3 3 1
app/pay.go:20.1,22.5 1 1
app/pay.go:30.1,31.2 1 0
app/wallet.go:5.1,9.2 2 1
"""


def run(browser: str, lower: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as d:
        b, lo = Path(d, "b.out"), Path(d, "l.out")
        b.write_text(browser)
        lo.write_text(lower)
        return subprocess.run([sys.executable, str(SCRIPT), str(b), str(lo)],
                              capture_output=True, text=True, check=False)


class CovDiff(unittest.TestCase):
    def test_gaps_listed(self) -> None:
        lower = "mode: count\napp/pay.go:10.2,14.3 3 4\napp/wallet.go:5.1,9.2 2 0\n"
        r = run(BROWSER, lower)
        self.assertEqual(r.returncode, 1)
        self.assertIn("app/pay.go: lines 20-22", r.stdout)
        self.assertIn("app/wallet.go: lines 5-9", r.stdout)
        self.assertNotIn("30-31", r.stdout)

    def test_block_covered_in_any_package_counts(self) -> None:
        lower = ("mode: set\napp/pay.go:10.2,14.3 3 1\napp/pay.go:20.1,22.5 1 0\n"
                 "app/pay.go:20.1,22.5 1 1\napp/wallet.go:5.1,9.2 2 1\n")
        r = run(BROWSER, lower)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_bad_profile_names_the_fix(self) -> None:
        r = run("mode: set\nnot a profile line\n", "mode: set\n")
        self.assertEqual(r.returncode, 2)
        self.assertIn("go tool covdata textfmt", r.stderr)


if __name__ == "__main__":
    unittest.main()

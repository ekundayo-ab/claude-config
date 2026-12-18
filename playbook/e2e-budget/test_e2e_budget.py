"""e2e-budget.sh: flows under the cap pass; strays, extra flows and a wrong nightly count fail with a fix."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("e2e-budget.sh")
FLOW = 'import { test } from "@playwright/test";\ntest("pays", async () => {});\n'


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True, check=False
    )


class Budget(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.e2e = self.root / "web" / "e2e"
        self.write("flows.cap", "10\n")
        self.write("flows/buy.spec.ts", FLOW)
        self.write("screens.spec.ts", FLOW)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        p = self.e2e / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def test_flows_under_cap_pass(self) -> None:
        r = run(self.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("1/10 flows, screen sweep", r.stdout)

    def test_flows_over_cap_fail(self) -> None:
        self.write("flows.cap", "1\n")
        self.write("flows/join.spec.ts", FLOW)
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("2 money flows", r.stdout)
        self.assertIn("raise", r.stdout)

    def test_missing_cap_names_the_command(self) -> None:
        (self.e2e / "flows.cap").unlink()
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("echo 10 > web/e2e/flows.cap", r.stdout)

    def test_flow_with_two_tests_fails(self) -> None:
        self.write("flows/buy.spec.ts", FLOW + 'test("refunds", async () => {});\n')
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("2 test() calls", r.stdout)

    def test_stray_browser_test_fails(self) -> None:
        self.write("account.spec.ts", FLOW)
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("account.spec.ts is a browser test outside", r.stdout)

    def test_nested_flow_fails(self) -> None:
        self.write("flows/pay/card.spec.ts", FLOW)
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("directly in flows/", r.stdout)

    def test_helpers_and_node_modules_are_not_tests(self) -> None:
        self.write("helpers.ts", "export const x = 1;\n")
        self.write("node_modules/pkg/a.spec.ts", FLOW)
        self.assertEqual(run(self.root).returncode, 0)

    def test_nightly_matching_max_passes(self) -> None:
        self.write("nightly/a.spec.ts", FLOW)
        self.write("nightly/sub/b.spec.ts", FLOW)
        self.write("nightly.max", "2\n")
        r = run(self.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("2 nightly left to move", r.stdout)

    def test_nightly_over_max_fails(self) -> None:
        self.write("nightly/a.spec.ts", FLOW)
        self.write("nightly/b.spec.ts", FLOW)
        self.write("nightly.max", "1\n")
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("only goes down", r.stdout)

    def test_nightly_under_max_asks_to_lower_it(self) -> None:
        self.write("nightly/a.spec.ts", FLOW)
        self.write("nightly.max", "3\n")
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("echo 1 > web/e2e/nightly.max", r.stdout)

    def test_nightly_without_max_fails(self) -> None:
        self.write("nightly/a.spec.ts", FLOW)
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("nightly.max is missing", r.stdout)

    def test_empty_nightly_with_max_fails(self) -> None:
        self.write("nightly.max", "0\n")
        r = run(self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("trash web/e2e/nightly.max", r.stdout)

    def test_folder_argument_wins(self) -> None:
        other = self.root / "e2e"
        (other / "flows").mkdir(parents=True)
        (other / "flows.cap").write_text("10\n")
        (other / "stray.spec.ts").write_text(FLOW)
        self.assertEqual(run(self.root, "e2e").returncode, 1)

    def test_outside_git_names_the_fix(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            r = run(Path(d))
        self.assertEqual(r.returncode, 2)
        self.assertIn("not in a git repo", r.stderr)

    def test_no_e2e_folder_names_the_fix(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            r = run(Path(d))
        self.assertEqual(r.returncode, 2)
        self.assertIn("pass it", r.stderr)


if __name__ == "__main__":
    unittest.main()

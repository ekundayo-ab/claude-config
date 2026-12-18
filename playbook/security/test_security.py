"""security.sh: a clean repo passes, a committed secret fails, outside git it names the fix."""

import os
import secrets
import string
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("security.sh")


def run(cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT)], cwd=cwd, capture_output=True, text=True, check=False
    )


def git_repo(root: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "t"], check=True)
    subprocess.run(
        ["git", "-C", str(root), "config", "user.email", "t@example.test"], check=True
    )
    return root


def commit(root: Path, name: str, text: str) -> None:
    (root / name).write_text(text)
    subprocess.run(["git", "-C", str(root), "add", name], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "add " + name], check=True)


class SecurityScript(unittest.TestCase):
    def test_clean_repo_is_all_clear(self):
        with tempfile.TemporaryDirectory() as d:
            root = git_repo(Path(d))
            commit(root, "README.txt", "hello\n")
            res = run(root)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("security: all clear", res.stdout)

    def test_secret_in_history_fails_even_after_delete(self):
        with tempfile.TemporaryDirectory() as d:
            root = git_repo(Path(d))
            token = "ghp_" + "".join(
                secrets.choice(string.ascii_letters + string.digits) for _ in range(36)
            )
            commit(root, "config.txt", f"token = {token}\n")
            os.remove(root / "config.txt")
            subprocess.run(
                ["git", "-C", str(root), "commit", "-qam", "remove config"], check=True
            )
            res = run(root)
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn("✗ gitleaks", res.stdout)
            self.assertNotIn(token, res.stdout)

    def test_encrypted_file_is_read_as_stored(self):
        # git-crypt shows plaintext through a textconv filter; history holds ciphertext
        with tempfile.TemporaryDirectory() as d:
            root = git_repo(Path(d))
            token = "ghp_" + "".join(
                secrets.choice(string.ascii_letters + string.digits) for _ in range(36)
            )
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "config",
                    "diff.crypt.textconv",
                    f"printf 'token = {token}\\n' #",
                ],
                check=True,
            )
            commit(root, ".gitattributes", "*.enc diff=crypt\n")
            commit(root, "vault.enc", "ciphertext\n")
            res = run(root)
            self.assertEqual(res.returncode, 0, res.stdout)
            self.assertIn("✓ gitleaks", res.stdout)

    def test_installed_packages_are_not_scanned_as_our_infra(self):
        # a root-run Dockerfile inside a dependency is the package's, not ours
        with tempfile.TemporaryDirectory() as d:
            root = git_repo(Path(d))
            commit(root, ".gitignore", "node_modules/\n.venv/\n")
            commit(
                root,
                "Dockerfile",
                "FROM alpine:3.20\nHEALTHCHECK CMD true\nUSER 65532\n",
            )
            for vendored in ("node_modules/pkg", ".venv/lib/pkg"):
                (root / vendored).mkdir(parents=True)
                (root / vendored / "Dockerfile").write_text("FROM alpine:3.20\n")
            res = run(root)
            self.assertEqual(res.returncode, 0, res.stdout)
            self.assertIn("✓ trivy", res.stdout)

    def test_outside_git_names_the_fix(self):
        with tempfile.TemporaryDirectory() as d:
            res = run(Path(d))
            self.assertEqual(res.returncode, 2)
            self.assertIn("run this from inside the project", res.stderr)


if __name__ == "__main__":
    unittest.main()

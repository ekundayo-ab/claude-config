#!/usr/bin/python3
"""Tests for block-secrets. Run: python3 ~/.claude/hooks/test_block_secrets.py

BOOTSTRAP PARADOX: this file must contain a private-key header to test for one.
If the literal appeared verbatim on disk, the sniff would block reads of its own
test suite. So the header is assembled at runtime and never written out. The
hooks dir is ALSO exempt from sniffing (belt and braces) — see SNIFF_EXEMPT_DIRS.
"""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from hooktest import HOOKS, load, run

bs = load("block-secrets.py")

DASH = "-" * 5
PEM_OPEN = f"{DASH}BEGIN RSA PRIVATE" + f" KEY{DASH}"
PEM_CLOSE = f"{DASH}END RSA PRIVATE" + f" KEY{DASH}"

PLACEHOLDER_SAFE = """
sso_oidc_issuer_key: "{{ vault_sso_oidc_issuer_key }}"
client_secret: CHANGEME
api_key: sk_test_mock_value_123
webhook_secret: whsec_fake_signing_1
token = "dummy-token-abcdef"
password: <your-password-here>
api_key: ${API_KEY}
db_password: ""
router_api_key: "your_api_key_here"
router_api_secret: "your-api-secret-here"
"""

REAL_OIDC = f"""
sso_oidc_clients:
  - id: photos
    secret: '$plaintext$K9fLm2xQwErTyUiOpAsDfGhJkL'
sso_oidc_issuer_key: |
  {PEM_OPEN}
  MIIEowIBAAKCAQEA3Zx8kQ2vN1pLmXyR7tGhAAAAB3NzaC1yc2EAAAADAQABAAAB
  {PEM_CLOSE}
"""

VAULTED = "$ANSIBLE_VAULT;1.1;AES256\n33613262666564383163\n"

# A TEMPLATE that puts a vault variable after the marker holds no secret. Caught
# 2026-10-25: a repo's SSO configuration.yml.j2 (`'$plaintext${{ var }}'`)
# could not be edited, so its 4.39 upgrade was blocked.
TEMPLATED_MARKER = """
      - client_id: 'photos'
        client_secret: '$plaintext${{ sso_oidc_photos_secret }}'
      - client_id: 'gitserver'
        client_secret: '$pbkdf2-sha512${{ sso_oidc_gitserver_hash }}'
# rendered with the $plaintext$ scheme — fine for a single-user LAN
"""

DOCS_PROSE = f"""
# How to rotate the key: look for `{DASH}BEGIN` markers, then run ssh-keygen.
See the password rotation policy. secret: see vault.
"""

COVERAGE_JSON = '{"totals": {"percent_covered": 91.2}, "files": {}}'

TWO_ASSIGNMENTS = """
smtp_password: hunter2hunter2
api_token: abcdefgh12345678
"""

ONE_ASSIGNMENT = "POSTGRES_PASSWORD: postgresqlpw\n"

# Makefile targets named secret/token: the separator must not cross the newline
# into the recipe line (myapp Makefile was uneditable, 2026-10-14).
MAKEFILE_TARGETS = """
secret:
\tinfra/bin/secret $(NAME)
cf-token:
\tinfra/bin/cf-token
"""

# Source that merely PASSES secrets around holds none — the value is code, not a
# literal. Blocking it made a repo's provision-agent.py unreadable AND unpatchable
# (2026-08-13 false positive). Three matches here, zero of them a secret.
CODE_REFERENCES = """
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
api.add_notification(telegramBotToken=TG_TOKEN, telegramChatID=TG_CHAT)
api.test_notification(telegramBotToken=TG_TOKEN)
client_secret = self.credentials.client_secret
api_key: process.env.LOOKUP_KEY
API_KEY=$(read_vault router_api_key)
token="$(clean "system-user token" "$token" '[A-Za-z0-9]+')" || exit 1
secret="$(clean "app secret" "$secret" '[0-9a-f]{32}')" || exit 1
API_SECRET=`read_vault router_api_secret`
  passphrase = var.state_passphrase
  api_key = var.stripe_api_key
    POSTGRES_PASSWORD = random_password.postgres.result
    STRIPE_WEBHOOK_SECRET = stripe_webhook_endpoint.app.secret
    TUNNEL_TOKEN = data.cloudflare_zero_trust_tunnel_cloudflared_token.app.token
  tunnel_secret = random_bytes.tunnel_secret.base64
			WebhookSecret: os.Getenv("STRIPE_WEBHOOK_SECRET"),
			Token: os.Getenv("WA_TOKEN"),
	apiKey, _ := os.LookupEnv("MAPS_KEY")
"""

# A value that is the key's own name is the variable of that name: `password=password,`
# passes a parameter on; `self.password = password` stores one. Blocking these made
# a repo's password-manager copy_cloud.py unreadable (2026-10-30).
SAME_NAME_REFERENCES = """
        r = self._cli("login", self.email, "--passwordenv", "CLI_PASSWORD", "--raw",
                     password=password, interactive=True)
                self.password = password
    passphrase = passphrase
"""

# A function call's RESULT is code too: `self.password = unpack(sealed, self.dir)`,
# `self.password = touchid.get(name)` (a sealed password-manager script, 2026-10-30).
CALL_RESULTS = """
            self.password = unpack(sealed, self.dir)
                self.password = touchid.get(name)
    api_token = load_token()
"""

# …but a JWT is dot-separated too: mixed case keeps it a secret.
JWT_LITERALS = """
api_token: eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U
access_token: eyJhbGciOiJSUzI1NiJ9.eyJpc3MiOiJhY21lIn0.Xx9PqLmN0pQrStUvWxYz012345abcdEFGH
"""

# ...but a literal in the same trailing-comma SHAPE is still a secret.
LITERAL_IN_KWARG = """
    password=hunter2hunter,
    api_token=abcdefgh12345678,
"""

# Task-runner tables map task NAMES to commands (a pyproject.toml, 2026-10-23)…
TASK_TABLE = """
[tool.pyproject-runner.tasks]
gitserver-token = "make token"
obs-agent-secret = "make agent-secret"

[tool.other]
name = "x"
"""

# …but the rest of the file is still scanned.
TASK_TABLE_THEN_SECRETS = TASK_TABLE + """
[tool.deploy]
api_token = "abcdefgh12345678"
smtp_password = "hunter2hunter2"
"""

# (name, text, git_ignored, expect_block)
CASES = [
    ("task-runner table names", TASK_TABLE, False, False),
    ("secrets after a task table", TASK_TABLE_THEN_SECRETS, False, True),
    ("code references, not literals", CODE_REFERENCES, False, False),
    ("code references, git-ignored file", CODE_REFERENCES, True, False),
    ("literal values in kwarg position", LITERAL_IN_KWARG, False, True),
    ("value is the key's own variable", SAME_NAME_REFERENCES, False, False),
    ("value is the key's own variable, git-ignored", SAME_NAME_REFERENCES, True, False),
    ("value is a function call", CALL_RESULTS, False, False),
    ("value is a function call, git-ignored", CALL_RESULTS, True, False),
    ("placeholder-safe", PLACEHOLDER_SAFE, False, False),
    ("real oidc.yml shape", REAL_OIDC, False, True),
    ("ansible-vault payload", VAULTED, False, True),
    ("hash marker + template variable", TEMPLATED_MARKER, False, False),
    ("docs prose", DOCS_PROSE, False, False),
    ("coverage.json", COVERAGE_JSON, False, False),
    ("two secret assignments", TWO_ASSIGNMENTS, False, True),
    ("one assignment, tracked", ONE_ASSIGNMENT, False, False),
    ("one assignment, git-ignored", ONE_ASSIGNMENT, True, True),
    ("makefile targets named secret/token", MAKEFILE_TARGETS, False, False),
    ("JWT literals stay secrets", JWT_LITERALS, False, True),
    ("empty", "", False, False),
]


AUTH = "Author" + "ization: "
TOK = "tok" + "ens"
# (command, hit text, should a scan hit contain it?)
SCAN = [
    # a header whose value is a shell VARIABLE holds no secret on the command line (2026-10-25)
    *[(cmd, ("inline Authorization header", "inline Bearer token"), want) for cmd, want in [
        (f'curl -H "{AUTH}token $T" http://x', False),
        (f'curl -H "{AUTH}Bearer ${{TOKEN}}" http://x', False),
        (f'curl -H "{AUTH}token 0123456789abcdef0123" http://x', True),
        (f'curl -H "{AUTH}Bearer abcdefghijklmnop" http://x', True),
    ]],
    # *.key: key files still block, code reading a property named key doesn't
    # (2026-10-24: a search for the Cmd+K handler was blocked as a key file)
    *[(cmd, ("*.key",), True) for cmd in [
        "cat server.key", "sed -n 1,9p tls.key.bak", "openssl rsa -in /etc/ssl/private/site.key -noout", 'cp "a.key" /tmp']],
    *[(cmd, ("*.key",), False) for cmd in [
        "grep -rn 'e.key.toLowerCase' web/src", "grep -n 'event.key?.length' x.ts", "rg 'e.key === \"k\"'", "rg 'row.key[0]'"]],
    # tokens.*: a secret token file still blocks; a design-token file inside a
    # design folder passes (2026-11-01: an app's canvas copy was blocked)
    *[(cmd, ("tokens.* file",), True) for cmd in [
        f"cat {TOK}.json", f"cat ~/.config/gh/{TOK}.json", 'cp a "/srv/app/token.txt"', f"cat odds/{TOK}.json",
        f"cat design/../../.config/{TOK}.json", f"cp design/x.json /tmp/a; cat ~/.config/{TOK}.json"]],
    *[(cmd, ("tokens.* file",), False) for cmd in [
        f"cat design/{TOK}.json", f"cp build/design-system/project/look.json /tmp/canvas/ds/myapp/{TOK}.json",
        f"ls web/design-tokens/{TOK}.json", f"jq . --file=design-system/{TOK}.json"]],
]


def git_repo(test: unittest.TestCase) -> Path:
    d = tempfile.TemporaryDirectory()
    test.addCleanup(d.cleanup)
    subprocess.run(["git", "init", "-q"], cwd=d.name, check=True)
    return Path(d.name)


class BlockSecrets(unittest.TestCase):
    def test_sniff_and_scan(self):
        for name, text, ignored, want in CASES:
            with self.subTest(name):
                self.assertEqual(bool(bs.sniff_blocks(text, git_ignored=ignored)), want, bs.sniff_secret(text))
        for cmd, signals, want in SCAN:
            with self.subTest(cmd[:60]):
                self.assertEqual(any(sig in h for h in bs.scan(cmd) for sig in signals), want)

    def test_git_ignored_and_paths(self):
        self.assertFalse(bs.is_git_ignored(HOOKS / "block-secrets.py"), "a TRACKED file in ~/.claude")
        dp = git_repo(self)
        (dp / ".gitignore").write_text("ignored.yml\n")
        ig = dp / "ignored.yml"
        ig.write_text(ONE_ASSIGNMENT)
        self.assertTrue(bs.is_git_ignored(ig))
        with tempfile.TemporaryDirectory() as nd:  # outside a repo git exits 128: not ignored, no crash
            stray = Path(nd) / "x.yml"
            stray.write_text("hi\n")
            self.assertFalse(bs.is_git_ignored(stray))
        self.assertTrue(bs.sniff_path(ig), "a git-ignored one-assignment file blocks")
        self.assertIn(ig.resolve(), [c.resolve() for c in bs.candidate_paths("sed -n 1,60p ignored.yml", dp)])
        bs.candidate_paths("ssh h \"docker exec x sh -c 'cat /a/b.yml'\"", dp)  # unbalanced quotes must not raise
        self.assertEqual(bs.candidate_paths("git status", dp), [], "no path-ish token: zero work")
        # bootstrap paradox: the hook must never block its own source or tests
        for own in (HOOKS / "block-secrets.py", HOOKS / "test_block_secrets.py"):
            with self.subTest(own.name):
                self.assertFalse(bs.sniff_path(own))

    def test_hook_end_to_end(self):
        """The actual leak, with a fake key: driven as Claude Code drives the hook."""
        dp = git_repo(self)
        name = "oi" + "dc.yml"  # keep the literal out of any shell command line
        env = "." + "env"
        (dp / ".gitignore").write_text(f"{name}\n")
        (dp / name).write_text(REAL_OIDC)
        (dp / "README.md").write_text("# hello\nnothing secret here\n")
        bash = [
            (f"sed -n 1,60p {name}", 2),  # the exact command shape that leaked the key
            ("cat README.md", 0),  # an innocent file must sail through, or the guard is useless
            ("git status", 0),
            # metadata-only queries never print bytes: allowed. Reading still blocks.
            (f"git check-ignore -v {env} || echo not-ignored", 0),
            (f"test -e {env} && echo present", 0),
            (f"git ls-files | grep -c {env}", 2),  # grep segment still scanned
            (f"git check-ignore {env} && cat {env}", 2),  # cat segment still blocks
            (f"test -n \"$(cat {env})\"", 2),  # substitution reads the file
            (f"stat {env} > out.txt", 2),  # redirect = not metadata-only
            (f"trash {env}", 0),  # moves it, never prints it
            (f"trash {name}", 0),  # same for a file whose CONTENT is secret
            (f"trash {name} && cat {name}", 2),  # the cat segment is still sniffed
            (f"cat {name}", 2),  # content sniff still on
        ]
        rows = [({"tool_name": "Read", "tool_input": {"file_path": str(dp / name)}}, 2)]
        rows += [({"tool_name": "Bash", "cwd": str(dp), "tool_input": {"command": c}}, want) for c, want in bash]
        for payload, want in rows:
            with self.subTest(str(payload["tool_input"])[:60]):
                self.assertEqual(run("block-secrets.py", payload).returncode, want)


if __name__ == "__main__":
    unittest.main()

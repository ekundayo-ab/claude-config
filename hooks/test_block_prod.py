#!/usr/bin/python3
"""Tests for block-prod. Run: python3 ~/.claude/hooks/test_block_prod.py

The pin that matters: a destructive verb MENTIONED in a commit message or heredoc
body is not the verb. `block-prod` blocked a commit whose message said
"un-truncate" because the raw text contained TRUNCATE. But a real TRUNCATE outside
the prose must STILL block — that is the whole point of the guard.
"""
from __future__ import annotations

import unittest

from hooktest import bash, run

# the Keychain read, split so this file never holds it whole
SEC = "security "

# (command, expected exit, note)  0 allow, 2 block
CASES = [
    # --- prose mentioning a verb must NOT block ---
    ("git commit -m 'fix: strip prose so un-truncate no longer self-blocks'", 0, "TRUNCATE inside a commit message"),
    ("git commit -q -F - <<'EOF'\nexplains why we no longer TRUNCATE in tests\nand never DROP the prod table\nEOF",
     0, "destructive verbs inside a heredoc commit body"),
    ('git commit -m "note: DELETE FROM staging is fine, prod is off-limits"', 0, "double-quoted message"),
    # --- a FILE named prod.* is not a prod host (2026-10-14: infra/environments/prod/prod.auto.tfvars)
    ("printf x > infra/environments/prod/prod.auto.tfvars", 0, "prod.auto.tfvars is a file"),
    ("cat deploy/prod-values.yaml", 0, "prod-values.yaml is a file"),
    ("curl https://prod.example.com/health", 2, "a prod. host still blocks"),
    ("psql -h prod-db.internal", 2, "a prod- host still blocks"),
    # --- …nor a FILE ending in -prod (2026-10-25: memory/prod-data-never-leaves-prod.md)
    ("grep -n homeserver memory/prod-data-never-leaves-prod.md", 0, "*-prod.md is a file"),
    ("cat deploy/values-prod.yaml", 0, "values-prod.yaml is a file"),
    ("ssh db-prod.internal", 2, "a -prod host still blocks"),
    ("curl https://api-prod/health", 2, "a bare -prod host still blocks"),
    # --- real destructive commands must STILL block ---
    ("psql -h prod -c 'TRUNCATE users'", 2, "a genuine TRUNCATE outside any prose"),
    ("git commit -F - <<'EOF'\nharmless prose\nEOF\npsql -c 'TRUNCATE users'", 2, "TRUNCATE after a heredoc"),
    ("echo '<div className=\"truncate rounded\">' > Card.tsx", 0, "Tailwind truncate class is not SQL"),
    ("mysql -e \"TRUNCATE TABLE sessions\"", 2, "TRUNCATE TABLE via mysql inside double quotes"),
    # --- 2026-10-16: no destroy/delete on prod, in any form ---
    ("ENV=prod infra/bin/tofu destroy", 2, "tofu destroy through the wrapper"),
    ("tofu plan -destroy -out x", 2, "plan -destroy"),
    ("terraform -chdir=infra destroy -auto-approve", 2, "terraform destroy with flags in between"),
    ("ENV=prod infra/bin/tofu state rm hcloud_server.app", 2, "state rm"),
    ("ENV=dev infra/bin/tofu apply", 2, "any tofu apply"),
    ("make infra-destroy ENV=prod", 2, "make infra-destroy"),
    ("make deploy ENV=prod", 2, "prod deploy"),
    ("make rollback TAG=abc ENV=prod", 2, "prod rollback"),
    ("hcloud server delete myapp", 2, "hcloud delete"),
    ("gcloud projects delete myapp-123456 --quiet", 2, "gcloud delete"),
    ("curl -X DELETE https://api.cloudflare.com/client/v4/zones/z/dns_records/r", 2, "Cloudflare DELETE"),
    ("curl https://api.hetzner.cloud/v1/servers/1 --request DELETE -H x", 2, "Hetzner DELETE, verb last"),
    ("stripe products delete prod_x", 2, "stripe CLI delete"),
    ("docker compose down -v", 2, "compose down with volumes"),
    ("docker volume rm myapp_pgdata", 2, "volume rm"),
    ("security find-generic-password -s myapp-infra -w", 2, "keychain read"),
    ("cat infra/.ssh/deploy_key", 2, "deploy key read"),
    ("python3 -c 'print(1)' TF_VAR_state_passphrase", 2, "state passphrase name"),
    # --- reads and dev work still pass ---
    ("make ssh CMD='docker compose ps' ENV=prod", 0, "read-only look at prod"),
    ("make db-read SQL='select count(*) from handle' ENV=prod", 0, "read-only SQL path"),
    ("make infra-plan ENV=prod", 0, "plan is read-only"),
    ("make dev", 0, "dev"),
    ("curl -X DELETE http://127.0.0.1:8080/api/posts/1", 0, "DELETE against the local app"),
    ("docker compose -p myapp-dev down", 0, "compose down without -v"),
    # --- 2026-12-10: a Keychain read written into a file is one too ---
    ("cat > scripts/release.sh <<'EOF'\ntok=$(" + SEC + "find-generic-password -s x -w)\nEOF", 2, "Keychain read in a heredoc"),
    ("git commit -m 'drop the " + SEC + "find-generic-password read'", 0, "Keychain read named in a commit message"),
    # --- read-only prod lane (owner, 2026-12-17): looking passes, changing blocks ---
    ("ssh -o BatchMode=yes homeserver 'docker logs --tail=50 myapp-prod-app-1'", 0, "prod logs"),
    ("ssh homeserver docker ps --filter name=myapp-prod", 0, "prod ps"),
    ("ssh homeserver 'docker logs --tail=15 myapp-prod-app-1 2>&1'", 0, "prod logs with 2>&1"),
    ("ssh -o BatchMode=yes homeserver \"docker exec myapp-prod-db-1 psql -U app -d app -c \\\"SELECT voice_id, text FROM recordings WHERE text IN ('heißen', 'do')\\\"\"", 0, "prod SELECT"),
    ("ssh homeserver 'docker exec myapp-prod-app-1 ls /audio/cache' | head", 0, "prod file list piped locally"),
    ("ssh homeserver \"docker exec myapp-prod-db-1 psql -U app -c 'DELETE FROM users WHERE id=1'\"", 2, "prod DELETE"),
    ("ssh homeserver \"docker exec myapp-prod-db-1 psql -U app -c 'SELECT 1; DROP TABLE users'\"", 2, "SELECT then DROP"),
    ("ssh homeserver \"docker exec myapp-prod-db-1 psql -U app -c 'WITH x AS (DELETE FROM users RETURNING *) SELECT * FROM x'\"", 2, "DELETE hidden in WITH"),
    ("ssh homeserver \"docker exec myapp-prod-db-1 psql -U app -c 'SELECT pg_terminate_backend(1)'\"", 2, "side-effect function"),
    ("ssh homeserver 'docker exec -i myapp-prod-db-1 psql -U app' < x.sql", 2, "SQL from stdin"),
    ("ssh homeserver 'docker restart myapp-prod-app-1'", 2, "prod restart"),
    ("ssh homeserver 'docker exec myapp-prod-app-1 rm -f /audio/cache/x.opus'", 2, "prod rm"),
    ("ssh homeserver 'docker exec myapp-prod-app-1 cat /run/secrets/db'", 2, "prod secret read"),
    ("ssh homeserver 'docker exec myapp-prod-app-1 env'", 2, "prod env dump"),
    ("ssh homeserver 'docker logs myapp-prod-app-1 > /tmp/x'", 2, "redirect on homeserver"),
    ("ssh homeserver 'docker logs myapp-prod-app-1'; ssh homeserver 'docker stop myapp-prod-app-1'", 2, "read then stop"),
    ("ssh homeserver 'docker exec myapp-prod-db-1 psql -U app -c \"SELECT $(whoami)\"'", 2, "command substitution"),
]


class BlockProd(unittest.TestCase):
    def test_cases(self):
        for cmd, want, note in CASES:
            with self.subTest(note, cmd=cmd[:60]):
                self.assertEqual(run("block-prod.py", bash(cmd)).returncode, want)

    def test_written_keychain_read(self):
        read = "tok=$(" + SEC + "find-generic-password -s x -w)"
        for tool, ti, want in [
            ("Write", {"file_path": "/r/scripts/release.sh", "content": read}, 2),
            ("Edit", {"file_path": "/r/release.sh", "old_string": "a", "new_string": read}, 2),
            ("MultiEdit", {"file_path": "/r/release.sh", "edits": [{"old_string": "a", "new_string": read}]}, 2),
            ("Write", {"file_path": "/r/scripts/release.sh", "content": "vault_open"}, 0),
        ]:
            with self.subTest(tool, want=want):
                payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": ti}
                self.assertEqual(run("block-prod.py", payload).returncode, want)


if __name__ == "__main__":
    unittest.main()

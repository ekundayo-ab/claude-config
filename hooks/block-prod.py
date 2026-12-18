#!/usr/bin/python3
"""
PreToolUse hook: hard-block Bash commands that look like they target production.

Reads JSON from stdin (Claude Code hook protocol). Exits:
  0 -> allow
  2 -> block (stderr shown to Claude, command is refused)

Generic patterns are hardcoded below. Project-specific identifiers (hostnames,
DB names, account/project IDs, etc.) live in ~/.claude/prod-patterns.txt, one
regex per line. Blank lines and lines starting with '#' are ignored.

It also runs prod-data-guard.py's PreToolUse check (Bash, Write, Edit), with no bypass.

Read-only lane (owner, 2026-12-17): an ssh whose remote commands only read (logs, ps, file reads, psql -c SELECT)
passes even when it names prod; writes, deletes, restarts and anything unrecognised still block.
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
from pathlib import Path

# Ensure the hooks dir is importable no matter how we're loaded (standalone,
# or via importlib from a foreign sys.path in the dispatcher). A failed import
# here would make the dispatcher SILENTLY SKIP this security guard.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hook_common import (bash_command, command_segments, elide_commit_msgs, elide_prose, hook_payload, load_patterns,
                         shell_words, split_commands, strip_wrappers)

PATTERNS_FILE = Path.home() / ".claude" / "prod-patterns.txt"
BYPASS_ENV = "CLAUDE_ALLOW_PROD"  # user can set this in their own shell to override

# A name ending in one of these is a FILE (prod.auto.tfvars, values-prod.yaml), not a host.
_FILE_EXT = r"(?:tfvars|tf|hcl|ya?ml|json|env|md|sh|txt|toml|conf|ini)\b"

# Generic patterns (no project-specific identifiers needed).
# Each entry: (label, regex). Regex is matched case-insensitively against the full command.
GENERIC_PATTERNS: list[tuple[str, str]] = [
    # Explicit prod flags / env vars
    ("--prod / --production flag", r"(?<![\w-])--prod(uction)?\b"),
    ("NODE_ENV=production", r"\bNODE_ENV\s*=\s*[\"']?production\b"),
    ("RAILS_ENV=production", r"\bRAILS_ENV\s*=\s*[\"']?production\b"),
    ("APP_ENV=prod", r"\bAPP_ENV\s*=\s*[\"']?prod(uction)?\b"),
    ("ENVIRONMENT=prod", r"\bENVIRONMENT\s*=\s*[\"']?prod(uction)?\b"),
    ("FLASK_ENV=production", r"\bFLASK_ENV\s*=\s*[\"']?production\b"),
    ("DJANGO_SETTINGS prod", r"\bDJANGO_SETTINGS_MODULE\s*=\s*\S*prod"),

    # Hostname / URL shapes that look prod
    # …but a FILE named like one (prod.auto.tfvars, prod-values.yaml) is not a host
    ("prod-* hostname/url", r"\bprod(?![\w.-]*\." + _FILE_EXT + r")[-.][a-z0-9][\w.-]*"),
    ("*-prod hostname/url", r"[\w.-]+[-.]prod\b(?!\." + _FILE_EXT + r")"),
    ("production-* hostname/url", r"\bproduction[-.][a-z0-9][\w.-]*"),
    ("*.production. host", r"[\w.-]+\.production\."),

    # Destructive SQL (run via psql/mysql/sqlite3/etc.)
    ("DROP DATABASE/TABLE/SCHEMA", r"\bDROP\s+(DATABASE|TABLE|SCHEMA|USER|ROLE)\b"),
    # SQL shape only: "TRUNCATE TABLE x" or "TRUNCATE x;" (or CASCADE/RESTART/end of line). The Tailwind
    # class "truncate border-2 ..." matched the old "TRUNCATE <word>" and blocked UI work (2026-10-04).
    ("TRUNCATE", r"(?m)\bTRUNCATE\s+(TABLE\b|(ONLY\s+)?[\"\w.]+\s*(;|$|\bCASCADE\b|\bRESTART\b))"),
    # Any TRUNCATE on the same line as a SQL client. `psql -c 'TRUNCATE users'` ends in a quote,
    # which the SQL-shape rule above cannot see as a terminator without re-catching Tailwind classes.
    ("TRUNCATE via SQL client", r"(?m)\b(psql|mysql|mariadb|sqlite3|duckdb|sqlcmd|cqlsh|clickhouse-client)\b[^\n]*\bTRUNCATE\s+(TABLE\s+)?(ONLY\s+)?[\"\w.]+"),
    ("DELETE FROM without WHERE", r"\bDELETE\s+FROM\s+\w[\w.\"]*\s*(;|$|--|\|)"),
    ("UPDATE without WHERE", r"\bUPDATE\s+\w[\w.\"]*\s+SET\s+[^;]*?(?<!\bWHERE)\s*(;|$)"),

    # Destructive shell
    ("rm -rf /", r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?[a-zA-Z]*\s+/(?!tmp|var/tmp|private/tmp)"),
    ("fork bomb", r":\(\)\s*\{\s*:\|:&\s*\}\s*;\s*:"),
    ("dd to /dev/disk", r"\bdd\b.*\bof=/dev/(disk|sd|nvme|rdisk)"),
    ("mkfs", r"\bmkfs(\.\w+)?\b"),

    # Destructive git on shared branches
    ("git push --force to main/master", r"git\s+push\s+(--force\b|-f\b|--force-with-lease\b)[^\n]*\b(main|master|prod|production|release)\b"),
    ("git push --force (any)", r"git\s+push\s+(--force(?!-with-lease)\b|-f\b)"),
    ("git reset --hard origin", r"git\s+reset\s+--hard\s+origin"),
    ("git branch -D main/master", r"git\s+branch\s+-D\s+(main|master|prod|production)\b"),

    # Infrastructure-as-code, container, cloud destructive
    ("terraform apply/destroy", r"\bterraform\s+(apply|destroy)\b"),
    ("pulumi up/destroy", r"\bpulumi\s+(up|destroy)\b"),
    ("kubectl delete", r"\bkubectl\s+(delete|drain|cordon)\b"),
    ("kubectl prod context", r"\bkubectl\s+[^\n]*--context[\s=]\S*prod"),
    ("helm uninstall/delete", r"\bhelm\s+(uninstall|delete)\b"),
    ("docker system prune -a", r"\bdocker\s+system\s+prune\s+.*-a"),

    # AWS / GCP / Azure destructive or prod-targeted
    ("aws --profile prod", r"\baws\s+[^\n]*--profile[\s=]\S*prod"),
    ("aws s3 rb / rm --recursive", r"\baws\s+s3\s+(rb\b|rm\s+[^\n]*--recursive)"),
    ("aws rds delete-*", r"\baws\s+rds\s+delete-"),
    ("aws ec2 terminate-instances", r"\baws\s+ec2\s+terminate-instances\b"),
    ("aws dynamodb delete-table", r"\baws\s+dynamodb\s+delete-table\b"),
    ("gcloud prod project", r"\bgcloud\s+[^\n]*--project[\s=]\S*prod"),
    ("gcloud sql instances delete", r"\bgcloud\s+sql\s+instances\s+delete\b"),
    ("az ... prod subscription/group", r"\baz\s+[^\n]*--(subscription|resource-group)[\s=]\S*prod"),

    # Database CLIs pointed at prod-looking URIs
    ("postgres prod URI", r"postgres(ql)?://[^\s\"']*prod"),
    ("mysql prod URI", r"mysql://[^\s\"']*prod"),
    ("mongodb prod URI", r"mongodb(\+srv)?://[^\s\"']*prod"),
    ("redis prod URI", r"rediss?://[^\s\"']*prod"),

    # Destroy / delete against real infrastructure (user rule 2026-10-16: Claude
    # must never be able to delete anything on prod — this is the text backstop;
    # the hard wall is credentials behind the macOS Keychain prompt).
    ("tofu/terraform destroy (any form)", r"\b(tofu|terraform|infra/bin/tofu)\b[^\n]*(\bdestroy\b|-destroy\b)"),
    ("tofu/terraform state rm / taint", r"\b(tofu|terraform|infra/bin/tofu)\b[^\n]*\bstate\s+(rm|replace-provider|push)\b"),
    ("tofu apply (any env)", r"\b(tofu|infra/bin/tofu)\s+[^\n]*\bapply\b"),
    ("make *destroy*/*delete*/*drop*/*purge*/*wipe* target", r"\bmake\s+[^\n]*\b[\w-]*(destroy|delete|drop|purge|wipe|nuke)[\w-]*\b"),
    ("make prod-changing target", r"\bmake\s+[^\n]*\b(deploy|rollback|infra-apply|infra-rebuild-server|stripe-live|stripe-refund|backup-restore|admin-name|domain-buy)\b[^\n]*\bENV=prod\b"),
    ("hcloud delete/rebuild", r"\bhcloud\s+[^\n]*\b(delete|rebuild|reset|poweroff|shutdown)\b"),
    ("gcloud delete", r"\bgcloud\s+[^\n]*\bdelete\b"),
    ("stripe CLI delete", r"\bstripe\s+[^\n]*\bdelete\b"),
    ("HTTP DELETE to a provider API", r"(-X\s*|--request\s+)DELETE\b[^\n]*(cloudflare\.com|hetzner\.(cloud|com|de)|stripe\.com|googleapis\.com|your-server\.de)|(cloudflare\.com|hetzner\.(cloud|com|de)|stripe\.com|googleapis\.com|your-server\.de)[^\n]*(-X\s*|--request\s+)DELETE\b"),
    ("docker volume rm / compose down -v", r"\bdocker\s+(volume\s+(rm|prune)\b|[^\n]*\bdown\b[^\n]*(\s-v\b|--volumes\b))"),
    ("keychain secret read", r"\bsecurity\s+(find-generic-password|find-internet-password|dump-keychain|export|delete-generic-password|delete-internet-password)\b"),
    ("prod deploy key / state passphrase", r"(infra/\.ssh/(deploy_key|restic_key|server\.env)|TF_VAR_state_passphrase|\.gcloud/application_default_credentials)"),

    # Reading prod credential files
    ("read .env.prod*", r"(?<![\w/.])\.env\.prod(uction)?\b"),
    ("read prod credentials file", r"(?<![\w/.])(credentials|secrets|tokens)\.prod(uction)?\b"),
]


def scan(command: str) -> list[str]:
    """Return list of human-readable match labels (empty = allowed)."""
    hits: list[str] = []
    for label, pat in GENERIC_PATTERNS + load_patterns(PATTERNS_FILE):
        try:
            if re.search(pat, command, flags=re.IGNORECASE | re.DOTALL):
                hits.append(label)
        except re.error:
            # Bad user-supplied regex: surface it loudly, don't crash silently.
            hits.append(f"INVALID regex in prod-patterns.txt: {pat}")
    return hits


# Code that reads a secret from the macOS Keychain, written into a file (a heredoc, Write, Edit), meets the same
# wall as running it. Secrets live in the app's own vault, never the Keychain
# (2026-12-10: a release script read its token from the Keychain because only RUNNING the read was blocked).
KEYCHAIN_LABEL = "keychain secret read"
KEYCHAIN_RE = dict(GENERIC_PATTERNS)[KEYCHAIN_LABEL]
OWN_FILES = re.compile(r"(?:^|/)(?:test_)?block[-_]prod\.py$|prod-patterns\.txt$")


def written_text(payload: dict) -> tuple[str, str]:
    """(file path, the text a Write/Edit/MultiEdit puts into it)."""
    ti = payload.get("tool_input") or {}
    parts = [ti.get("content") or "", ti.get("new_string") or ""]
    parts += [e.get("new_string") or "" for e in ti.get("edits") or [] if isinstance(e, dict)]
    return ti.get("file_path") or "", "\n".join(parts)


# --- Read-only prod lane (owner, 2026-12-17, "change the config") ---
# Looking at prod is allowed, changing it is not. An `ssh <host> '<remote>'` whose every remote command only
# reads passes: docker logs/ps/inspect/stats, a file read inside a container, a psql -c that only selects.
# Anything else that names prod still blocks. prod-data-guard (copying prod data elsewhere) is unchanged.
SSH_ARG_OPTS = set("bcDEeFIiJLlmOoPpQRSWw")
RO_HOST = {"cd", "cat", "ls", "head", "tail", "grep", "wc", "sort", "uniq", "stat", "du", "df", "free", "uptime", "echo", "date", "true"}
RO_DOCKER = {"logs", "ps", "inspect", "stats", "top", "images", "port"}
RO_EXEC = {"cat", "ls", "head", "tail", "stat", "find", "du", "wc", "grep", "file", "ffprobe", "md5sum", "sha256sum"}
DOCKER_EXEC_ARG_OPTS = {"-u", "--user", "-w", "--workdir", "-e", "--env"}
SQL_READ = re.compile(r"^\s*(SELECT|WITH|EXPLAIN|SHOW|TABLE|VALUES)\b", re.I)
SQL_WRITE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|VACUUM|ANALYZE|REINDEX|CLUSTER|"
    r"COMMENT|LOCK|CALL|DO|SET|RESET|REFRESH|IMPORT|LISTEN|NOTIFY|PREPARE|EXECUTE|DISCARD|INTO|"
    r"set_config|nextval|setval|dblink\w*|lo_\w+|pg_(terminate|cancel|reload|rotate|promote|read|write|ls|stat_file)\w*)\b"
    r"|\\(!|copy|o\b|g\b|w\b|i\b|ir\b|gx\b|gexec|set|setenv|cd)",
    re.I,
)
SECRETY = re.compile(r"secret|\.env\b|/run/secrets|passw|token|\.key\b|\.pem\b", re.I)


def writes_file(words: list[str]) -> bool:
    """A redirect into a file; 2>&1 only joins the error output to the rest."""
    return any(">" in w and w != "2>&1" for w in words)


def sql_read_only(sql: str) -> bool:
    bare = re.sub(r"'(?:[^']|'')*'", "''", sql)  # string literals are data, not SQL
    return all(SQL_READ.match(st) and not SQL_WRITE.search(st) for st in bare.split(";") if st.strip())


def psql_read_only(words: list[str]) -> bool:
    sqls, i = [], 1
    while i < len(words):
        w = words[i]
        if w in ("-c", "--command") and i + 1 < len(words):
            sqls.append(words[i + 1])
            i += 2
            continue
        if w.startswith("--command="):
            sqls.append(w.split("=", 1)[1])
        elif w in ("-f", "--file", "-o", "--output", "-L", "--log-file") or w.startswith(("--file=", "--output=", "--log-file=")) or ">" in w:
            return False
        i += 1
    return bool(sqls) and all(sql_read_only(q) for q in sqls)


def remote_read_only(words: list[str]) -> bool:
    if not words:
        return True
    if any(SECRETY.search(w) for w in words):
        return False
    if words[0] in RO_HOST:
        return not writes_file(words)
    if words[0] != "docker" or len(words) < 2:
        return False
    if words[1] == "compose":
        sub = [w for w in words[2:] if not w.startswith("-")]
        return bool(sub) and sub[0] in RO_DOCKER and not writes_file(words)
    if words[1] in RO_DOCKER:
        return not writes_file(words)
    if words[1] != "exec":
        return False
    i = 2
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in DOCKER_EXEC_ARG_OPTS else 1
    inner = words[i + 1:]
    if not inner:
        return False
    if inner[0] == "psql":
        return psql_read_only(inner)
    return inner[0] in RO_EXEC and not writes_file(inner)


def ssh_read_only(segment: str) -> bool:
    words = strip_wrappers(shell_words(segment))
    if not words or words[0] != "ssh":
        return False
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if len(words[i]) == 2 and words[i][1] in SSH_ARG_OPTS else 1
    remote = " ".join(words[i + 1:])
    if i >= len(words) or not remote.strip() or re.search(r"[`$]\(|`", remote):
        return False
    return all(remote_read_only(strip_wrappers(w)) for w in command_segments(remote))


def drop_read_only_ssh(command: str) -> str:
    return "\n".join(seg for seg in split_commands(command) if not ssh_read_only(seg))


def block(hits: list[str]) -> int:
    bullets = "\n".join(f"  • {h}" for h in hits)
    vault = (
        "A secret an app or script needs comes from its own vault, "
        "loaded at run time. Never the Keychain.\n"
        if KEYCHAIN_LABEL in hits
        else ""
    )
    sys.stderr.write(
        "BLOCKED by ~/.claude/hooks/block-prod.py — this command matched "
        "production-isolation patterns:\n"
        f"{bullets}\n\n"
        "Per ~/.claude/CLAUDE.md (Production isolation): tests, scripts, and dev "
        "work never touch production. STOP and surface this to the user. If they "
        "confirm prod access is genuinely required, THEY run the command — not you.\n"
        f"{vault}\n"
        f"Patterns file: {PATTERNS_FILE}\n"
        f"Emergency bypass (user-set, single shell only): export {BYPASS_ENV}=1\n"
    )
    return 2


def prod_data_guard():
    """prod-data-guard.py as a module: its PreToolUse check runs here, one process for both guards."""
    spec = importlib.util.spec_from_file_location("prod_data_guard", Path(__file__).resolve().parent / "prod-data-guard.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    payload = hook_payload()
    if not payload:
        return 0
    # prod data never leaves prod: checked before the bypass, which does not cover it
    if prod_data_guard()._pretool(payload):
        return 2
    if os.environ.get(BYPASS_ENV, "") not in ("", "0"):
        return 0

    if payload.get("tool_name") in ("Write", "Edit", "MultiEdit"):
        path, text = written_text(payload)
        if OWN_FILES.search(path) or not re.search(KEYCHAIN_RE, text, flags=re.IGNORECASE):
            return 0
        return block([KEYCHAIN_LABEL])

    command = bash_command(payload)
    if not command:
        return 0

    # Strip references to this hook system's own files before scanning so
    # routine maintenance (cat/cp/rsync of the hook itself or its patterns
    # file) doesn't self-trigger the very rules it defines.
    self_ref_re = re.compile(r"\b(prod-patterns(?:\.txt)?|block-prod(?:\.py)?|(?:test_)?prod[-_]data[-_]guard(?:\.py)?)\b")
    command_for_scan = self_ref_re.sub("HOOKFILE", command)

    # PROSE THAT MENTIONS a destructive verb is not the verb: a commit message
    # containing "un-truncate" matched TRUNCATE and blocked its own commit.
    command_for_scan = elide_prose(command_for_scan)

    hits = scan(drop_read_only_ssh(command_for_scan))
    # a heredoc that writes a Keychain read into a file is one too (here only commit messages are prose)
    if (
        KEYCHAIN_LABEL not in hits
        and "HOOKFILE" not in command_for_scan
        and re.search(KEYCHAIN_RE, elide_commit_msgs(command), flags=re.IGNORECASE)
    ):
        hits.append(KEYCHAIN_LABEL)
    if not hits:
        return 0
    return block(hits)

if __name__ == "__main__":
    sys.exit(main())

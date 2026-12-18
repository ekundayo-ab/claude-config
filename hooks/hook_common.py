#!/usr/bin/python3
"""
Shared helpers for every hook: transcript reading, edit text, repo finding,
shell-command splitting. A helper two hooks need lives here, once.

Underscore filename (not hyphenated) so it is importable. Each guard runs as
`python3 ~/.claude/hooks/<guard>.py`, so sys.path[0] is the hooks dir and
`import hook_common` works from any cwd; test_hook_common.py pins it.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

# `FOO=1 cmd`: a variable set for one command. Groups: name, value.
ENV_ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
# Words that run the next word as the real command.
WRAPPERS = {
    "command",
    "exec",
    "nohup",
    "nice",
    "time",
    "env",
    "caffeinate",
    "sudo",
    "npx",
    "bunx",
    "pnpx",
}


def split_commands(command: str) -> list[str]:
    """Split on ; | || & && and newlines, but not inside quotes or in 2>&1."""
    parts, buf, quote, i = [], [], None, 0
    while i < len(command):
        c = command[i]
        if quote:
            buf.append(c)
            if c == quote:
                quote = None
            elif c == "\\" and quote == '"' and i + 1 < len(command):
                i += 1
                buf.append(command[i])
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif c == "\\" and i + 1 < len(command):
            i += 1
            buf.append(c + command[i])
        elif c in ";|&\n" and not (c == "&" and buf and buf[-1] in "<>"):
            parts.append("".join(buf))
            buf = []
            if c in "|&" and command[i + 1 : i + 2] == c:
                i += 1
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


def shell_words(segment: str) -> list[str]:
    """The words of one simple command, as the shell splits them (comments dropped).
    Unbalanced quotes fall back to splitting on spaces."""
    try:
        return shlex.split(segment, comments=True)
    except ValueError:
        return segment.split()


def strip_wrappers(words: list[str]) -> list[str]:
    """Drop leading `FOO=1` assignments and wrappers (sudo, env, nohup …)."""
    while words and (ENV_ASSIGN.match(words[0]) or words[0] in WRAPPERS):
        words = words[1:]
    return words


def command_segments(command: str) -> list[list[str]]:
    """The words of each simple command in a shell line; `( … )` and `{ … }`
    brackets around a command are not part of it."""
    out = []
    for raw in split_commands(command):
        words = shell_words(raw)
        if words:
            words[0] = words[0].lstrip("({")
            words[-1] = words[-1].rstrip(")}")
        words = [w for w in words if w]
        if words:
            out.append(words)
    return out


# Body between `<<TAG` (or `<<'TAG'` / `<<"TAG"` / `<<-TAG`) and a line that is
# just TAG. Shell syntax AROUND the heredoc is preserved.
_HEREDOC = re.compile(
    r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?^\1\s*$",
    flags=re.DOTALL | re.MULTILINE,
)

# `git ... commit ... -m '<arg>'` / -m "<arg>". Captured prefix is kept so the
# command SHAPE stays visible; only the message text is elided. A double-quoted
# message may hold \" (shell escape); a single-quoted one can't, as in the shell.
_QUOTED_ARG = r"(?:'[^']*'|\"(?:\\.|[^\"\\])*\")"
_GIT_COMMIT_MSG = re.compile(
    # -m, combined short flags ending in m (-qm, -am), or --message[= ]
    r"(\bgit\b[^|;&\n]*?\bcommit\b[^|;&\n]*?\s(?:-[a-zA-Z]*m|--message)[\s=]+)"
    + _QUOTED_ARG,
    flags=re.DOTALL,
)


def elide_prose(command: str) -> str:
    """Blank out heredoc bodies and `git commit -m` message text before scanning.

    PROSE THAT MENTIONS a verb/secret/probe is not the thing itself. A commit
    message saying "un-truncate" is not a TRUNCATE; a heredoc documenting
    `oidc.yml` is not a read of it. Shell OUTSIDE the prose is untouched, so a
    real destructive command lurking after a heredoc still gets caught.
    """
    return elide_commit_msgs(_HEREDOC.sub("<heredoc-elided>", command))


def elide_commit_msgs(text: str) -> str:
    """Blank out the text of EVERY `-m`/--message of a `git commit` (guards that
    keep their own heredoc rules use just this part)."""
    out = _GIT_COMMIT_MSG.sub(r"\1<commit-msg-elided>", text)
    # the 2nd, 3rd … -m of the same commit are prose too (each follows an elided one)
    while True:
        nxt = _NEXT_COMMIT_MSG.sub(r"\1<commit-msg-elided>", out)
        if nxt == out:
            return out
        out = nxt


_NEXT_COMMIT_MSG = re.compile(
    r"(<commit-msg-elided>\s+(?:-[a-zA-Z]*m|--message)[\s=]+)" + _QUOTED_ARG,
    flags=re.DOTALL,
)


# Messages the harness writes as type "user": slash-command echoes, shell
# escapes, background-task notices. They are not a person typing.
HARNESS_TAG = re.compile(
    r"^\s*<(task-notification|bash-input|bash-stdout|bash-stderr|command-name|command-message"
    r"|local-command-stdout|local-command-stderr)>"
)


def repo_of(path: Path | str) -> Path | None:
    """The nearest folder at or above `path` holding .git (a repo or worktree)."""
    p = Path(path)
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return None


def hook_payload(bypass_env: str | None = None) -> dict:
    """The hook's JSON payload; {} when the user set `bypass_env` in their shell
    or stdin is not JSON. Callers return 0 (allow) on {}."""
    if bypass_env and os.environ.get(bypass_env, "") not in ("", "0"):
        return {}
    return read_stdin_json()


def bash_command(payload: dict) -> str:
    """The shell command of a Bash tool call; '' for any other tool."""
    if payload.get("tool_name") != "Bash":
        return ""
    return (payload.get("tool_input") or {}).get("command") or ""


def stop_block(reason: str) -> None:
    """Tell Claude Code to keep the turn going, with `reason` shown to Claude."""
    print(json.dumps({"decision": "block", "reason": reason}))


def load_patterns(path: Path) -> list[tuple[str, str]]:
    """(label, regex) for each line of a user patterns file; '#' lines and blanks skipped."""
    if not path.exists():
        return []
    return [
        (f"user pattern: {line}", line)
        for line in (raw.strip() for raw in path.read_text().splitlines())
        if line and not line.startswith("#")
    ]


def streak_reason(event: dict, folder: Path, judge) -> str:
    """Run `judge(streak)` -> block reason ('' to allow), where streak counts this
    session's back-to-back blocks (0 unless Claude Code says a Stop hook is
    already active). Saves the new count in `folder`."""
    sid = re.sub(r"[^\w-]", "", str(event.get("session_id") or "")) or "unknown"
    streak_file = folder / sid
    streak = 0
    if event.get("stop_hook_active"):
        try:
            streak = int(streak_file.read_text())
        except (OSError, ValueError):
            streak = 0
    reason = judge(streak)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        streak_file.write_text(str(streak + 1 if reason else 0))
    except OSError:
        pass
    return reason


def read_stdin_json() -> dict:
    """The hook's JSON payload; {} when stdin is empty or not JSON."""
    try:
        return json.loads(sys.stdin.read() or "{}")
    except Exception:
        return {}


def iter_transcript(transcript_path: str | None, tail_bytes: int = 0):
    """Yield each JSON record of the transcript, streaming. With tail_bytes, only
    the records in the file's last tail_bytes. Missing or unreadable: nothing.
    Bad lines are skipped."""
    if not transcript_path:
        return
    try:
        with open(transcript_path, "rb") as f:
            if tail_bytes:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - tail_bytes))
            for line in f:
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    yield obj
    except OSError:
        return


def load_transcript(transcript_path: str | None, tail_bytes: int = 0) -> list[dict]:
    """Every JSON record of the transcript as a list; [] when missing or unreadable."""
    return list(iter_transcript(transcript_path, tail_bytes))


def content_of(obj: dict) -> list | str:
    return (obj.get("message") or {}).get("content") or []


def is_user_prompt(obj: dict) -> bool:
    """A message the person typed: not a tool result, harness notice or meta record."""
    if obj.get("type") != "user" or obj.get("isMeta"):
        return False
    c = content_of(obj)
    if isinstance(c, str):
        return bool(c.strip()) and not HARNESS_TAG.match(c)
    return any(isinstance(b, dict) and b.get("type") == "text" for b in c) and not any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in c
    )


def last_assistant_text(transcript_path: str) -> str:
    """Last assistant TEXT block in the transcript (tool calls ignored).
    Used by Stop hooks that judge the final message (prod-data-guard)."""
    texts = recent_assistant_texts(transcript_path, 1)
    return texts[-1] if texts else ""


def recent_assistant_texts(transcript_path: str, n: int) -> list[str]:
    """The last n assistant messages that hold text, oldest first (tool calls ignored)."""
    if not transcript_path or not os.path.exists(transcript_path):
        return []
    _await_final_flush(transcript_path)
    texts: list[str] = []
    try:
        with open(transcript_path, encoding="utf-8") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                msg = obj.get("message") or {}
                if obj.get("type") != "assistant" or msg.get("role") != "assistant":
                    continue
                content = msg.get("content")
                parts = (
                    [content]
                    if isinstance(content, str)
                    else [
                        b.get("text", "")
                        for b in content or []
                        if isinstance(b, dict) and b.get("type") == "text"
                    ]
                )
                text = "\n".join(p for p in parts if p)
                if text.strip():
                    texts = [*texts, text][-n:]
    except Exception:
        return []
    return texts


# Shared by Stop hooks that judge the FINAL message.
def _await_final_flush(transcript_path: str, timeout: float = 1.5) -> None:
    """Wait for the turn's FINAL assistant message to reach the transcript.

    The Stop hook can fire before that last message is written. Reading the file
    then yields the PREVIOUS assistant text — which, mid-turn, is usually a
    one-line "about to run X" narration — so the gate judges a message the user
    never saw as final, and its complaint makes no sense against what is on
    screen. Observed twice on 2026-07-27 in one session: two Stop gates (terse,
    persist) flagged a "Let me check…" preamble and a "say go" handoff, both
    from the prior message while the real final answer had
    already been delivered. Confirmed by replaying the hook's own extractor over
    the transcript afterwards: the matched text sat at message #40 of 41.

    Poll until an assistant record carrying a text block is the file's tail.
    Fails OPEN on timeout or any error — a gate must never wedge a turn.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            tail = None
            with open(transcript_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        tail = line
            obj = json.loads(tail) if tail else {}
            if obj.get("type") == "assistant":
                content = (obj.get("message") or {}).get("content")
                if isinstance(content, list) and any(
                    isinstance(b, dict)
                    and b.get("type") == "text"
                    and b.get("text", "").strip()
                    for b in content
                ):
                    return
        except Exception:
            return
        time.sleep(0.05)


CD = re.compile(r"(?:^|[;&|(])\s*cd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|)]+)")


COMMIT = re.compile(r"\bgit\b(?:\s+-C\s+(\S+))?(?:\s+-c\s+\S+)*\s+commit\b")


def git_lines(repo: Path, *args: str) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=10
    ).stdout
    return [l for l in out.splitlines() if l.strip()]


def start_dir(command: str, cwd: str) -> Path:
    """The folder a shell command runs in: its last `cd`, else cwd."""
    start = Path(cwd)
    cds = CD.findall(command)
    if cds:
        start = (start / Path(cds[-1].strip("'\"")).expanduser()).resolve()
    return start


def commit_files(command: str, start: Path) -> tuple[Path | None, list[str]]:
    """The repo a `git commit` command commits in, and the files it commits."""
    m = COMMIT.search(command)
    if m.group(1):
        start = (start / Path(m.group(1).strip("'\"")).expanduser()).resolve()
    repo = repo_of(start)
    if repo is None:
        return None, []
    files = git_lines(repo, "diff", "--cached", "--name-only")
    try:
        words = shlex.split(command[m.end() :])
    except ValueError:
        words = command[m.end() :].split()
    if "--" in words:
        files += words[words.index("--") + 1 :]
    if any(
        w == "-a" or w == "--all" or re.fullmatch(r"-[a-zA-Z]*a[a-zA-Z]*", w)
        for w in words
    ):
        files += git_lines(repo, "diff", "--name-only")
    return repo, files


def config_inventory(home: Path | None = None) -> str:
    """What ~/.claude already has, one line each: read this before adding or changing any of it.
    Shown by rm-root-guard at the first config write of a session and by on-prompt.py when a
    prompt talks about the config."""
    import ast

    home = home or Path.home() / ".claude"
    hooks = Path(__file__).resolve().parent

    def first_line(text: str) -> str:
        line = next((l.strip() for l in (text or "").splitlines() if l.strip()), "")
        return line[:110]

    out = ["Claude config inventory. The config is kept lean: extend one of these before adding anything."]
    for f in sorted(hooks.glob("*.py")):
        if f.name.startswith("test_") or f.name in ("hooktest.py",):
            continue
        try:
            doc = ast.get_docstring(ast.parse(f.read_text())) or ""
        except (OSError, SyntaxError):
            doc = ""
        out.append(f"  hook {f.name}: {first_line(doc)}")
    helpers = [n.name for n in ast.parse(Path(__file__).read_text()).body
               if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
    out.append("  hook_common.py helpers: " + ", ".join(helpers))
    for f in sorted(home.glob("skills/*/SKILL.md")):
        m = re.search(r"^description:\s*(.+)$", f.read_text(), re.M)
        out.append(f"  skill {f.parent.name}: {first_line(m.group(1) if m else '')}")
    for f in sorted(home.glob("lessons/*.md")):
        body = re.sub(r"\A---\n.*?\n---\n", "", f.read_text(), flags=re.S)
        out.append(f"  lesson {f.stem}: {first_line(re.sub(r'[*]|\[rule:[^]]*\]', '', body))}")
    bins = sorted(p.name for p in home.glob("bin/*"))
    if bins:
        out.append("  bin: " + ", ".join(bins))
    try:
        events = json.loads((home / "settings.json").read_text()).get("hooks", {})
    except (OSError, ValueError):
        events = {}
    for event, groups in events.items():
        for g in groups:
            names = [Path(h.get("command", "").split()[-1]).name for h in g.get("hooks", [])]
            out.append(f"  settings {event}[{g.get('matcher', '*')}]: {', '.join(names)}")
    return "\n".join(out)

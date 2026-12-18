#!/usr/bin/python3
"""
PreToolUse guard (Bash): a shell command never wipes a root folder or writes the frozen config.

1. A recursive delete never takes a whole root folder. Blocks `rm -r` (any
   spelling of the flag) whose target is /, the home folder, ~/code or
   ~/Documents, a folder above one of them, or everything inside one
   (`~/code/*`). Every other delete runs as asked.

2. The frozen Claude config (CLAUDE.md, settings, hooks/, skills/,
   output-styles/, every projects/*/memory/) changes only when the
   user's latest prompt says "change the config". Covers Write/Edit/MultiEdit
   and shell writes: `>`, `sed -i`, `cp`, `mv`, `python -c "open(…, 'w')"`, a
   heredoc script, `git checkout` in ~/.claude, and a path built from a shell
   variable (`> $f.new; mv $f.new $f` slipped through once, 2026-12-09).
   Reads stay open. Not caught: a script file that writes there (`python3 x.py`).
3. Unlocked, the first config write of a session is still refused once, with
   the inventory of what the config already has (hook_common.config_inventory):
   the config is kept lean, so extend what exists before adding anything.

Reads JSON from stdin (Claude Code hook protocol). Exit 0 allow / 2 block.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hook_common import (
    command_segments,
    config_inventory,
    content_of,
    elide_commit_msgs,
    hook_payload,
    is_user_prompt,
    iter_transcript,
    repo_of,
    shell_words,
    split_commands,
    start_dir,
    strip_wrappers,
)

SHELLS = {"bash", "sh", "zsh", "dash"}


def protected() -> list[str]:
    home = os.path.expanduser("~")
    return ["/", home, f"{home}/code", f"{home}/Documents"]


def target(arg: str, cwd: str) -> str:
    path = os.path.expandvars(os.path.expanduser(arg))
    for tail in ("/*", "/.*", "/"):
        if path.endswith(tail) and len(path) > len(tail):
            path = path[: -len(tail)]
    return os.path.normpath(os.path.join(cwd, path)).lower()  # macOS disks ignore case


def hits_root(path: str) -> bool:
    for root in protected():
        root = root.lower()
        if path == root or root.startswith(path.rstrip("/") + "/"):
            return True
    return False


def recursive(flags: list[str]) -> bool:
    return any(f == "--recursive" or (not f.startswith("--") and ("r" in f or "R" in f)) for f in flags)


def blocked(command: str, cwd: str) -> str | None:
    for argv in command_segments(elide_commit_msgs(command)):
        argv = strip_wrappers(argv)
        if not argv:
            continue
        name = os.path.basename(argv[0])
        if name in SHELLS and "-c" in argv[1:-1]:
            inner = blocked(argv[argv.index("-c") + 1], cwd)
            if inner:
                return inner
        if name != "rm":
            continue
        flags = [a for a in argv[1:] if a.startswith("-") and a != "-"]
        if not recursive(flags):
            continue
        for arg in argv[1:]:
            if not arg.startswith("-") and hits_root(target(arg, cwd)):
                return arg
    return None



# --- 2. the frozen config ---

UNLOCK = re.compile(r"\bchange\s+(?:the\s+)?config\b", re.I)
INTERPRETERS = {"python", "python3", "node", "bun", "deno", "ruby", "perl", "osascript", "swift"}
ANY_ARG = {"mv", "rm", "trash", "touch", "mkdir", "rmdir", "chmod", "chown", "truncate", "tee",
           "unlink", "tar", "unzip", "patch", "shred", "dd"}
DEST_LAST = {"cp", "install", "ditto", "rsync", "ln", "scp"}
IN_PLACE = {"sed", "gsed", "perl", "ruby"}
GIT_WRITES = {"checkout", "restore", "reset", "stash", "rm", "mv", "apply", "am", "cherry-pick",
              "revert", "merge", "pull", "rebase", "clean", "switch"}
WRITE_CODE = re.compile(
    r"write|['\"][wax]b?\+?['\"]|unlink|remove|rename|rmtree|copy|move|replace|dump\(|truncate"
    r"|mkdir|symlink|chmod|do shell script", re.I)
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)^\1\s*$", re.S | re.M)
REDIRECT = re.compile(r"(?<![<>&\d-])(?:\d|&)?>>?\|?\s*(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)")
FROZEN_NAMES = re.compile(r"CLAUDE\.md|settings(?:\.local)?\.json|hooks|skills|output-styles|memory", re.I)


def claude_dir() -> str:
    return os.path.join(os.path.expanduser("~"), ".claude").lower()


def frozen(path: str) -> bool:
    """`path` (absolute) is frozen config, or a folder that holds some."""
    c, p = claude_dir(), path.lower().rstrip("/")
    if "$" in p:  # a shell variable we can't expand: frozen when it sits in ~/.claude or a frozen folder
        head = p[: p.index("$")].rstrip("/")
        return head == c or frozen(head)
    if p == c or not p.startswith(c + "/"):
        return p == c
    rel = p[len(c) + 1:].split("/")
    if len(rel) == 1 and rel[0] in ("claude.md", "settings.json", "settings.local.json"):
        return True
    if rel[0] in ("hooks", "skills", "output-styles"):
        return True
    if rel[0] == "projects":
        return len(rel) < 3 or rel[2] == "memory"
    return False


def resolve(word: str, base: Path) -> str:
    word = word.strip("'\"")
    if "=" in word and not word.startswith(("/", "~", "$", ".")):
        word = word.split("=", 1)[1]  # dd of=…, --target=…
    home = os.path.expanduser("~")
    word = re.sub(r"^(\$HOME|\$\{HOME\})", home, word)
    return os.path.normpath(os.path.join(str(base), os.path.expanduser(word)))


def code_hits(code: str, base: Path) -> bool:
    """Interpreter code that names a frozen path and writes something."""
    if not WRITE_CODE.search(code):
        return False
    home = re.escape(os.path.expanduser("~"))
    for m in re.finditer(rf"(?:~|\$HOME|\$\{{HOME\}}|{home})/\.claude[^\s'\"),;]*", code, re.I):
        if frozen(resolve(m.group(0), base)):
            return True
    inside = str(base).lower().startswith(claude_dir())
    return inside and bool(FROZEN_NAMES.search(code))


def segment_hit(raw: str, base: Path) -> str | None:
    words = strip_wrappers(shell_words(raw))
    if not words:
        return None
    for m in REDIRECT.finditer(raw):
        target = m.group(1)
        if not target.startswith("&") and frozen(resolve(target, base)):
            return target
    name = os.path.basename(words[0].lstrip("({"))
    args = [w for w in words[1:] if w not in (">", ">>")]
    plain = [a for a in args if not a.startswith("-")]
    if name in SHELLS and "-c" in args[:-1]:
        return freeze_hit(args[args.index("-c") + 1], base)
    in_place = any(re.match(r"^-[a-zA-Z]*i", a) or a.startswith("--in-place") for a in args)
    if name in INTERPRETERS or name.startswith("python"):
        if name in IN_PLACE and in_place:
            pass
        elif code_hits(" ".join(args), base):
            return f"{name} code"
        else:
            return None
    if name in IN_PLACE and not in_place:
        return None
    if name in DEST_LAST:
        targets = plain[-1:]
    elif name in ANY_ARG or name in IN_PLACE:
        targets = plain
    elif name == "git":
        return git_hit(args, base)
    else:
        return None
    for t in targets:
        if frozen(resolve(t, base)):
            return t
    return None


def git_hit(args: list[str], base: Path) -> str | None:
    where, i = base, 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "-C" and i + 1 < len(args):
            where = Path(resolve(args[i + 1], base))
            i += 1
        elif args[i] == "-c":
            i += 1
        i += 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1:]
    repo = repo_of(where)
    if repo is None or str(repo).lower().rstrip("/") != claude_dir() or sub not in GIT_WRITES:
        return None
    if sub == "stash" and rest[:1] and rest[0] in ("list", "show"):
        return None
    if sub == "reset" and not {"--hard", "--merge", "--keep"} & set(rest):
        return None
    if sub == "restore" and "--staged" in rest and "--worktree" not in rest:
        return None
    if sub == "rm" and "--cached" in rest:
        return None
    return f"git {sub} in ~/.claude"


def freeze_hit(command: str, base: Path) -> str | None:
    command = elide_commit_msgs(command)
    for m in HEREDOC.finditer(command):
        head = command[command.rfind("\n", 0, m.start()) + 1:m.start()]
        words = strip_wrappers(shell_words(split_commands(head)[-1]))
        name = os.path.basename(words[0]) if words else ""
        body = m.group(2)
        if name in SHELLS:
            hit = freeze_hit(body, base)
            if hit:
                return hit
        elif (name in INTERPRETERS or name.startswith("python")) and code_hits(body, base):
            return f"{name} heredoc"
    for raw in split_commands(HEREDOC.sub("<<heredoc", command)):
        hit = segment_hit(raw, base)
        if hit:
            return hit
    return None


def unlocked(transcript_path: str | None) -> bool:
    """The user's latest prompt says "change the config"."""
    last = ""
    for obj in iter_transcript(transcript_path, tail_bytes=8_000_000):
        if is_user_prompt(obj):
            c = content_of(obj)
            last = c if isinstance(c, str) else " ".join(
                b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return bool(UNLOCK.search(last))


EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}


def config_write(payload: dict, hit: str) -> int:
    """A write to the frozen config: blocked unless unlocked; the first unlocked one shows the inventory."""
    if not unlocked(payload.get("transcript_path")):
        sys.stderr.write(
            f"BLOCKED by rm-root-guard: this writes to the frozen Claude config ({hit}).\n"
            "  CLAUDE.md, settings, hooks/, skills/, output-styles/ and memories change only\n"
            "  when the user's latest message says \"change the config\". Don't work around this: stop and\n"
            "  tell the user what you wanted to change and why.\n"
        )
        return 2
    seen = Path.home() / ".claude" / "state" / "config-inventory-seen"
    sid = str(payload.get("session_id") or "")
    if sid and sid in (seen.read_text().split() if seen.exists() else []):
        return 0
    seen.parent.mkdir(parents=True, exist_ok=True)
    with seen.open("a") as f:
        f.write(sid + "\n")
    sys.stderr.write(
        f"BLOCKED once by rm-root-guard: first config write this session ({hit}). Check it against what\n"
        "the config already has. Reuse or extend before adding; delete what this replaces. If the change\n"
        "still stands, retry it.\n\n" + config_inventory() + "\n"
    )
    return 2


def main() -> int:
    payload = hook_payload()
    if payload.get("tool_name") in EDIT_TOOLS:
        path = str((payload.get("tool_input") or {}).get("file_path") or "")
        return config_write(payload, path) if path and frozen(resolve(path, Path("/"))) else 0
    if payload.get("tool_name") != "Bash":
        return 0
    command = (payload.get("tool_input") or {}).get("command", "")
    cwd = payload.get("cwd") or os.getcwd()
    hit = blocked(command, cwd)
    if hit:
        sys.stderr.write(
            f"BLOCKED by rm-root-guard: `rm -r {hit}` would wipe a whole root folder "
            f"(/, ~, ~/code or ~/Documents).\n"
            f"  Fix: name the exact subfolder to delete, e.g. rm -rf ~/code/<app>/dist\n"
        )
        return 2
    hit = freeze_hit(command, start_dir(command, cwd))
    return config_write(payload, hit) if hit else 0


if __name__ == "__main__":
    sys.exit(main())

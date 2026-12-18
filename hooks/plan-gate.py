#!/usr/bin/python3
"""Stop hook: an autopilot session keeps building until the plan is done,
handing off to a fresh session instead of stopping.

It runs only when CLAUDE_AUTOPILOT=1 is set in the session's shell. Without it, a chat in any repo with open plan lines
would be forced to keep building.

The plan is the one in the git root of the event's `cwd` (plan_lines.plan_of).
The root's folder name picks the group: in a `gaps-seller` worktree only the
sections the "Who builds which gaps" row for `gaps-seller` names count; on
main, only the sections no row names (plan_lines.main_part).

It blocks a stop while the plan has open lines (not BLOCKED(...)) and no
`claude-handoff restart` ran. It passes after MAX_BLOCKS in a row, on STOP,
"RESET recommended", or a question that led to no work.

Design gate (every session, autopilot or not): when the last turn changed a
design file (a canvas board, a part in components/ui, the token sheet,
styles.css or the Tailwind mapping) in a repo with docs/DESIGN.md, by Edit or
Write or by a shell command (git's changed files, written since the turn
began), `claude -p --model sonnet` reads the change against DESIGN.md and the
parts in components/ui. Its answer starts with one line, "Design system:
consistent · new token: none · new part: none" or the breaks and what is new.
It blocks with "DESIGN GATE: ..." unless that line says consistent and nothing
new, at most MAX_BLOCKS times in a row. The same check on demand, for the
line at the top of a board ask: plan-gate.py --design-check <repo> <file>... A timeout, an error or no `claude` lets the stop through. Bypass (user
only): CLAUDE_SKIP_DESIGN_GATE=1.

Tab gate (every session): blocks while this session left open a Claude in
Chrome tab or the pixel/safari browser it opened, at most MAX_BLOCKS times in
a row; STOP lets it through. Bypass (user only): CLAUDE_SKIP_TAB_GATE=1.

Block: print {"decision": "block", "reason": ...} and exit 0. Any read error
lets the stop through. Tests: cd ~/.claude/hooks && python3 -m unittest test_plan_gate
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan_lines import git_root, group_part, open_lines, plan_of  # noqa: E402
from hook_common import hook_payload, is_user_prompt, load_transcript, repo_of, stop_block, streak_reason

WORK_TOOLS = {"Bash", "Edit", "Write", "MultiEdit", "NotebookEdit", "Agent"}
BYPASS = "Bypass (user only): export CLAUDE_SKIP_PLAN_GATE=1"
STREAKS = Path.home() / ".claude" / "state" / "plan-gate"
MAX_BLOCKS = 3
IMAGE_REF = re.compile(r"\[Image[^\]]*\]")
DESIGN_FILES = re.compile(
    r"(?:^|/)(?:canvas/[^/]+\.tsx|components/ui/[^/]+|design-tokens\.css|styles\.css|tailwind\.config\.ts)$"
)
CONSISTENT = "Design system: consistent · new token: none · new part: none"
DESIGN_STREAKS = Path.home() / ".claude" / "state" / "design-gate"
DESIGN_BYPASS = "Bypass (user only): export CLAUDE_SKIP_DESIGN_GATE=1"
DESIGN_TIMEOUT = 90
TAB_STREAKS = Path.home() / ".claude" / "state" / "tab-gate"
TAB_BYPASS = "Bypass (user only): export CLAUDE_SKIP_TAB_GATE=1"
DESIGN_PROMPT = f"""You check one change to a web app against its design system. Below: the design system \
(docs/DESIGN.md), the shared parts in components/ui, and the change (a git diff or whole files).

A break: a colour, font, size, radius, shadow or motion outside the tokens; a fixed style={{{{...}}}} value; an \
icon drawn outside the icon set; something drawn by hand that a part in components/ui already is (a row, a \
card title, a mark, a sheet head); a part used against its own rule (its comment in the code) or against a \
rule DESIGN.md writes down: the shapes of cards and rows, which button variant an action gets (one look for \
every action in one list, one main button per screen), words that must not wrap, ticks, errors the way the \
app's forms show them; a new shared part with no components-page entry; a screen change missing the phone, \
tablet or computer width where it matters; anything else DESIGN.md bans.
New: a token or a part the change needs that the token list or components/ui does not have. Drawing it by \
hand in the change is a break; naming it here is the answer.

The first line of your answer is exactly
{CONSISTENT}
when nothing breaks and nothing new is needed. Otherwise it is
Design system: <n> breaks · new token: <name or none> · new part: <name or none>
then one line per break: file:line, what breaks, the fix. Only real breaks you can point to in the change, \
no style opinions."""


def main_note(plan: str, worktree: str) -> str:
    """On main, while the plan's group table gives sections to branches: those
    lines are built on their branch, so main merges them instead of building."""
    rows = [r.split("|") for r in re.findall(r"^\|.*\|$", plan, re.M)]
    branches = [b for r in rows if len(r) > 3 for b in re.findall(r"`([^`]+)`", r[-2])]
    if not branches or worktree in branches:
        return ""
    names = ", ".join(f"`{b}`" for b in branches)
    return (
        f" Lines in the sections the group table gives to {names} are built on those branches, never on main: "
        "when a branch has commits main lacks (`git log main..<branch>`), merge it into main and run the checks."
    )


def last_words(records: list[dict]) -> str:
    """The session's last assistant text, unless a tool call came after it: then it was narration the
    session acted on, not its last word (the transcript can lag the final message)."""
    for obj in reversed(records):
        if obj.get("type") == "assistant":
            if any(True for _ in _tool_uses(obj)):
                return ""
            text = _text(_content(obj)).strip()
            if text:
                return text
    return ""


def did_work(records: list[dict]) -> bool:
    return any(b.get("name") in WORK_TOOLS for obj in records for b in _tool_uses(obj))


def _content(obj: dict) -> list | str:
    return (obj.get("message") or {}).get("content") or []


def _text(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for b in content:
        if isinstance(b, dict) and b.get("type") == "text":
            parts.append(b.get("text", ""))
        elif isinstance(b, dict) and b.get("type") == "tool_result":
            parts.append(_text(b.get("content") or []))
    return " ".join(parts)


def _tool_uses(obj: dict):
    c = _content(obj)
    if obj.get("type") == "assistant" and isinstance(c, list):
        yield from (b for b in c if isinstance(b, dict) and b.get("type") == "tool_use")


def handed_off(records: list[dict]) -> bool:
    for obj in records:
        for b in _tool_uses(obj):
            name = str(b.get("name", ""))
            if name == "Bash" and "claude-handoff restart" in str((b.get("input") or {}).get("command", "")):
                return True
            if "start_session" in name:
                return True
    return False


def last_turn(records: list[dict]) -> tuple[str, int]:
    """(the user's last message, work calls made since it)."""
    start, prompt = 0, ""
    for i, obj in enumerate(records):
        if is_user_prompt(obj):
            start, prompt = i + 1, _text(_content(obj))
    work = sum(1 for obj in records[start:] for b in _tool_uses(obj) if b.get("name") in WORK_TOOLS)
    return prompt.strip(), work


def asked(prompt: str) -> bool:
    """The user asked a question: a "?" in their own words (pasted image refs often come after it)."""
    return "?" in IMAGE_REF.sub("", prompt)


def evaluate(records: list[dict], streak: int, plan: str = "", worktree: str = "") -> str:
    """The block reason, or "" to let the stop through. `streak` counts the
    blocks already made in a row for this session; `worktree` is the folder
    the session runs in, which picks its group's lines."""
    if streak >= MAX_BLOCKS:
        return ""
    prompt, work = last_turn(records)
    if re.match(r"^STOP\b", prompt):
        return ""
    if asked(prompt) and work == 0:
        return ""
    if "RESET recommended" in last_words(records):
        return ""
    left = open_lines(group_part(plan, worktree))
    if left and did_work(records) and not handed_off(records):
        return (
            f"PLAN GATE: the plan still has {left} open lines for this session and no fresh session has started. "
            "Keep building the next open line. When this session's context is full, run /handoff and end "
            "with `claude-handoff restart <file>` as the last tool call. Run every command yourself; never "
            "ask the user to run one. Stop only for a step only the user can do (write it as "
            "`- [ ] BLOCKED(user): <part>: <why>` in the plan first) or the same problem failing "
            "3 times (say RESET recommended)." + main_note(plan, worktree) + "\n\n" + BYPASS
        )
    return ""


def _turn_start(records: list[dict]) -> tuple[int, float | None]:
    """(index after the user's last message, its time in epoch seconds or None)."""
    start, when = 0, None
    for i, obj in enumerate(records):
        if is_user_prompt(obj):
            start, when = i + 1, obj.get("timestamp")
    try:
        from datetime import datetime

        return start, datetime.fromisoformat(str(when).replace("Z", "+00:00")).timestamp() if when else None
    except ValueError:
        return start, None


def shell_design_files(root: Path, since: float) -> list[str]:
    """Design files git shows changed (uncommitted, or in commits since `since`) and written since `since`:
    what a shell command (sed, a script) changed, which no Edit or Write call names."""
    names = [l[3:].split(" -> ")[-1] for l in _git(root, "status", "--porcelain", "-uall").splitlines()]
    names += _git(root, "log", f"--since=@{int(since)}", "--name-only", "--format=").split()
    out: list[str] = []
    for n in names:
        f = root / n.strip('"')
        try:
            if DESIGN_FILES.search(n) and f.stat().st_mtime >= since and str(f) not in out:
                out.append(str(f))
        except OSError:
            pass
    return out


def design_files(records: list[dict], cwd: str = "") -> list[str]:
    """The design files the last turn changed: its Edit, MultiEdit or Write calls, and, when it ran a
    shell command, the ones git shows changed since the turn began in the repo of `cwd`."""
    start, since = _turn_start(records)
    seen: list[str] = []
    shell = False
    for obj in records[start:]:
        for b in _tool_uses(obj):
            if b.get("name") in ("Edit", "MultiEdit", "Write"):
                f = str((b.get("input") or {}).get("file_path") or "")
                if DESIGN_FILES.search(f) and f not in seen:
                    seen.append(f)
            shell = shell or b.get("name") == "Bash"
    root = repo_of(Path(cwd)) if shell and cwd and since else None
    if root:
        seen += [f for f in shell_design_files(root, since) if f not in seen]
    return seen


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def design_change(root: Path, files: list[str]) -> str:
    """The change to `files`: the uncommitted diff and new files whole, else the last commits that touched them."""
    rel = []
    for f in files:
        try:
            rel.append(str(Path(f).resolve().relative_to(root.resolve())))
        except ValueError:
            pass
    if not rel:
        return ""
    out = _git(root, "diff", "HEAD", "--", *rel)
    for f in _git(root, "ls-files", "--others", "--exclude-standard", "--", *rel).split():
        try:
            out += f"\n--- new file {f}\n" + (root / f).read_text(encoding="utf-8")
        except OSError:
            pass
    if not out.strip():
        out = _git(root, "log", "-p", "-n", "3", "--format=commit %h %s", "--", *rel)
    return out[:60000]


def design_check(root: Path, change: str) -> str:
    """Sonnet's answer on `change` against the repo's design system; "" when it can't be asked."""
    if not (root / "docs" / "DESIGN.md").exists() or not shutil.which("claude") or not change.strip():
        return ""
    try:
        rules = (root / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    parts = ", ".join(sorted(p.stem for p in root.glob("**/components/ui/*.tsx") if "node_modules" not in p.parts))
    text = f"{DESIGN_PROMPT}\n\n# DESIGN.md\n{rules}\n\n# Parts in components/ui\n{parts}\n\n# The change\n{change}"
    try:
        r = subprocess.run(
            ["claude", "-p", "--model", "sonnet"],
            input=text,
            capture_output=True,
            text=True,
            timeout=DESIGN_TIMEOUT,
            cwd=str(root),
            env={**os.environ, "CLAUDE_SKIP_DESIGN_GATE": "1", "CLAUDE_SKIP_PLAN_GATE": "1"},
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def design_gate(records: list[dict], streak: int, cwd: str = "") -> str:
    """The DESIGN GATE block reason, or "" to let the stop through."""
    if streak >= MAX_BLOCKS:
        return ""
    files = design_files(records, cwd)
    root = repo_of(Path(files[0]).parent) if files else None
    if not root:
        return ""
    answer = design_check(root, design_change(root, files))
    if not answer or CONSISTENT in answer.splitlines()[0] or re.match(r"^\W*OK\W*$", answer):
        return ""
    return (
        "DESIGN GATE: this turn's design change breaks the design system (docs/DESIGN.md), or needs something new:\n"
        + answer[:4000]
        + "\n\nFix each break, or say in one line why it is not one. A new token or part goes into the design "
        "system first (the token sheet and DESIGN.md, or components/ui and the components page), and the "
        "board ask names it to the owner.\n\n" + DESIGN_BYPASS
    )


def design_check_cli(args: list[str]) -> int:
    """plan-gate.py --design-check <repo> <file>...: the check on whole files, its answer printed."""
    if len(args) < 2:
        print("usage: plan-gate.py --design-check <repo> <file>...", file=sys.stderr)
        return 2
    root = Path(args[0]).resolve()
    change = ""
    for f in args[1:]:
        try:
            change += f"\n--- file {f}\n" + Path(f).read_text(encoding="utf-8")
        except OSError as e:
            print(f"can't read {f}: {e}", file=sys.stderr)
            return 2
    answer = design_check(root, change)
    if not answer:
        print("design check: no answer (no docs/DESIGN.md, no claude, or it failed)", file=sys.stderr)
        return 1
    print(answer)
    return 0


def open_browsers(records: list[dict]) -> list[str]:
    """What this session opened and left open: Claude in Chrome tabs (tabs_create_mcp, or tabs_context_mcp
    with createIfEmpty, minus tabs_close_mcp), and a pixel or safari browser used after its last browser_close."""
    # a call that failed (its tool_result is_error) opened or closed nothing
    failed = {
        b.get("tool_use_id")
        for obj in records
        if obj.get("type") == "user" and isinstance(_content(obj), list)
        for b in _content(obj)
        if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error")
    }
    tabs, used = 0, {}
    for obj in records:
        for b in _tool_uses(obj):
            if b.get("id") in failed:
                continue
            name = str(b.get("name", ""))
            if name.endswith("__tabs_create_mcp") or (
                name.endswith("__tabs_context_mcp") and (b.get("input") or {}).get("createIfEmpty")
            ):
                tabs += 1
            elif name.endswith("__tabs_close_mcp"):
                tabs = max(0, tabs - 1)
            m = re.match(r"mcp__(pixel|safari)__(\w+)", name)
            if m:
                used[m.group(1)] = m.group(2) != "browser_close"
    left = [f"{tabs} Chrome tab(s): tabs_context_mcp, then tabs_close_mcp on each"] if tabs else []
    return left + [f"the {tool} browser: mcp__{tool}__browser_close" for tool, open_ in used.items() if open_]


def tab_gate(records: list[dict], streak: int) -> str:
    """The TAB GATE block reason, or "" to let the stop through."""
    left = open_browsers(records)
    if streak >= MAX_BLOCKS or not left or re.match(r"^STOP\b", last_turn(records)[0]):
        return ""
    return "TAB GATE: close what this session opened before you stop: " + "; ".join(left) + ".\n\n" + TAB_BYPASS


def main() -> int:
    autopilot = os.environ.get("CLAUDE_AUTOPILOT") == "1"
    skip_design = os.environ.get("CLAUDE_SKIP_DESIGN_GATE", "") not in ("", "0")
    skip_plan = os.environ.get("CLAUDE_SKIP_PLAN_GATE", "") not in ("", "0")
    skip_tabs = os.environ.get("CLAUDE_SKIP_TAB_GATE", "") not in ("", "0")
    if skip_design and skip_plan and skip_tabs:
        return 0
    event = hook_payload()
    records = load_transcript(event.get("transcript_path"))
    if not records:
        return 0
    if not skip_tabs:
        reason = streak_reason(event, TAB_STREAKS, lambda streak: tab_gate(records, streak))
        if reason:
            stop_block(reason)
            return 0
    if not skip_design:
        reason = streak_reason(event, DESIGN_STREAKS, lambda streak: design_gate(records, streak, str(event.get("cwd") or "")))
        if reason:
            stop_block(reason)
            return 0
    if skip_plan:
        return 0
    if not autopilot:
        return 0
    root = git_root(str(event.get("cwd") or ""))
    path = plan_of(root)
    try:
        plan = path.read_text(encoding="utf-8") if path else ""
    except OSError:
        plan = ""
    reason = streak_reason(event, STREAKS, lambda streak: evaluate(records, streak, plan, root.name if root else ""))
    if reason:
        stop_block(reason)
    return 0


if __name__ == "__main__":
    sys.exit(design_check_cli(sys.argv[2:]) if sys.argv[1:2] == ["--design-check"] else main())

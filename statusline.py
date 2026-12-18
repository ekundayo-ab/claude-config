#!/usr/bin/env python3
"""Claude Code status line. Standard library only.

Shows folder, git branch, model and its mode (effort level, "fast" when fast
mode is on), then context used, 5-hour limit, weekly limit and session cost.
The last lines count down each credit in ~/.config/me/credits.md (red in its last week), the Claude API credit
among them, so no credit runs out unused. That file is the one place: nothing about a credit is typed in here.

The first line sits in a rounded box drawn to its own width, so it reads as
one block apart from the lines below.

Claude Code sends the session data as JSON on stdin and may set COLUMNS (or
terminal_width in JSON). When neither is set, live terminal width is queried
from the controlling TTY or tmux pane so narrow/mobile screens never overflow.
A wide pane gets everything on one line. Narrower panes move usage below the
box, stepping down detail and packing meters cleanly across wrapped rows so
bars and reset times stay readable at every width without cutting off.

Colour: 24-bit when COLORTERM is truecolor/24bit, else 256 colours, none when
NO_COLOR is set. A limit at 90% or more blinks.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import fcntl
import json
import os
import re
import struct
import subprocess
import sys
import termios
import time
import unicodedata

# Palette for dark terminals.
CYAN = (125, 207, 255)
VIOLET = (187, 154, 247)
ORANGE = (255, 140, 90)
LABEL = (200, 210, 250)
SOFT = (160, 172, 214)
TRACK = (52, 58, 86)
DIVIDER = (98, 108, 150)
TEAL = (115, 218, 202)
GREEN = (158, 206, 106)
YELLOW = (255, 204, 102)
RED = (247, 118, 142)

BLINK_AT = 90
ANSI = re.compile(r"\033\[[0-9;]*m")

# (bar cells, detail): detail 2 = token counts + "resets <date/time>", 1 = compact date/time, 0 = none.
SINGLE_LINE_LAYOUTS = [(10, 2), (8, 2), (10, 1), (8, 1), (6, 1), (4, 1)]
# Layouts rich enough to share one line with the folder and model.
ONE_LINE_LAYOUTS = SINGLE_LINE_LAYOUTS[:5]
# Multi-line wrapped layouts for tablets and mobile screens (keeps bars + reset times legible).
WRAP_LAYOUTS = [(6, 2), (6, 1), (4, 1), (4, 0), (0, 1), (0, 0)]


def use_color() -> bool:
    return "NO_COLOR" not in os.environ


def truecolor() -> bool:
    return os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")


def paint(text: str, rgb: tuple[int, int, int], bold: bool = False, blink: bool = False) -> str:
    if not text or not use_color():
        return text
    r, g, b = rgb
    if truecolor():
        color = f"38;2;{r};{g};{b}"
    else:
        color = f"38;5;{16 + 36 * round(r / 51) + 6 * round(g / 51) + round(b / 51)}"
    attrs = ("1;" if bold else "") + ("5;" if blink else "")
    return f"\033[{attrs}{color}m{text}\033[0m"


def char_width(ch: str) -> int:
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Cf", "Mn", "Me"):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def width(text: str) -> int:
    return sum(char_width(ch) for ch in ANSI.sub("", text))


def truncate_plain(text: str, max_w: int) -> str:
    if max_w <= 0:
        return ""
    if width(text) <= max_w:
        return text
    if max_w == 1:
        return "…"
    out: list[str] = []
    used = 0
    limit = max_w - 1
    for ch in text:
        cw = char_width(ch)
        if used + cw > limit:
            break
        out.append(ch)
        used += cw
    return "".join(out) + "…"


def truncate_left(text: str, max_w: int) -> str:
    if max_w <= 0:
        return ""
    if width(text) <= max_w:
        return text
    if max_w == 1:
        return "…"
    rev: list[str] = []
    used = 0
    limit = max_w - 1
    for ch in reversed(text):
        cw = char_width(ch)
        if used + cw > limit:
            break
        rev.append(ch)
        used += cw
    return "…" + "".join(reversed(rev))


def truncate_ansi(text: str, max_w: int) -> str:
    if max_w <= 0:
        return ""
    if width(text) <= max_w:
        return text
    if max_w == 1:
        return "…"
    out: list[str] = []
    used = 0
    limit = max_w - 1
    has_ansi = False
    pos = 0
    for m in ANSI.finditer(text):
        chunk = text[pos : m.start()]
        for ch in chunk:
            cw = char_width(ch)
            if used + cw > limit:
                out.append("…")
                if has_ansi:
                    out.append("\033[0m")
                return "".join(out)
            out.append(ch)
            used += cw
        out.append(m.group(0))
        has_ansi = True
        pos = m.end()
    for ch in text[pos:]:
        cw = char_width(ch)
        if used + cw > limit:
            out.append("…")
            if has_ansi:
                out.append("\033[0m")
            return "".join(out)
        out.append(ch)
        used += cw
    if has_ansi:
        out.append("\033[0m")
    return "".join(out)


def mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))  # type: ignore[return-value]


def heat(fraction: float) -> tuple[int, int, int]:
    """Green up to half, yellow by 80%, red beyond."""
    f = max(0.0, min(1.0, fraction))
    if f < 0.5:
        return mix(GREEN, YELLOW, f / 0.5)
    if f < 0.8:
        return mix(YELLOW, RED, (f - 0.5) / 0.3)
    return RED


def bar(pct: float, cells: int) -> str:
    """Each filled cell takes the colour of its spot on the scale, so a full bar runs green to red."""
    filled = pct / 100 * cells
    full = min(cells, int(filled))
    half = full < cells and filled - full >= 0.5
    out = [paint("█", heat((i + 0.5) / cells)) for i in range(full)]
    if half:
        out.append(paint("▌", heat((full + 0.5) / cells)))
    rest = cells - full - int(half)
    if rest:
        out.append(paint("█" * rest, TRACK))
    return "".join(out)


def tokens(n: float) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 1000:
        return f"{round(n / 1000)}k"
    return str(round(n))


def ordinal(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        return f"{n}th"
    suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def reset_label(resets_at: float | None, now: float, compact: bool = False) -> str:
    if not resets_at or resets_at <= now:
        return ""
    now_dt = datetime.fromtimestamp(now).astimezone()
    dt = datetime.fromtimestamp(resets_at).astimezone(now_dt.tzinfo)
    if dt.second >= 30:
        dt = dt + timedelta(minutes=1)
    hour12 = dt.hour % 12 or 12
    if compact:
        ampm = "pm" if dt.hour >= 12 else "am"
        time_str = f"{hour12}:{dt.minute:02d}{ampm}"
        if dt.date() == now_dt.date():
            return time_str
        return f"{dt.strftime('%b')} {dt.day} {time_str}"
    ampm = "PM" if dt.hour >= 12 else "AM"
    time_str = f"{hour12}:{dt.minute:02d} {ampm}"
    if dt.date() == now_dt.date():
        return f"resets {time_str}"
    return f"resets {dt.strftime('%b')} {ordinal(dt.day)} {time_str}"


def meter(label: str, pct: float, cells: int, extra: str) -> str:
    pct = max(0.0, pct)
    parts = [paint(label, LABEL, bold=True)]
    if cells:
        parts.append(bar(min(pct, 100), cells))
    parts.append(paint(f"{pct:.0f}%", heat(pct / 100), bold=True, blink=pct >= BLINK_AT))
    if extra:
        parts.append(paint(extra, SOFT))
    return " ".join(parts)


def usage_segments(data: dict, cells: int, detail: int, now: float) -> list[str]:
    segs = []

    cw = data.get("context_window") or {}
    size = cw.get("context_window_size") or 0
    pct = cw.get("used_percentage") or 0
    extra = f"{tokens(pct / 100 * size)}/{tokens(size)}" if detail == 2 and size else ""
    segs.append(meter("ctx", pct, cells, extra))

    limits = data.get("rate_limits") or {}
    for key, label in (("five_hour", "5h"), ("seven_day", "week")):
        win = limits.get(key)
        if not win or win.get("used_percentage") is None:
            continue
        extra_reset = reset_label(win.get("resets_at"), now, compact=(detail == 1)) if detail else ""
        segs.append(meter(label, win["used_percentage"], cells, extra_reset))

    cost = (data.get("cost") or {}).get("total_cost_usd")
    if cost is not None:
        segs.append(paint(f"${cost:.2f}", TEAL, bold=True))
    return segs


def pack_segments(segs: list[str], room: int, divider: str) -> list[str]:
    """Pack usage segments into wrapped lines, each strictly <= room columns."""
    lines: list[str] = []
    div_w = width(divider)
    cur: list[str] = []
    cur_w = 0
    for seg in segs:
        s = seg if width(seg) <= room else truncate_ansi(seg, room)
        sw = width(s)
        if not cur:
            cur = [s]
            cur_w = sw
        elif cur_w + div_w + sw <= room:
            cur.append(s)
            cur_w += div_w + sw
        else:
            lines.append(divider.join(cur))
            cur = [s]
            cur_w = sw
    if cur:
        lines.append(divider.join(cur))
    return lines


def usage_lines(data: dict, room: int, now: float) -> list[str]:
    divider = paint(" │ ", DIVIDER)
    for cells, detail in SINGLE_LINE_LAYOUTS:
        line = divider.join(usage_segments(data, cells, detail, now))
        if width(line) <= room:
            return [line]
    # Prefer a balanced 2-row layout when bars and reset times still fit cleanly.
    for cells, detail in ((6, 2), (6, 1), (4, 1)):
        segs = usage_segments(data, cells, detail, now)
        if all(width(s) <= room for s in segs):
            packed = pack_segments(segs, room, divider)
            if len(packed) <= 2:
                return packed
    # Narrower panes (mobile): keep bars and reset times across as few rows as fit.
    for cells, detail in WRAP_LAYOUTS:
        segs = usage_segments(data, cells, detail, now)
        if all(width(s) <= room for s in segs):
            return pack_segments(segs, room, divider)
    return pack_segments(usage_segments(data, 0, 0, now), room, divider)


def branch_of(cwd: str) -> str:
    try:
        return subprocess.run(
            ["git", "-C", cwd, "branch", "--show-current"],
            capture_output=True, text=True, timeout=2,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def model_mode(data: dict) -> str:
    """Effort level plus fast mode, e.g. "high" or "xhigh fast"."""
    parts = [(data.get("effort") or {}).get("level") or ""]
    if data.get("fast_mode"):
        parts.append("fast")
    return " ".join(p for p in parts if p)


def place_line(data: dict, room: int) -> str:
    cwd = (data.get("workspace") or {}).get("current_dir") or data.get("cwd") or ""
    model = (data.get("model") or {}).get("display_name") or ""
    home = os.path.expanduser("~")
    path = "~" + cwd[len(home):] if cwd == home or cwd.startswith(home + "/") else cwd

    branch = data.get("git_branch") or (branch_of(cwd) if cwd else "")
    mode = model_mode(data) if model else ""
    # Shown left to right; try shortening a long branch before dropping it,
    # then drop branch, mode, and model in that order.
    tail = [
        paint(f"({branch})", VIOLET) if branch else "",
        paint(model, ORANGE, bold=True) if model else "",
        paint(mode, YELLOW) if mode else "",
    ]
    drop_order = [0, 2, 1]
    min_path = min(width(path), 12)
    sep = "  "

    # Try keeping a shortened branch before dropping it completely.
    if branch:
        other_w = sum(width(t) + 2 for t in tail[1:] if t)
        avail_for_branch = room - min_path - other_w - 2 - 2  # gap + parens
        if width(branch) > avail_for_branch >= 10:
            tail[0] = paint(f"({truncate_plain(branch, avail_for_branch)})", VIOLET)

    while True:
        fit = room - sum(width(t) + len(sep) for t in tail if t)
        if fit >= min_path or not drop_order:
            break
        tail[drop_order.pop(0)] = ""

    tail = [t for t in tail if t]
    fit = room - sum(width(t) + len(sep) for t in tail)
    if fit < 1 and tail:
        # Extreme narrow width: keep only path if nothing fits alongside it.
        tail = []
        fit = room
    path_fit = truncate_left(path, max(fit, 1)) if width(path) > fit else path
    joined = sep.join([paint(path_fit, CYAN, bold=True), *tail])
    return truncate_ansi(joined, room)


def frame(line: str, max_inner: int) -> list[str]:
    """Rounded box around one line, as wide as the line plus one space of padding a side."""
    clamped = truncate_ansi(line, max_inner)
    rule = "─" * (width(clamped) + 2)
    return [
        paint(f"╭{rule}╮", DIVIDER),
        paint("│ ", DIVIDER) + clamped + paint(" │", DIVIDER),
        paint(f"╰{rule}╯", DIVIDER),
    ]


def render(data: dict, room: int, now: float) -> list[str]:
    inner = max(room - 4, 4)  # the box takes "│ " and " │"
    place = place_line(data, inner)
    divider = paint(" │ ", DIVIDER)
    for cells, detail in ONE_LINE_LAYOUTS:
        line = divider.join([place, *usage_segments(data, cells, detail, now)])
        if width(line) <= inner:
            return frame(line, inner)
    return [*frame(place, inner), *usage_lines(data, room, now)]


CREDIT_URGENT_DAYS = 7
CLAUDE = "Claude API"  # this row stays when its date passes and says «expired»: a new grant means a new date in the file


CLOUD_CREDITS = Path(os.environ.get("CLAUDE_CREDITS_FILE") or Path.home() / ".config/me/credits.md")
CAPPED = re.compile(r"^capped\b", re.I)  # «capped: …» in the last column: we stop spending it, so no row


def cloud_credits(path: Path = CLOUD_CREDITS) -> list[tuple[str, str, datetime]]:
    """(name, amount, expiry) from the table rows «| name | amount | YYYY-MM-DD | … |»: the end of that day, or the
    time when the cell reads «YYYY-MM-DD HH:MM». A row whose last column starts with «capped» is left out."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?: (\d{2}:\d{2}))?", cells[2]) if len(cells) >= 3 else None
        if m and not CAPPED.match(cells[-1]):
            out.append((cells[0], cells[1], datetime.strptime(f"{m[1]} {m[2] or '23:59'}", "%Y-%m-%d %H:%M")))
    return out


LIVE_CACHE = Path(os.environ.get("CLAUDE_CREDITS_LIVE") or Path.home() / ".cache/credits-live.json")
LIVE_EVERY = 60  # seconds between background refreshes (credits_live.py): the Claude API credit each time,
# the slower clouds every 10 minutes


def live_amounts(now: float, path: Path = LIVE_CACHE) -> dict[str, str]:
    """{name: "€174.00"} ("$198.96" for the Claude API) from credits_live.py's cache; starts a refresh in the
    background when it is stale."""
    try:
        age = now - path.stat().st_mtime
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        age, data = LIVE_EVERY + 1, {}
    lock = path.with_suffix(".lock")
    if age > LIVE_EVERY and "CLAUDE_CREDITS_LIVE" not in os.environ:
        try:
            stale_lock = now - lock.stat().st_mtime > 120
        except OSError:
            stale_lock = True
        if stale_lock:
            lock.parent.mkdir(parents=True, exist_ok=True)
            lock.touch()
            subprocess.Popen([str(Path(__file__).with_name("credits_live.py"))], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {n: f"{v.get('cur', '€')}{v['left']:.2f}" for n, v in data.items() if isinstance(v, dict) and "left" in v}


def credit_lines(room: int, now: float, path: Path = CLOUD_CREDITS) -> list[str]:
    """Every credit that runs out, one aligned row each, soonest first: the rows of ~/.config/me/credits.md, the
    Claude API credit among them. Red in the last week. A credit that is spent (any zero amount), expired or
    capped shows no row: nothing left to act on."""
    current = datetime.fromtimestamp(now)
    live = live_amounts(now) if path == CLOUD_CREDITS else {}
    rows = []
    for n, a, e in cloud_credits(path):
        a = live.get(n, a)  # what is left, live (an app's ledger); the file's amount until the first pull
        if n == CLAUDE or (current < e and float(re.sub(r"[^\d.]", "", a) or 0) > 0):
            rows.append((n, a, e, n == CLAUDE))
    if not rows:  # no file, or nothing left in it
        return []
    rows.sort(key=lambda r: r[2])
    cells = []
    for name, amount, expires, claude in rows:
        when = f"{expires.strftime('%b')} {expires.day}"
        if current >= expires:  # only the Claude API row gets here
            left, short, urgent = "expired", "expired", True
            note, tail = when, "check the Console for the new grant"
        else:
            secs = (expires - current).total_seconds()
            days = int(secs // 86400)
            if days >= 1:
                left, short = ("1 day left" if days == 1 else f"{days} days left"), f"{days}d"
            else:
                hours = max(1, int(secs // 3600))
                left, short = f"{hours}h left", f"{hours}h"
            urgent = days < CREDIT_URGENT_DAYS
            note = f"expires {when}"
            tail = "use it, don't lose it"
        cells.append((name, amount, left, short, note, tail, urgent))

    def pad(i: int) -> int:
        return max(width(c[i]) for c in cells)

    wn, wa, wl, ws, we = pad(0), pad(1), pad(2), pad(3), pad(4)
    layouts = (
        lambda c: f"▪ {c[0]:<{wn}}  {c[1]:>{wa}}  {c[2]:<{wl}}  {c[4]:<{we}}  {c[5]}",
        lambda c: f"▪ {c[0]:<{wn}}  {c[1]:>{wa}}  {c[2]:<{wl}}  {c[4]}",
        lambda c: f"▪ {c[0]:<{wn}}  {c[1]:>{wa}}  {c[2]}",
        lambda c: f"▪ {c[0]:<{wn}}  {c[1]:>{wa}}  {c[3]:<{ws}}",
        lambda c: f"▪ {c[1]:>{wa}} {c[3]}",
    )
    for layout in layouts:
        texts = [layout(c).rstrip() for c in cells]
        if max(width(t) for t in texts) <= room:
            break
    return [paint(truncate_plain(t, room), RED if c[6] else YELLOW, bold=c[6]) for t, c in zip(texts, cells)]


def _ioctl_cols(fd: int) -> int:
    try:
        buf = fcntl.ioctl(fd, termios.TIOCGWINSZ, b"\x00" * 8)
        _rows, cols = struct.unpack("hh", buf[:4])
        return cols if cols > 0 else 0
    except OSError:
        return 0


def detect_columns(data: dict) -> int:
    tw = data.get("terminal_width")
    if isinstance(tw, (int, float)) and not isinstance(tw, bool) and int(tw) > 0:
        return int(tw)
    env_cols = os.environ.get("COLUMNS", "").strip()
    if env_cols.isdigit() and int(env_cols) > 0:
        return int(env_cols)
    for stream in (sys.stderr, sys.stdout, sys.stdin):
        try:
            cols = _ioctl_cols(stream.fileno())
            if cols > 0:
                return cols
        except Exception:
            pass
    try:
        fd = os.open("/dev/tty", os.O_RDONLY)
        try:
            cols = _ioctl_cols(fd)
            if cols > 0:
                return cols
        finally:
            os.close(fd)
    except OSError:
        pass
    tmux_pane = os.environ.get("TMUX_PANE", "")
    if tmux_pane:
        try:
            r = subprocess.run(
                ["tmux", "display-message", "-p", "-t", tmux_pane, "#{pane_width}"],
                capture_output=True, text=True, timeout=0.2,
            )
            if r.returncode == 0 and r.stdout.strip().isdigit() and int(r.stdout.strip()) > 0:
                return int(r.stdout.strip())
        except Exception:
            pass
    return 80


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    cols = detect_columns(data)
    room = max(cols - 4, 16) if cols >= 20 else max(cols - 2, 12)
    now = time.time()
    print("\n".join([*render(data, room, now), *credit_lines(room, now)]))


if __name__ == "__main__":
    main()

#!/usr/bin/python3
"""Tests for statusline.py.

    python3 test_statusline.py
"""

from __future__ import annotations

from datetime import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ["CLAUDE_CREDITS_FILE"] = "/nonexistent/credits.md"  # the line-count tests see no cloud credits
import statusline

SCRIPT = Path(__file__).with_name("statusline.py")
ANSI = re.compile(r"\033\[[0-9;]*m")


def session(five=23.5, week=41.2, ctx=31, limits=True, cwd="/tmp") -> dict:
    now = time.time()
    data = {
        "workspace": {"current_dir": cwd},
        "model": {"display_name": "Opus 5.5"},
        "cost": {"total_cost_usd": 1.8412},
        "context_window": {"context_window_size": 200000, "used_percentage": ctx},
    }
    if limits:
        data["rate_limits"] = {
            "five_hour": {"used_percentage": five, "resets_at": now + 2 * 3600 + 14 * 60 + 30},
            "seven_day": {"used_percentage": week, "resets_at": now + 3 * 86400 + 5 * 3600 + 30},
        }
    return data


def run(data: dict, columns: int | str = 200, **env: str) -> str:
    e = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "COLUMNS", "COLORTERM")}
    e.update({"COLUMNS": str(columns), "COLORTERM": "truecolor"}, **env)
    return subprocess.run(
        [sys.executable, str(SCRIPT)], input=json.dumps(data),
        capture_output=True, text=True, env=e, check=True,
    ).stdout


def plain(out: str) -> list[str]:
    """The box and meter lines; the ▪ credit rows under them are CreditTests' part."""
    return [line for line in ANSI.sub("", out).rstrip("\n").split("\n") if not line.startswith("▪")]


class StatusLine(unittest.TestCase):
    def test_wide_pane_puts_everything_on_one_line(self):
        data = session()
        now = time.time()
        five_reset = statusline.reset_label(data["rate_limits"]["five_hour"]["resets_at"], now)
        week_reset = statusline.reset_label(data["rate_limits"]["seven_day"]["resets_at"], now)
        lines = plain(run(data))
        self.assertEqual(len(lines), 3)
        for want in ("Opus 5.5", "ctx", "31%", "62k/200k", "5h", "24%", five_reset,
                     "week", "41%", week_reset, "$1.84"):
            self.assertIn(want, lines[1])
        self.assertNotIn("↻", lines[1])
        self.assertNotIn("resets in ", lines[1])

    def test_reset_label_formats_same_day_and_future_dates(self):
        tz = datetime.now().astimezone().tzinfo
        now = datetime(2026, 12, 6, 14, 0, tzinfo=tz).timestamp()
        same_day = datetime(2026, 12, 6, 17, 30, tzinfo=tz).timestamp()
        future_day = datetime(2026, 12, 12, 22, 30, tzinfo=tz).timestamp()
        self.assertEqual(statusline.reset_label(same_day, now), "resets 5:30 PM")
        self.assertEqual(statusline.reset_label(same_day, now, compact=True), "5:30pm")
        self.assertEqual(statusline.reset_label(future_day, now), "resets Dec 12th 10:30 PM")
        self.assertEqual(statusline.reset_label(future_day, now, compact=True), "Dec 12 10:30pm")

    def test_one_line_drops_to_two_before_bars_get_short(self):
        lines = plain(run(session(), 80))
        self.assertEqual(len(lines), 4)
        self.assertIn("Opus 5.5", lines[1])
        self.assertIn("ctx", lines[3])

    def test_every_pane_width_fits(self):
        long_cwd = tempfile.mkdtemp(prefix="a-rather-long-project-folder-name-")
        try:
            for cols in range(24, 201, 4):
                for line in plain(run(session(cwd=long_cwd), cols)):
                    self.assertLessEqual(len(line), cols - 4, f"COLUMNS={cols}: {line!r}")
        finally:
            os.rmdir(long_cwd)

    def test_third_of_a_laptop_screen_keeps_bars_and_times(self):
        data = session()
        now = time.time()
        five_compact = statusline.reset_label(data["rate_limits"]["five_hour"]["resets_at"], now, compact=True)
        lines = plain(run(data, 75))
        self.assertEqual(len(lines), 4)
        self.assertIn("█", lines[3])
        self.assertIn(five_compact, lines[3])
        self.assertIn("$1.84", lines[3])

    def test_first_line_sits_in_a_box_as_wide_as_it(self):
        for cols in (200, 120, 80, 30):
            top, mid, bottom = plain(run(session(), cols))[:3]
            self.assertRegex(top, r"^╭─+╮$", f"COLUMNS={cols}")
            self.assertRegex(mid, r"^│ .+ │$", f"COLUMNS={cols}")
            self.assertRegex(bottom, r"^╰─+╯$", f"COLUMNS={cols}")
            self.assertEqual({len(top), len(mid), len(bottom)}, {len(mid)}, f"COLUMNS={cols}")
            self.assertIn("Opus 5.5", mid)

    def test_no_color_means_no_escape_codes(self):
        self.assertNotIn("\033", run(session(), NO_COLOR="1"))

    def test_256_colour_fallback(self):
        out = run(session(), COLORTERM="")
        self.assertIn("38;5;", out)
        self.assertNotIn("38;2;", out)

    def test_limit_near_full_blinks(self):
        self.assertRegex(run(session(five=93)), r"\033\[1;5;38;2;[0-9;]+m93%")
        self.assertNotRegex(run(session(five=60)), r"\033\[1;5;")

    def test_plan_without_limits_shows_context_and_cost_only(self):
        line = "\n".join(plain(run(session(limits=False))))
        self.assertNotIn("5h", line)
        self.assertNotIn("week", line)
        self.assertIn("ctx", line)

    def test_first_call_with_empty_context(self):
        data = session()
        data["context_window"] = {"context_window_size": 200000, "used_percentage": None,
                                  "current_usage": None}
        self.assertIn("ctx", "\n".join(plain(run(data))))

    def test_bad_input_prints_nothing(self):
        e = dict(os.environ, COLUMNS="100")
        out = subprocess.run([sys.executable, str(SCRIPT)], input="not json",
                             capture_output=True, text=True, env=e, check=True)
        self.assertEqual(out.stdout, "")

    def test_long_branch_and_effort_fit_every_width(self):
        data = session(cwd="/Users/you/code/vtu")
        data["git_branch"] = "security/pre-launch-hardening"
        data["effort"] = {"level": "high"}
        data["fast_mode"] = True
        for cols in range(20, 221, 2):
            for line in plain(run(data, cols)):
                self.assertLessEqual(statusline.width(line), cols - 4, f"COLUMNS={cols}: {line!r}")

    def test_mobile_pane_stays_compact_and_readable(self):
        data = session(cwd="/Users/you/code/vtu")
        data["git_branch"] = "security/pre-launch-hardening"
        lines = plain(run(data, 44))
        self.assertLessEqual(len(lines), 5)
        joined = "\n".join(lines)
        self.assertIn("Opus 5.5", joined)
        self.assertIn("█", joined)
        self.assertIn("$1.84", joined)
        for line in lines:
            self.assertLessEqual(statusline.width(line), 40)

    def test_long_branch_truncates_before_dropping(self):
        data = session(cwd="/Users/you/code/vtu")
        data["git_branch"] = "security/pre-launch-hardening-very-long-name"
        lines = plain(run(data, 56))
        self.assertIn("(security/", lines[1])
        self.assertIn("Opus 5.5", lines[1])

    def test_wide_unicode_path_aligns_box_without_overflow(self):
        data = session(cwd="/tmp/日本語プロジェクト")
        lines = plain(run(data, 36))
        widths = {statusline.width(line) for line in lines[:3]}
        self.assertEqual(len(widths), 1)
        for line in lines:
            self.assertLessEqual(statusline.width(line), 32)

    def test_json_terminal_width_overrides_missing_columns(self):
        data = session()
        data["terminal_width"] = 48
        e = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "COLUMNS", "COLORTERM")}
        e["COLORTERM"] = "truecolor"
        out = subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(data),
            capture_output=True, text=True, env=e, check=True,
        ).stdout
        for line in plain(out):
            self.assertLessEqual(statusline.width(line), 44)


class CreditTests(unittest.TestCase):
    def table(self, rows: str) -> Path:
        p = Path(tempfile.mkdtemp()) / "credits.md"
        head = "| Credit | Amount | Expires | Use |\n|---|---|---|---|\n| Claude API | $200 | 2027-01-07 13:02 | grant |\n"
        p.write_text(head + rows, encoding="utf-8")
        return p

    def lines(self, room, when, p):
        return [ANSI.sub("", line) for line in statusline.credit_lines(room, when.timestamp(), p)]

    def test_rows_soonest_first_with_aligned_columns(self):
        p = self.table("| GCP | €264 | 2027-01-11 | x |\n| Azure | €182 | 2026-12-20 | y |\n")
        got = self.lines(200, datetime(2026, 12, 9, 12, 0), p)
        self.assertEqual([g.split()[1] for g in got], ["Azure", "Claude", "GCP"])
        self.assertIn("€182  11 days left  expires Dec 20  use it, don't lose it", got[0])
        for col in ("days left", "expires", "use it"):
            self.assertEqual(len({statusline.width(g[: g.index(col)]) for g in got}), 1, col)

    def test_last_week_red_and_expired_cloud_drops_at_once(self):
        p = self.table("| Azure | €182 | 2026-12-20 | y |\n")
        self.assertIn("2 days left", self.lines(200, datetime(2026, 12, 18), p)[0])
        self.assertEqual(len(self.lines(200, datetime(2026, 12, 21), p)), 1)  # only the Claude row

    def test_spent_and_capped_clouds_show_no_row(self):
        p = self.table("| Azure | €0.00 | 2026-12-20 | y |\n| GCP | €17.50 | 2027-01-11 | capped: voices |\n"
                       "| AWS | €50 | 2027-02-01 | z |\n| Old | €0 | 2027-03-01 | typed by hand |\n")
        got = self.lines(200, datetime(2026, 12, 11), p)
        self.assertEqual([g.split()[1] for g in got], ["Claude", "AWS"])

    def test_every_width_fits_and_missing_file_shows_no_credit(self):
        p = self.table("| Azure | €182 | 2026-12-20 | y |\n| GCP | €264 | 2027-01-11 | x |\n")
        for room in (16, 24, 40, 60, 90, 200):
            for line in self.lines(room, datetime(2026, 12, 9), p):
                self.assertLessEqual(statusline.width(line), room)
        self.assertEqual(len(self.lines(80, datetime(2026, 12, 9), Path("/nonexistent/credits.md"))), 0)


if __name__ == "__main__":
    unittest.main()

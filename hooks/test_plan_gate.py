"""Tests for plan-gate.py. Run: cd ~/.claude/hooks && python3 -m unittest test_plan_gate"""

import json
import tempfile
import unittest
from pathlib import Path

from hooktest import load, run

gate = load("plan-gate.py")


def prompt(text):
    return {"type": "user", "message": {"content": [{"type": "text", "text": text}]}}


def call(name, inp, cid="c"):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": cid, "name": name, "input": inp}]}}


def edit():
    return call("Edit", {"file_path": "x"})


def stop(event: dict, autopilot: bool = True, **env: str) -> str:
    """Run the hook at Stop; it must exit 0 and print its decision."""
    on = {"CLAUDE_AUTOPILOT": "1"} if autopilot else {}
    off = ("CLAUDE_SKIP_PLAN_GATE",) if autopilot else ("CLAUDE_SKIP_PLAN_GATE", "CLAUDE_AUTOPILOT")
    r = run("plan-gate.py", event, env={**on, **env}, unset=off)
    assert r.returncode == 0, r.stderr
    return r.stdout


def repo(home, name, plan):
    """A git root named `name` holding .claude/PLAN.md."""
    root = Path(home) / name
    (root / ".claude").mkdir(parents=True)
    (root / ".git").write_text("gitdir: elsewhere\n")
    (root / ".claude" / "PLAN.md").write_text(plan)
    return root


class PlanGate(unittest.TestCase):
    def test_keeps_blocking_until_the_cap(self):
        recs, plan = [prompt("go"), edit()], "- [ ] Person: renew\n"
        self.assertIn("1 open lines", gate.evaluate(recs, 1, plan))
        self.assertIn("1 open lines", gate.evaluate(recs, gate.MAX_BLOCKS - 1, plan))
        self.assertEqual(gate.evaluate(recs, gate.MAX_BLOCKS, plan), "")

    def test_open_plan_lines_block_a_session_that_worked(self):
        plan = "- [x] built\n- [ ] Person: renew\n- [ ] Report: upload\n"
        recs = [prompt("build the next line"), edit()]
        reason = gate.evaluate(recs, 0, plan)
        self.assertIn("2 open lines", reason)
        self.assertIn("never ask the user to run one", reason)

    def test_blocked_lines_do_not_count(self):
        plan = "- [x] built\n- [ ] BLOCKED(user): payment provider live keys: needs the owner's account\n"
        self.assertEqual(gate.evaluate([prompt("go"), edit()], 0, plan), "")

    def test_a_branch_counts_only_its_own_group(self):
        plan = (
            "| Group | Sections | Where |\n|---|---|---|\n"
            '| Seller | "Seller" | branch `gaps-seller` |\n'
            '| Owner | "Owner", "Other way" (all of it) | branch `gaps-owner` |\n'
            "**Seller**\n- [ ] Today: orb\n- [ ] Prices: tabs\n"
            "**Owner**\n- [x] Shops: done\n"
            "**Other way** (screen has more)\n- [x] Home: done\n"
            "## Only you\n- [ ] Lawyer\n"
        )
        recs = [prompt("go"), edit()]
        self.assertEqual(gate.evaluate(recs, 0, plan, "gaps-owner"), "")
        self.assertIn("2 open lines", gate.evaluate(recs, 0, plan, "gaps-seller"))
        self.assertIn("1 open lines", gate.evaluate(recs, 0, plan, "vtu"))

    def test_main_is_told_to_merge_group_lines_not_build_them(self):
        plan = '| A | "A" | branch `gaps-a` |\n| B | "B" | branch `gaps-b` |\n**A**\n- [ ] alpha\n**C**\n- [ ] gamma\n'
        recs = [prompt("go"), edit()]
        self.assertIn("1 open lines", gate.evaluate(recs, 0, plan, "app"))
        self.assertEqual(gate.evaluate(recs, 0, plan.replace("- [ ] gamma", "- [x] gamma"), "app"), "")
        self.assertIn("built on those branches, never on main", gate.evaluate(recs, 0, plan, "app"))
        self.assertIn("`gaps-a`, `gaps-b`", gate.evaluate(recs, 0, plan, "app"))
        self.assertNotIn("never on main", gate.evaluate(recs, 0, plan, "gaps-a"))
        self.assertNotIn("never on main", gate.evaluate(recs, 0, "- [ ] alpha\n", "app"))

    def test_open_plan_with_handoff_passes(self):
        plan = "- [ ] Person: renew\n"
        recs = [prompt("go"), edit(), call("Bash", {"command": "claude-handoff restart /x/h.md"})]
        self.assertEqual(gate.evaluate(recs, 0, plan), "")

    def test_open_plan_without_work_passes(self):
        self.assertEqual(gate.evaluate([prompt("go")], 0, "- [ ] Person: renew\n"), "")

    def test_reset_recommended_passes(self):
        said = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Failed 3 times. RESET recommended."}]}}
        recs = [prompt("go"), edit(), said]
        self.assertEqual(gate.evaluate(recs, 0, "- [ ] Person: renew\n"), "")

    def test_streak_file_counts_blocks_in_a_row(self):
        recs = [prompt("go"), edit()]
        with tempfile.TemporaryDirectory() as home:
            root = repo(home, "app", "- [ ] Person: renew\n")
            tr = Path(home) / "t.jsonl"
            tr.write_text("\n".join(json.dumps(r) for r in recs))

            def run(active):
                return stop({"transcript_path": str(tr), "stop_hook_active": active, "session_id": "s1",
                             "cwd": str(root)}, HOME=home)

            self.assertIn("block", run(False))
            for _ in range(gate.MAX_BLOCKS - 1):
                self.assertIn("block", run(True))
            self.assertEqual(run(True), "")
            self.assertIn("block", run(False))
            self.assertTrue((Path(home) / ".claude" / "state" / "plan-gate" / "s1").is_file())

    def test_plan_found_from_cwd_and_worktree_picks_its_group(self):
        plan = (
            "| Group | Sections | Where |\n|---|---|---|\n"
            '| Seller | "Seller" | branch `gaps-seller` |\n'
            "**Seller**\n- [x] Today: orb\n"
            "**Owner**\n- [ ] Shops: list\n"
        )
        recs = [prompt("go"), edit()]
        with tempfile.TemporaryDirectory() as home:
            seller = repo(home, "gaps-seller", plan)
            main = repo(home, "app", plan)
            (seller / "web").mkdir()
            tr = Path(home) / "t.jsonl"
            tr.write_text("\n".join(json.dumps(r) for r in recs))

            def run(cwd):
                return stop({"transcript_path": str(tr), "session_id": "s2", "cwd": str(cwd)}, HOME=home)

            self.assertEqual(run(seller / "web"), "")
            self.assertIn("1 open lines", run(main))
            self.assertEqual(run(Path(home)), "")

    def test_plan_part_off_without_autopilot(self):
        recs = [prompt("go"), edit()]
        with tempfile.TemporaryDirectory() as home:
            root = repo(home, "app", "- [ ] Person: renew\n")
            tr = Path(home) / "t.jsonl"
            tr.write_text("\n".join(json.dumps(r) for r in recs))
            event = {"transcript_path": str(tr), "session_id": "s3", "cwd": str(root)}
            self.assertEqual(stop(event, autopilot=False, HOME=home), "")
            self.assertIn("block", stop(event, HOME=home))

    def test_stop_word_passes(self):
        self.assertEqual(gate.evaluate([prompt("STOP"), edit()], 0, "- [ ] Person: renew\n"), "")

    def test_a_question_with_no_work_passes(self):
        self.assertEqual(gate.evaluate([prompt("where are the lines?")], 0, "- [ ] Person: renew\n"), "")

    def test_a_question_that_led_to_work_still_blocks(self):
        self.assertIn("1 open lines", gate.evaluate([prompt("why did you stop?"), edit()], 0, "- [ ] Person: renew\n"))

    def test_unreadable_transcript_passes(self):
        self.assertEqual(stop({"transcript_path": "/nowhere.jsonl"}), "")


class FakeRun:
    """subprocess.run stand-in: git gives a diff, claude gives `answer` (or raises `error`)."""

    def __init__(self, answer="OK", error=None):
        self.answer, self.error, self.asked = answer, error, []

    def __call__(self, cmd, **kw):
        from types import SimpleNamespace
        if cmd[0] == "git":
            out = "diff --git a/x b/x\n+<div style={{color: '#f00'}} />" if "diff" in cmd else ""
            return SimpleNamespace(stdout=out, returncode=0)
        if self.error:
            raise self.error
        self.asked.append(kw.get("input", ""))
        return SimpleNamespace(stdout=self.answer, returncode=0)


class DesignGate(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.root = Path(self.home.name) / "app"
        (self.root / "docs").mkdir(parents=True)
        (self.root / ".git").write_text("gitdir: elsewhere\n")
        (self.root / "docs" / "DESIGN.md").write_text("Banned: style={{...}} with a fixed value.\n")
        ui = self.root / "web" / "src" / "components" / "ui"
        ui.mkdir(parents=True)
        self.part = ui / "card.tsx"
        self.part.write_text("x")
        self.screen = self.root / "web" / "src" / "screens" / "Home.tsx"
        self.screen.parent.mkdir(parents=True)
        self.screen.write_text("x")
        self.which, self.run = gate.shutil.which, gate.subprocess.run
        gate.shutil.which = lambda _: "/usr/bin/claude"

    def tearDown(self):
        gate.shutil.which, gate.subprocess.run = self.which, self.run
        self.home.cleanup()

    def check(self, path, fake, streak=0):
        gate.subprocess.run = fake
        return gate.design_gate([prompt("go"), call("Edit", {"file_path": str(path)})], streak)

    def test_a_part_edit_with_a_break_blocks(self):
        fake = FakeRun("web/src/components/ui/card.tsx:1 fixed colour, use a token")
        reason = self.check(self.part, fake)
        self.assertIn("DESIGN GATE", reason)
        self.assertIn("fixed colour", reason)
        self.assertIn("Banned: style", fake.asked[0])

    def test_ok_passes(self):
        self.assertEqual(self.check(self.part, FakeRun("OK")), "")

    def test_a_screen_outside_the_design_paths_is_not_checked(self):
        fake = FakeRun("anything")
        self.assertEqual(self.check(self.screen, fake), "")
        self.assertEqual(fake.asked, [])

    def test_only_the_last_turn_counts(self):
        gate.subprocess.run = FakeRun("break")
        recs = [prompt("a"), call("Edit", {"file_path": str(self.part)}), prompt("b")]
        self.assertEqual(gate.design_gate(recs, 0), "")

    def test_stops_after_three_blocks_in_a_row(self):
        self.assertEqual(self.check(self.part, FakeRun("break"), streak=3), "")

    def test_timeout_and_no_claude_pass(self):
        self.assertEqual(self.check(self.part, FakeRun(error=gate.subprocess.TimeoutExpired("claude", 90))), "")
        gate.shutil.which = lambda _: None
        self.assertEqual(self.check(self.part, FakeRun("break")), "")

    def test_a_repo_without_design_md_is_not_checked(self):
        (self.root / "docs" / "DESIGN.md").unlink()
        self.assertEqual(self.check(self.part, FakeRun("break")), "")

    def test_a_board_in_routes_canvas_counts_and_the_parts_come_from_components_ui(self):
        board = self.root / "web" / "src" / "routes" / "canvas" / "reach.tsx"
        board.parent.mkdir(parents=True)
        board.write_text("x")
        fake = FakeRun("Design system: 1 breaks · new token: none · new part: none\nreach.tsx:1 two looks in one list")
        reason = self.check(board, fake)
        self.assertIn("two looks in one list", reason)
        self.assertIn("# Parts in components/ui\ncard", fake.asked[0])

    def test_the_consistent_line_passes(self):
        self.assertEqual(self.check(self.part, FakeRun(gate.CONSISTENT + "\n")), "")

    def test_a_new_part_blocks_even_with_no_break(self):
        fake = FakeRun("Design system: 0 breaks · new token: none · new part: ReachRow")
        self.assertIn("new part: ReachRow", self.check(self.part, fake))

    def test_a_design_file_a_shell_command_changed_counts(self):
        board = self.root / "web" / "src" / "routes" / "canvas" / "reach.tsx"
        board.parent.mkdir(parents=True)
        board.write_text("x")

        class Shell(FakeRun):
            def __call__(self, cmd, **kw):
                from types import SimpleNamespace
                if cmd[0] == "git" and "status" in cmd:
                    return SimpleNamespace(stdout=" M web/src/routes/canvas/reach.tsx\n M web/src/screens/Home.tsx\n", returncode=0)
                return super().__call__(cmd, **kw)

        fake = Shell("Design system: 1 breaks · new token: none · new part: none\nx")
        gate.subprocess.run = fake
        turn = {**prompt("go"), "timestamp": "2000-01-01T00:00:00Z"}
        recs = [turn, call("Bash", {"command": "python3 fix.py"})]
        self.assertIn("DESIGN GATE", gate.design_gate(recs, 0, str(self.root)))
        self.assertEqual(len(fake.asked), 1)
        # a file written before the turn began is not this turn's change
        self.assertEqual(gate.design_gate([{**turn, "timestamp": "2999-01-01T00:00:00Z"}, recs[1]], 0, str(self.root)), "")
        # without a shell command, git is not asked
        self.assertEqual(gate.design_gate([turn, call("Read", {"file_path": "x"})], 0, str(self.root)), "")

    def test_bypass_passes_and_plan_bypass_does_not_skip_it(self):
        recs = [prompt("go"), call("Edit", {"file_path": str(self.part)})]
        tr = Path(self.home.name) / "t.jsonl"
        tr.write_text("\n".join(json.dumps(r) for r in recs))
        event = {"transcript_path": str(tr), "session_id": "d1", "cwd": str(self.root)}
        self.assertEqual(stop(event, autopilot=False, HOME=self.home.name, CLAUDE_SKIP_DESIGN_GATE="1"), "")


C = "mcp__claude-in-chrome__"


class TabGate(unittest.TestCase):
    def test_open_tabs_block_closed_ones_pass(self):
        rows = [
            ([call(C + "tabs_create_mcp", {})], "1 Chrome tab"),
            ([call(C + "tabs_context_mcp", {"createIfEmpty": True}), call(C + "navigate", {"url": "x"})], "1 Chrome tab"),
            ([call(C + "tabs_create_mcp", {}), call(C + "tabs_close_mcp", {"tabId": 1})], ""),
            ([call(C + "tabs_context_mcp", {})], ""),
            ([call("mcp__pixel__browser_navigate", {"url": "x"})], "pixel browser"),
            ([call("mcp__safari__browser_navigate", {"url": "x"}), call("mcp__safari__browser_close", {})], ""),
        ]
        for recs, want in rows:
            with self.subTest(want=want, first=recs[0]["message"]["content"][0]["name"]):
                got = gate.tab_gate([prompt("go"), *recs], 0)
                self.assertIn(want, got) if want else self.assertEqual(got, "")
        # a tabs_create that failed (no tab group yet) opened nothing
        failed = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "f1", "is_error": True}]}}
        self.assertEqual(gate.tab_gate([prompt("go"), call(C + "tabs_create_mcp", {}, "f1"), failed], 0), "")
        open_tab = [prompt("go"), call(C + "tabs_create_mcp", {})]
        self.assertEqual(gate.tab_gate(open_tab, gate.MAX_BLOCKS), "")
        self.assertEqual(gate.tab_gate([prompt("STOP"), *open_tab[1:]], 0), "")

    def test_runs_without_autopilot_and_bypass_passes(self):
        with tempfile.TemporaryDirectory() as home:
            tr = Path(home) / "t.jsonl"
            tr.write_text("\n".join(json.dumps(r) for r in [prompt("go"), call(C + "tabs_create_mcp", {})]))
            event = {"transcript_path": str(tr), "session_id": "t1", "cwd": home}
            self.assertIn("TAB GATE", stop(event, autopilot=False, HOME=home))
            self.assertEqual(stop(event, autopilot=False, HOME=home, CLAUDE_SKIP_TAB_GATE="1"), "")


if __name__ == "__main__":
    unittest.main()

"""The "Last approved" line in docs/DESIGN.md holds only the latest approval."""
import importlib.util
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location("design_lock", pathlib.Path(__file__).with_name("design_lock.py"))
design_lock = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(design_lock)


class ApprovalLine(unittest.TestCase):
    def test_latest_approval_passes(self):
        doc = "# Design\n\nLast approved by the owner: 2026-11-01 (toasts: `--surface` box).\n"
        self.assertIsNone(design_lock.approval_line(doc))

    def test_a_history_of_dates_fails(self):
        doc = "Last approved by the owner: 2026-11-01 (toasts); 2026-10-31 (the close question)\n"
        self.assertIn("2 dates", design_lock.approval_line(doc))

    def test_an_overlong_note_fails(self):
        doc = "Last approved by the owner: 2026-11-01 (" + "a" * 300 + ")\n"
        self.assertIn("at most 300 characters", design_lock.approval_line(doc))

    def test_a_missing_line_fails(self):
        self.assertIn("no", design_lock.approval_line("# Design\n"))


class CanvasLine(unittest.TestCase):
    def test_a_linked_canvas_passes(self):
        self.assertIsNone(design_lock.canvas_line("Design canvas: https://claude.ai/artifact/x1\n", "https://claude.ai/artifact/x1"))

    def test_a_lost_link_fails(self):
        self.assertIn("must link", design_lock.canvas_line("# Design\n", "https://claude.ai/artifact/x1"))

    def test_a_canvas_not_drawn_yet_passes_when_the_doc_says_so(self):
        self.assertIsNone(design_lock.canvas_line("Design canvas: not drawn yet.\n", ""))

    def test_no_canvas_and_no_line_fails(self):
        self.assertIn("not drawn yet", design_lock.canvas_line("# Design\n", ""))


if __name__ == "__main__":
    unittest.main()

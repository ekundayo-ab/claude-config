"""Coverage plugin: label each table row or test function as its own context.

When code outside the test file is entered from the test file, walk up the
test file's frames: the innermost one holding row variables (name, cmd, ...)
labels the row; failing that, the nearest test_* function does. The label is
copied to COV_CTX so hook subprocesses tag their lines the same way.
"""
import os

TEST = os.environ["COV_TESTFILE"]
ROW_VARS = ("name", "label", "desc", "case", "title", "cmd", "command", "text", "prompt", "note", "why", "want")


def row_label(frame):
    f = frame
    while f is not None and f.f_code.co_filename == TEST:
        loc = f.f_locals
        found = [f"{k}={str(loc[k])[:60]}" for k in ROW_VARS if k in loc and isinstance(loc[k], (str, int, bool))]
        if found:
            prefix = f.f_code.co_name if f.f_code.co_name.startswith("test_") else f"L{f.f_lineno}"
            return f"{prefix}:{' '.join(found)}"
        if f.f_code.co_name.startswith("test_"):
            return f.f_code.co_name
        f = f.f_back
    return None


class RowContext:
    def dynamic_context(self, frame):
        back = frame.f_back
        if frame.f_code.co_filename == TEST or back is None or back.f_code.co_filename != TEST:
            return None
        ctx = row_label(back)
        if ctx:
            os.environ["COV_CTX"] = ctx
        return ctx


def coverage_init(reg, options):
    reg.add_dynamic_context(RowContext())

"""Run one test file under coverage with a context per row; list redundant rows.

usage: uv run --no-project --with coverage python measure.py <test file> <source dir>
Prints: total covered lines, then each context whose covered lines are a
subset of another context's. Writes lines.txt (every covered line) in the run dir,
to diff a run before a shrink against one after.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from coverage.numbits import numbits_to_nums

here = Path(__file__).resolve().parent
test, src = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
work = Path(tempfile.mkdtemp(prefix=f"{test.stem}-"))
base = f"""[run]
parallel = True
data_file = {work}/.coverage
source = {src}
omit = */test_*.py
"""
rc, sub = work / "main.rc", work / "sub.rc"
rc.write_text(base + "plugins = rowctx\n")
sub.write_text(base)
env = dict(os.environ, COV_TESTFILE=str(test), COV_SUB_RC=str(sub),
           PYTHONPATH=f"{here}:{os.environ.get('PYTHONPATH', '')}")
r = subprocess.run([sys.executable, "-m", "coverage", "run", f"--rcfile={rc}", str(test)],
                   cwd=test.parent, env=env, capture_output=True, text=True)
print(r.stdout[-200:].strip(), r.stderr[-300:].strip(), "exit", r.returncode)
subprocess.run([sys.executable, "-m", "coverage", "combine", f"--rcfile={rc}"], cwd=work, env=env,
               check=True, capture_output=True)
db = sqlite3.connect(work / ".coverage")
files = dict(db.execute("select id, path from file"))
ctxs = dict(db.execute("select id, context from context"))
lines: dict[str, set] = {}
for fid, cid, bits in db.execute("select file_id, context_id, numbits from line_bits"):
    lines.setdefault(ctxs[cid], set()).update((files[fid], n) for n in numbits_to_nums(bits))
allc = set().union(*lines.values())
print(f"covered lines: {len(allc)}  contexts: {len(lines)}  run dir: {work}")
rows = {c: s for c, s in lines.items() if c and not c.startswith("sub:")}
for c, s in sorted(rows.items(), key=lambda kv: len(kv[1])):
    sup = [o for o, t in rows.items() if o != c and s <= t]
    eq = [o for o in sup if rows[o] == s]
    if sup:
        tag = "EQUAL" if eq else "subset"
        print(f"{tag} {len(s):4d} {c[:100]}\n      <= {(eq or sup)[0][:100]}  (+{len(sup) - 1} more)")
(work / "lines.txt").write_text("\n".join(sorted(f"{p}:{n}" for p, n in allc)))

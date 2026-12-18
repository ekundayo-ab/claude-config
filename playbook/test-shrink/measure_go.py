"""Run each Go test function alone under coverage; list tests whose covered blocks another test also covers.

usage: python3 measure_go.py <repo> [package pattern, default ./...]
Set TEST_DATABASE_URL to one running Postgres first if the tests open a database,
so each run reuses it. Prints: total covered blocks, then each test whose blocks
are a subset of another test's. Writes blocks.txt (every covered block) in the
run dir, to diff a run before a shrink against one after.
"""
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
pattern = sys.argv[2] if len(sys.argv) > 2 else "./..."
work = Path(tempfile.mkdtemp(prefix=f"{repo.name}-cover-"))


def go(*args: str) -> str:
    return subprocess.run(["go", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


module = go("list", "-m").strip()
listing = go("list", "-f", "{{.ImportPath}}\t{{.Dir}}\t{{len .TestGoFiles}}{{len .XTestGoFiles}}", pattern)
jobs = []
for imp, pdir, n in (line.split("\t") for line in listing.splitlines()):
    if n == "00":
        continue
    binary = work / (imp.replace("/", "_") + ".test")
    go("test", "-c", "-cover", f"-coverpkg={module}/...", "-o", str(binary), imp)
    names = subprocess.run([str(binary), "-test.list", "^Test"], cwd=pdir, capture_output=True, text=True).stdout
    jobs += [(imp, pdir, binary, t) for t in names.split() if t.startswith("Test")]


def run(job: tuple) -> tuple[str, set, int]:
    imp, pdir, binary, test = job
    out = work / f"{binary.stem}.{test}.out"
    r = subprocess.run([str(binary), "-test.run", f"^{test}$", "-test.count=1", f"-test.coverprofile={out}"],
                       cwd=pdir, capture_output=True, text=True)
    blocks = set()
    if out.exists():
        for line in out.read_text().splitlines()[1:]:
            block, _, count = line.rpartition(" ")
            if count != "0":
                blocks.add(block.rsplit(" ", 1)[0])
    return f"{imp.removeprefix(module + '/')}.{test}", blocks, r.returncode


with ThreadPoolExecutor(max_workers=6) as pool:
    results = list(pool.map(run, jobs))
tests = {name: blocks for name, blocks, _ in results}
failed = [name for name, _, code in results if code]
allb = set().union(*tests.values())
print(f"covered blocks: {len(allb)}  tests: {len(tests)}  failed alone: {len(failed)}  run dir: {work}")
for name in failed:
    print(f"{name} fails when run alone: it leans on another test's state. Rerun: go test -run '^{name.rsplit('.', 1)[1]}$'",
          file=sys.stderr)
for name, s in sorted(tests.items(), key=lambda kv: len(kv[1])):
    sup = [o for o, t in tests.items() if o != name and s <= t]
    eq = [o for o in sup if tests[o] == s]
    if sup and s:
        tag = "EQUAL" if eq else "subset"
        print(f"{tag} {len(s):5d} {name}\n      <= {(eq or sup)[0]}  (+{len(sup) - 1} more)")
(work / "blocks.txt").write_text("\n".join(sorted(allb)))
sys.exit(1 if failed else 0)

#!/usr/bin/env bash
# Browser-test budget: a browser test is a money flow or the screen sweep.
# Rules: ~/.claude/lessons/browser-tests-minimal.md. Copy to scripts/e2e-budget.sh
# and run it from the Makefile's check target:
#   e2e-budget: ## browser tests stay in their folders and under the flow cap
#   	@bash scripts/e2e-budget.sh
#
#   <e2e>/flows/<name>.spec.ts   one test() per file; count <= <e2e>/flows.cap
#   <e2e>/screens.spec.ts        the screen sweep
#   <e2e>/nightly/**             tests not yet moved to faster tests;
#                                count == <e2e>/nightly.max, which only goes down
#
# Usage: e2e-budget.sh [e2e-folder]   (default: web/e2e, else e2e)
# Exit 0 = within budget, 1 = over budget, 2 = can't run.
set -uo pipefail
root=$(git rev-parse --show-toplevel 2>/dev/null) || {
	echo "✗ not in a git repo — run this from inside the project" >&2
	exit 2
}
cd "$root" || exit 2

dir=${1:-}
if [ -z "$dir" ]; then
	for d in web/e2e e2e; do
		[ -d "$d" ] && dir=$d && break
	done
fi
if [ -z "$dir" ] || [ ! -d "$dir" ]; then
	echo "✗ no e2e folder found — pass it: bash scripts/e2e-budget.sh <path/to/e2e>" >&2
	exit 2
fi
dir=${dir%/}
fail=0

bad() {
	echo "✗ $1"
	echo "  fix: $2"
	fail=1
}

# number <file>: the whole number in a file, or nothing.
number() {
	[ -f "$1" ] || return 0
	tr -d '[:space:]' <"$1" | grep -E '^[0-9]+$' || true
}

flows=0 nightly=0 screens=0
while IFS= read -r -d '' f; do
	rel=${f#"$dir"/}
	case $rel in
	screens.spec.ts) screens=1 ;;
	flows/*/*) bad "$dir/$rel: a flow is one file directly in flows/" "move it to $dir/flows/$(basename "$rel")" ;;
	flows/*)
		flows=$((flows + 1))
		n=$(grep -cE '^[[:space:]]*test(\.only|\.skip|\.fixme)?\(' "$f")
		[ "$n" -eq 1 ] || bad "$dir/$rel has $n test() calls; a flow is one happy path" \
			"keep one test(); move the other checks down to unit, API or integration tests"
		;;
	nightly/*) nightly=$((nightly + 1)) ;;
	*) bad "$dir/$rel is a browser test outside flows/, screens.spec.ts and nightly/" \
		"a money flow → $dir/flows/; a screen check → $dir/screens.spec.ts; anything else → a faster test" ;;
	esac
done < <(find "$dir" -type d -name node_modules -prune -o -type f \
	\( -name '*.spec.ts' -o -name '*.spec.tsx' -o -name '*.spec.js' \
	-o -name '*.test.ts' -o -name '*.test.tsx' -o -name '*.test.js' \) -print0)

cap=$(number "$dir/flows.cap")
if [ -z "$cap" ]; then
	bad "$dir/flows.cap is missing or not a whole number" "echo 10 > $dir/flows.cap"
elif [ "$flows" -gt "$cap" ]; then
	bad "$flows money flows in $dir/flows/, the cap is $cap" \
		"keep only flows that stop the money when they break, or ask the user to raise $dir/flows.cap"
fi

max=$(number "$dir/nightly.max")
if [ "$nightly" -gt 0 ] && [ -z "$max" ]; then
	bad "$dir/nightly/ holds $nightly tests but $dir/nightly.max is missing" "echo $nightly > $dir/nightly.max"
elif [ -n "$max" ] && [ "$nightly" -eq 0 ]; then
	bad "$dir/nightly/ is empty, so $dir/nightly.max has no job left" \
		"trash $dir/nightly.max, and delete the nightly CI job"
elif [ -n "$max" ] && [ "$nightly" -gt "$max" ]; then
	bad "$dir/nightly/ holds $nightly tests, $dir/nightly.max allows $max; it only goes down" \
		"write the new check as a unit, API or integration test instead"
elif [ -n "$max" ] && [ "$nightly" -lt "$max" ]; then
	bad "$dir/nightly/ holds $nightly tests but $dir/nightly.max says $max" "echo $nightly > $dir/nightly.max"
fi

[ "$fail" -eq 0 ] || exit 1
summary="$flows/$cap flows"
[ "$screens" -eq 1 ] && summary="$summary, screen sweep"
[ "$nightly" -gt 0 ] && summary="$summary, $nightly nightly left to move"
echo "✓ browser tests within budget: $summary"

#!/usr/bin/env bash
# deadcode — Go functions that no program and no test ever calls.
#
# Runs golang.org/x/tools/cmd/deadcode (the Go team's tool) in every module that
# has a main package, with tests counted as callers. Generated code is skipped.
# Fix: delete the function, or call it. No per-line escape.
# Self-skips when no go.mod is present. Needs only `go` (go run fetches the tool).

set -uo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
cd "$ROOT" || exit 0

VERSION=v0.52.0
rc=0
while IFS= read -r mod; do
	dir=$(dirname "$mod")
	# a module without a main package has nothing to trace calls from
	(cd "$ROOT/$dir" && go list -f '{{.Name}}' ./... 2>/dev/null | grep -qx main) || continue
	# a fresh machine (CI) first prints "go: downloading …": that's not a finding
	out=$(cd "$ROOT/$dir" && go run "golang.org/x/tools/cmd/deadcode@$VERSION" -test ./... 2>&1 | grep -v '^go: downloading ')
	if [ -n "$out" ]; then
		if [ "$dir" = "." ]; then printf "%s\n" "$out"; else printf "%s\n" "$out" | sed "s|^|$dir/|"; fi
		rc=1
	fi
done < <(git ls-files 2>/dev/null | grep -E '(^|/)go\.mod$' | grep -vE '(^|/)tools/go\.mod$')
if [ "$rc" -ne 0 ]; then
	printf "%s\n" "↳ delete each unreachable func, or call it."
fi
exit "$rc"

#!/usr/bin/env bash
# knip — unused files, exports and packages in every JS/TS app.
#
# Runs knip (https://knip.dev) in each tracked package.json folder that has a
# src/ folder and installed node_modules. Tests count as users. Tune false
# alarms in that folder's knip.json (files loaded by URL, binaries from the
# parent package), never by skipping the check.
# Fix: delete the file/export/package, or add a missing package to package.json.
# Self-skips when no app is found. Needs bun.

set -uo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
cd "$ROOT" || exit 0

VERSION=6.41.0
rc=0
while IFS= read -r pkg; do
	dir=$(dirname "$pkg")
	[ -d "$ROOT/$dir/src" ] && [ -d "$ROOT/$dir/node_modules" ] || continue
	if ! command -v bun >/dev/null 2>&1; then
		printf "%s\n" "bun not installed — knip runs through bunx: curl -fsSL https://bun.sh/install | bash"
		exit 1
	fi
	if ! out=$(cd "$ROOT/$dir" && bunx "knip@$VERSION" --no-progress 2>&1); then
		printf "%s\n" "knip findings in $dir/:"
		printf "%s\n" "$out" | grep -vE '^(Resolving dependencies|Resolved, downloaded|Saved lockfile)' | head -60
		rc=1
	fi
done < <(git ls-files 2>/dev/null | grep -E '(^|/)package\.json$' | grep -v node_modules)
if [ "$rc" -ne 0 ]; then
	printf "%s\n" "↳ delete what nothing uses; list a used package in package.json; tune knip.json only for real false alarms."
fi
exit "$rc"

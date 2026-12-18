#!/usr/bin/env bash
# file_growth — flag any source file that grew >250 lines in this commit.
#
# Reads `git diff --cached` against HEAD. Targets sane source patterns
# (Python, JS/TS, Go, Rust, Ruby, shell). Skips test fixtures + vendored
# dirs. Bypass: GROWTH_APPROVED=1 env var.
#
# Exits 1 on violation.

set -uo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
cd "$ROOT" || exit 0

[ "${GROWTH_APPROVED:-}" = "1" ] && exit 0
git rev-parse --verify HEAD >/dev/null 2>&1 || exit 0

PATTERNS='\.(py|js|mjs|ts|tsx|jsx|go|rs|rb|sh|bash)$'
MAX_GROWTH=250
MANIFEST=scripts/lint-checks/.installed-versions

violations=""
# A moved file is measured against its old path, so a rename is not growth.
while IFS=$'\t' read -r _status src dst; do
    f="${dst:-$src}"
    [ -z "$f" ] && continue
    printf '%s\n' "$f" | grep -qE "$PATTERNS" || continue
    [ -f "$f" ] || continue
    # Skip obvious vendored / test-data / node_modules dirs
    case "$f" in
        */node_modules/*|*/vendor/*|*/.venv/*|*/__pycache__/*|*/test-results/*|design/explore/*|*/design/explore/*|design/canvas/*|*/design/canvas/*) continue ;;
    esac
    # A library check copied in verbatim (its hash is in the install manifest) wasn't written here.
    case "$f" in
        scripts/lint-checks/*)
            h=$(git show ":$f" 2>/dev/null | shasum -a 256 | cut -d' ' -f1)
            git show ":$MANIFEST" 2>/dev/null | grep -qxF "$h"$'\t'"${f##*/}" && continue ;;
    esac
    after=$(git show ":$f" 2>/dev/null | wc -l | tr -d ' ')
    # A file new in this commit has no HEAD version: it starts from 0. (Under pipefail the old
    # `git show | wc -l || echo 0` printed "0" twice for it, and the arithmetic below crashed.)
    before=0
    if git cat-file -e "HEAD:$src" 2>/dev/null; then
        before=$(git show "HEAD:$src" | wc -l | tr -d ' ')
    fi
    diff=$((after - before))
    if [ "$diff" -gt "$MAX_GROWTH" ]; then
        violations="${violations}${f}: +${diff} lines (${before} → ${after})"$'\n'
    fi
done < <(git diff --cached --name-status -M 2>/dev/null || true)

if [ -n "$violations" ]; then
    printf "files grew by >%d lines in one commit (split or document; bypass: GROWTH_APPROVED=1):\n" "$MAX_GROWTH"
    printf "%s" "$violations"
    exit 1
fi
exit 0

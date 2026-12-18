#!/usr/bin/env bash
# unwrap_in_nontest — .unwrap() / .expect() outside tests.
#
# In test code they're fine (panic on failure = test failure). In
# production they're panic-on-error which is rarely what you want.
# `clippy` covers this better; this is a fallback for projects
# without clippy in CI.
#
# No escape — the no_escape_comments lock bans bypass comments; fix the violation.
# Warns. Exits 0.

set -uo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
cd "$ROOT" || exit 0

files=$(git ls-files '*.rs' 2>/dev/null \
        | grep -vE '(^|/)(tests?|benches|examples)/' \
        | grep -vE '_test\.rs$' \
        || true)

hits=""
# Skip per-file #[cfg(test)] blocks isn't worth grepping line-by-line;
# just match .unwrap() / .expect().
[ -n "$files" ] && hits=$(printf '%s\n' "$files" | tr '\n' '\0' | xargs -0 grep -nHE '\.(unwrap|expect)\s*\(' 2>/dev/null)

if [ -n "$hits" ]; then
    printf "%s\n" "Rust: .unwrap()/.expect() in production:"
    printf "%s\n" "$hits" | head -15
    printf "%s\n" "↳ install clippy for proper coverage."
fi
exit 0

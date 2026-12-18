#!/usr/bin/env bash
# no_inline_styles — styling is Tailwind utilities + tokens, never hard-coded inline values.
#
# Stack contract: Tailwind + design tokens. Two drifts are banned:
#   1. an inline `style={{ ... }}` object that hard-codes a spacing or type value
#      (`padding: 12`, `fontSize: "14px"`, `gap: 8`): that value belongs on the scale, and
#   2. CSS-in-JS — a `<style>` JSX element (e.g. `<style>{CSS}</style>`), which
#      injects a hand-stitched stylesheet straight into the DOM (the exact way a
#      real session bypassed Tailwind and grew an unmaintainable parallel system).
# A value known only at runtime (a measured width, a percentage from data, a
# per-item CSS variable) has no utility class, so `style={{ left: `${pct}%` }}`
# passes. `0` resets pass too. The rule mirrors ~/.claude/hooks/frontend-guard.py.
# No escape — the no_escape_comments lock bans bypass comments; fix the violation.
# Fails (blocks). Self-skips when not a React project.

set -uo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
cd "$ROOT" || exit 0

pkgs=$(git ls-files 2>/dev/null | grep -E '(^|/)package\.json$' | grep -vE '(^|/)node_modules/' || true)
[ -n "$pkgs" ] || exit 0
echo "$pkgs" | xargs grep -lE '"react"[[:space:]]*:' 2>/dev/null | grep -q . || exit 0

src=$(git ls-files '*.tsx' '*.jsx' 2>/dev/null | grep -vE '(^|/)(node_modules|dist|build|\.archive[a-zA-Z0-9._-]*)/' || true)
[ -n "$src" ] || exit 0

# Prints "line: text" for each <style> element and each style object (brace-matched,
# up to 8 lines) that hard-codes a spacing or type value.
scan() {
    awk '
    function judge() {
        if (body ~ /(fontSize|padding|paddingLeft|paddingRight|paddingTop|paddingBottom|margin|marginLeft|marginRight|marginTop|marginBottom|gap)[[:space:]]*:[[:space:]]*["'"'"']?[1-9]/ \
            || body ~ /font[[:space:]]*:[[:space:]]*["'"'"'][0-9]+(\.[0-9]+)?px/)
            print start ": " first
        open = 0
    }
    function walk(s,    i, c) {
        for (i = 1; i <= length(s); i++) {
            c = substr(s, i, 1)
            if (c == "{") depth++
            else if (c == "}") { depth--; if (depth == 0) return }
        }
    }
    /<style[[:space:]>]/ { print NR ": " $0 }
    open {
        body = body " " $0; n++
        walk($0)
        if (depth == 0 || n >= 8) judge()
        next
    }
    {
        p = index($0, "style={{")
        if (p == 0) next
        rest = substr($0, p + 8); depth = 2; open = 1; start = NR; first = $0; body = rest; n = 1
        walk(rest)
        if (depth == 0) judge()
    }
    END { if (open) judge() }
    ' "$1"
}

hits=""
while IFS= read -r f; do
    [ -z "$f" ] && continue
    [ -f "$f" ] || continue
    found=$(scan "$f")
    [ -n "$found" ] && hits="$hits$f:"$'\n'"$(printf '%s' "$found" | head -5 | sed 's/^/    /')"$'\n'
done <<< "$src"

if [ -n "$hits" ]; then
    printf "%s\n" "Hard-coded inline style / CSS-in-JS — stack is Tailwind utilities + design tokens:"
    printf "%s" "$hits" | head -40 | sed 's/^/  /'
    printf "%s\n" "↳ move the value to a Tailwind class on the scale (p-3, text-label, gap-section)."
    printf "%s\n" "↳ NO escape — only runtime values (measured sizes, data percentages, CSS variables) stay inline."
    exit 1
fi
exit 0

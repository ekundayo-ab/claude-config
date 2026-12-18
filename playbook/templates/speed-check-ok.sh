#!/bin/bash
# Writes the hash of the tree `make check` just passed on to tmp/check-ok: the index with every tracked file as it is
# in the working tree (what `git add -u` would stage), so a push of that state passes scripts/githooks/pre-push.
set -euo pipefail
idx=$(mktemp)
trap 'rm -f "$idx"' EXIT
cp "$(git rev-parse --git-path index)" "$idx"
GIT_INDEX_FILE=$idx git add -u
mkdir -p tmp
GIT_INDEX_FILE=$idx git write-tree >tmp/check-ok

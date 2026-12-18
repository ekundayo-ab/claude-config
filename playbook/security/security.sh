#!/usr/bin/env bash
# Security scan: dependencies with known holes, secrets in git history, risky
# Dockerfile and OpenTofu settings. Copy to scripts/security.sh and add
#   security: ## scan for known holes, leaked secrets and risky infra settings
#   	@bash scripts/security.sh
# to the Makefile. Exit 0 = all clear.
#
# Accept a finding in that tool's own ignore file, each entry with a reason:
#   osv-scanner.toml   [[IgnoredVulns]] id = "GHSA-…"  reason = "…"
#   .gitleaksignore    <finding ID from the report>  (one per line, a # comment above saying why)
#   .trivyignore.yaml  misconfigurations: - id: … statement: "…"
set -uo pipefail
root=$(git rev-parse --show-toplevel 2>/dev/null) || {
	echo "✗ not in a git repo — run this from inside the project" >&2
	exit 2
}
cd "$root" || exit 2
PATH="$PATH:$(go env GOPATH 2>/dev/null)/bin"
fail=0

have() {
	command -v "$1" >/dev/null && return 0
	echo "✗ $1 is not installed — install it: $2"
	fail=1
	return 1
}

# step <label> <cmd…>: one ✓ line on a pass; the tool's findings on a fail.
step() {
	local label=$1 out rc
	shift
	out=$("$@" 2>&1)
	rc=$?
	# osv-scanner exits 128 when the repo has no lockfile to read
	if [ $rc = 0 ] || { [ "$1" = osv-scanner ] && [ $rc = 128 ]; }; then
		echo "✓ $label"
	else
		echo "✗ $label"
		echo "$out" | tail -n 80
		fail=1
	fi
}

if [ -f go.mod ] && have govulncheck "go install golang.org/x/vuln/cmd/govulncheck@latest"; then
	step "govulncheck: no known Go hole your code calls" govulncheck ./...
fi
if have osv-scanner "brew install osv-scanner"; then
	# One osv-scanner.toml at the repo root covers every lockfile (by default it is read only next to each lockfile)
	osv_cfg=()
	[ -f osv-scanner.toml ] && osv_cfg=(--config osv-scanner.toml)
	step "osv-scanner: no dependency version with a known hole" osv-scanner scan source ${osv_cfg[@]+"${osv_cfg[@]}"} -r .
fi
if have gitleaks "brew install gitleaks"; then
	# --no-textconv reads files as stored: a git-crypt'd file is ciphertext in history, not the
	# plaintext this unlocked checkout would show. Branches, tags and remotes hold every commit
	# that can leave this machine; local snapshot refs (refs/save/*, the stash) repeat old files
	# under new hashes, which .gitleaksignore's per-commit finding IDs cannot list ahead.
	step "gitleaks: no secret anywhere in git history" \
		gitleaks git . --no-banner --redact --log-opts="--full-history --branches --tags --remotes --no-textconv"
fi
if [ -n "$(git ls-files '*Dockerfile*' '*.tf')" ] && have trivy "brew install trivy"; then
	trivy_cfg=()
	[ -f .trivyignore.yaml ] && trivy_cfg=(--ignorefile .trivyignore.yaml)
	step "trivy: no high-risk Dockerfile or OpenTofu setting" \
		trivy config --quiet --exit-code 1 --severity HIGH,CRITICAL \
		--skip-dirs "**/node_modules" --skip-dirs "**/.venv" ${trivy_cfg[@]+"${trivy_cfg[@]}"} .
fi

if [ $fail = 0 ]; then
	echo "security: all clear"
else
	echo "security: fix each ✗ above (usually a version bump), or accept it in that tool's ignore file with a reason"
fi
exit $fail

# Speed: build fast, check once, ship. Paste into the app's Makefile; copy speed-pre-push to scripts/githooks/pre-push
# and speed-check-ok.sh to scripts/check-ok.sh; add tmp/ to .gitignore; run `make hooks` once per clone.

fast: ## While building: lint and types only (seconds, no tests)
	# the app's linters and type checks, e.g. go vet ./... && cd web && bun run check

check: ## Once per finished change, before the push: lint, types, the tests; records the tree it passed on
	# the app's full checks here, then:
	@bash scripts/check-ok.sh

hooks: ## Once per clone: a push needs a green make check on the pushed tree
	chmod +x scripts/githooks/*
	git config core.hooksPath scripts/githooks

deploy: ## Ship committed code; reuses the check that already passed on this tree
	@git diff --quiet && git diff --cached --quiet || { echo "Commit first"; exit 1; }
	@[ "$$(git rev-parse 'HEAD^{tree}')" = "$$(cat tmp/check-ok 2>/dev/null)" ] && echo "check: passed on this commit already" || $(MAKE) check
	# the app's release step here

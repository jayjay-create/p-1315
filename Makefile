.PHONY: check

check:
	@plan=$$(tr -d '\r' < docs/agents/checks.md | awk -F'|' 'NF >= 8 { if (!seen++) next; for (i = 2; i <= 8; i++) gsub(/^[ \t`]+|[ \t`]+$$/, "", $$i); if ($$2 ~ /^[-:]+$$/) next; if ($$8 !~ /^(filled$$|skipped \((state|user)\):)/) print "empty", $$2; else if ($$7 == "yes" && $$8 == "filled" && $$4 != "-" && $$4 != "") print "run", $$4; else print "off", $$2 }'); \
	if [ -z "$$plan" ]; then echo "check: docs/agents/checks.md holds no row of the check table"; exit 1; fi; \
	undecided=$$(printf '%s\n' "$$plan" | awk '$$1 == "empty" { printf "%s ", $$2 }'); \
	if [ -n "$$undecided" ]; then \
	  files=$$(git ls-files --cached --others --exclude-standard) || files=unreadable; \
	  if printf '%s\n' "$$files" | grep -v -E '\.md$$|^LICENSE[^/]*$$|^\.gitignore$$|^\.gitattributes$$|^\.editorconfig$$|^\.claude/|^\.github/workflows/checks\.yml$$|^(GNUm|[Mm])akefile$$' | grep -q .; then \
	    echo "check: this project holds code, and these check classes are not decided yet: $$undecided"; \
	    echo "check: run /devloop:setup-checks on this branch, which decides them"; \
	    exit 1; \
	  fi; \
	  echo "check: nothing to check yet, this project holds no code"; \
	  exit 0; \
	fi; \
	red=; \
	for target in $$(printf '%s\n' "$$plan" | awk '$$1 == "run" { print $$2 }'); do \
	  $(MAKE) "$$target" || red="$$red $$target"; \
	done; \
	if [ -n "$$red" ]; then echo "check: red:$$red"; exit 1; fi

.PHONY: test-one

test-one:
	@test -n "$(NAME)" || { echo "test-one: give NAME=<test name>"; exit 1; }
	uv run python -m unittest "$(NAME)"

.PHONY: fmt-write

fmt-write:
	uv run ruff format .

.PHONY: fmt fmt-file lint lint-file types test-unit test-file test-e2e scan-secrets scan-deps

fmt:
	uv run ruff format --check .

fmt-file:
	@test -n "$(FILE)" || { echo "fmt-file: give FILE=<path>"; exit 1; }
	uv run ruff format --check --force-exclude "$(FILE)"

lint:
	uv run ruff check .

lint-file:
	@test -n "$(FILE)" || { echo "lint-file: give FILE=<path>"; exit 1; }
	uv run ruff check --force-exclude "$(FILE)"

types:
	uv run mypy

test-unit:
	uv run python -m unittest discover -s tests/unit -t .

test-file:
	@test -n "$(FILE)" || { echo "test-file: give FILE=<path>"; exit 1; }
	uv run python -m unittest "$(FILE)"

test-e2e:
	uv run python -m unittest discover -s tests/e2e -t .

scan-secrets:
	gitleaks git --redact --no-banner

scan-deps:
	uv run pip-audit

.PHONY: services-up

services-up:
	@echo "services-up: no service has to run"

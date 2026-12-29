---
runner: make
all: check
---

<!-- devloop: 0.242.0 508737215 -->
# Checks

| Class | Per-file | Whole | Files | Duration | Blocking | Status |
|---|---|---|---|---|---|---|
| format | fmt-file | fmt | *.py,**/*.py | <1s | yes | filled |
| lint | lint-file | lint | *.py,**/*.py | <1s | yes | filled |
| types | - | types | *.py,**/*.py | 5s | yes | filled |
| unit | test-file | test-unit | urlaubskasse/**,tests/unit/** | 2s | yes | filled |
| integration | - | - | - | - | - | skipped (state): no other service, the browser test covers the interplay |
| end-to-end | - | test-e2e | urlaubskasse/**,tests/e2e/** | 20s | yes | filled |
| secrets | - | scan-secrets | - | 1s | yes | filled |
| dependencies | - | scan-deps | pyproject.toml,uv.lock | 5s | no | filled |
| code-security | - | - | - | - | - | skipped (state): little code of our own, no scanner would add much |

## Running a single test

make test-one NAME=<test name>

## What these checks do not cover

- integration: there is no other service, and the browser test covers the interplay of
  the parts.
- code-security: the program is small; no separate scanner runs.
- dependencies does not block, since its result depends on an outside service.
- The browser tests run in Chromium only, not in Safari.
- No test double-clicks the start file.

## Services that must be running

make services-up

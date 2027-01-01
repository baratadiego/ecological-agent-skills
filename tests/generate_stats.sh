#!/usr/bin/env bash
# ecological-agent-skills — Auto-generate docs/repository-statistics.md
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Usage: bash tests/generate_stats.sh          # update docs/repository-statistics.md
#        bash tests/generate_stats.sh --check  # exit 1 if file is outdated
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

OUT="docs/repository-statistics.md"
CHECK_MODE=false
[[ "${1:-}" == "--check" ]] && CHECK_MODE=true

# ── Counts ────────────────────────────────────────────────────────────────────
SKILL_COUNT=$(find skills/ -maxdepth 1 -mindepth 1 -type d | wc -l | tr -d ' ')
WORKFLOW_COUNT=$(find workflows/ -maxdepth 1 -mindepth 1 -type d | wc -l | tr -d ' ')
R_SCRIPTS=$(find skills/*/scripts/ -name "*.R" -type f 2>/dev/null | wc -l | tr -d ' ')
PY_SCRIPTS=$(find skills/*/scripts/ -name "*.py" -type f 2>/dev/null | wc -l | tr -d ' ')
EXAMPLES=$(find examples/ -name "*_example.md" -type f 2>/dev/null | wc -l | tr -d ' ')
RESOURCES=$(find skills/*/resources/ -name "*.md" -type f 2>/dev/null | wc -l | tr -d ' ')
DOCS_COUNT=$(find docs/ -name "*.md" -type f 2>/dev/null | wc -l | tr -d ' ')
TEST_CSVS=$(find tests/data/ -name "*.csv" -type f 2>/dev/null | wc -l | tr -d ' ')
PY_TESTS=$(find tests/python/ -name "test_*.py" -type f 2>/dev/null | wc -l | tr -d ' ')
R_TESTS=$(find tests/r/ -name "test-*.R" -type f 2>/dev/null | wc -l | tr -d ' ')
SMOKE_CASES=$(python3 -c "import json; print(len(json.load(open('tests/agent_smoke/smoke_test_cases.json'))['cases']))" 2>/dev/null || echo "?")

# CI checks (run ci_check.sh to get count)
CI_CHECKS="?"
if command -v bash >/dev/null 2>&1; then
  CI_LINE=$(bash tests/ci_check.sh 2>/dev/null | grep "Structure checks:" || true)
  if [[ -n "$CI_LINE" ]]; then
    CI_CHECKS=$(echo "$CI_LINE" | grep -oP '\d+/\d+' | head -1)
  fi
fi

# Version from CHANGELOG
VERSION=$(grep -m1 '^\## \[' CHANGELOG.md 2>/dev/null | sed 's/.*\[\(.*\)\].*/\1/' || echo "unknown")
TODAY=$(date '+%Y-%m-%d')

# ── One row per skill ─────────────────────────────────────────────────────────
SKILL_ROWS=$(for d in skills/*/; do
  n() { find "$d$1" -name "$2" -type f 2>/dev/null | wc -l | tr -d ' '; }
  echo "| $(basename "$d") | $(n scripts '*.R') | $(n scripts '*.py') | $(n resources '*.md') |"
done)

# ── Generate ──────────────────────────────────────────────────────────────────
GENERATED=$(cat <<STATS
# Repository Statistics

Generated: ${TODAY}
Version: ${VERSION}

---

## Content Summary

| Category | Count |
|----------|-------|
| Skills | ${SKILL_COUNT} |
| Workflows | ${WORKFLOW_COUNT} |
| R scripts | ${R_SCRIPTS} |
| Python scripts | ${PY_SCRIPTS} |
| Worked examples | ${EXAMPLES} |
| Resource documents | ${RESOURCES} |
| Documentation files (docs/) | ${DOCS_COUNT} |
| Test datasets (CSV) | ${TEST_CSVS} |

## Skill Breakdown

| Skill | R scripts | Python scripts | Resource documents |
|-------|-----------|----------------|--------------------|
${SKILL_ROWS}

## CI Check Results

| Section | Checks |
|---------|--------|
| Structure checks | ${CI_CHECKS} passed |
| Skills verified | ${SKILL_COUNT} |
| Workflows verified | ${WORKFLOW_COUNT} |

## Test Suite

| Test type | Count |
|-----------|-------|
| CI structural checks | ${CI_CHECKS%%/*} |
| Python unit tests (pytest) | ${PY_TESTS} files |
| R unit tests (testthat) | ${R_TESTS} files |
| Agent smoke test cases | ${SMOKE_CASES} |
STATS
)

if $CHECK_MODE; then
  # The counts of the content summary must be the ones in the file
  for row in "Skills | ${SKILL_COUNT}" "Workflows | ${WORKFLOW_COUNT}" "R scripts | ${R_SCRIPTS}" "Python scripts | ${PY_SCRIPTS}"; do
    if ! grep -qxF "| $row |" "$OUT"; then
      echo "DRIFT DETECTED: docs/repository-statistics.md is outdated"
      echo "  actual: $row"
      echo "Run: bash tests/generate_stats.sh"
      exit 1
    fi
  done
  echo "docs/repository-statistics.md is up to date"
  exit 0
else
  echo "$GENERATED" > "$OUT"
  echo "Updated: $OUT"
fi

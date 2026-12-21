#!/usr/bin/env bash
# Every lesson starts where the one before it ended:
# lesson-N/start/ must be identical to lesson-(N-1)/solution/.
# Lesson 1 starts from Docker Compose: its start/ must match app/compose.yaml
# apart from the two `build:` lines, which only matter for building from source.
set -euo pipefail
cd "$(dirname "$0")/../.."

fail=0
prev=""
for lesson in lesson-[0-9][0-9]-*/; do
  lesson=${lesson%/}
  for part in start broken solution README.md; do
    [ -e "$lesson/$part" ] || { echo "MISSING  $lesson/$part"; fail=1; }
  done
  if [ -n "$prev" ]; then
    if diff -r "$prev/solution" "$lesson/start" >/dev/null; then
      echo "ok       $lesson/start = $prev/solution"
    else
      echo "DIFFERS  $lesson/start vs $prev/solution:"
      diff -r "$prev/solution" "$lesson/start" | sed 's/^/         /' || true
      fail=1
    fi
  else
    if diff <(grep -v '^ *build: ' app/compose.yaml | grep -v '^#') <(grep -v '^#' "$lesson/start/compose.yaml") >/dev/null; then
      echo "ok       $lesson/start/compose.yaml = app/compose.yaml (without build:)"
    else
      echo "DIFFERS  $lesson/start/compose.yaml vs app/compose.yaml:"
      diff <(grep -v '^ *build: ' app/compose.yaml | grep -v '^#') <(grep -v '^#' "$lesson/start/compose.yaml") | sed 's/^/         /' || true
      fail=1
    fi
  fi
  prev=$lesson
done
exit $fail

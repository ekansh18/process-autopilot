#!/bin/bash
# Run every test file at the same time, each in its own process. Fails if any of them fails.
cd "$(dirname "$0")/.." || exit 1
logs=$(mktemp -d) && trap 'rm -rf "$logs"' EXIT
pids=()
files=(tests/test_*.py)
for f in "${files[@]}"; do
  uv run --no-sync pytest "$f" -p no:cacheprovider >"$logs/$(basename "$f").log" 2>&1 &
  pids+=($!)
done
failed=0
for i in "${!files[@]}"; do
  log="$logs/$(basename "${files[$i]}").log"
  if wait "${pids[$i]}"; then echo "ok    ${files[$i]}: $(tail -1 "$log")"
  else failed=1; echo "FAIL  ${files[$i]}"; tail -40 "$log"; fi
done
exit $failed

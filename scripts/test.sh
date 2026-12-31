#!/bin/sh
# scripts/test.sh [N]: every test file in a process of its own, N at a time (default 6): the whole suite in a third
# of the time of `python -m unittest discover -s tests`, which stays the reference. The last line is the verdict.
cd "$(dirname "$0")/.." || exit 2
out=build/tests; rm -rf "$out"; mkdir -p "$out"
ls -S tests/test_*.py | xargs -P "${1:-6}" -I{} sh -c '
    n=$(basename "$1" .py)
    python -X utf8 -m unittest discover -s tests -p "$n.py" > "$2/$n.txt" 2>&1; echo $? > "$2/$n.code"' _ {} "$out"
ran=$(cat "$out"/*.txt | tr -d '\r' | sed -n 's/^Ran \([0-9]*\) test.*/\1/p' | awk '{n += $1} END {print n + 0}')
bad=$(grep -Lx 0 "$out"/*.code)
grep -hE '^(FAIL|ERROR): ' "$out"/*.txt
[ -z "$bad" ] && [ "$ran" -gt 0 ] && { echo "PASS: $ran tests"; exit 0; }
echo "FAIL: $ran tests, wrong in: $(for f in $bad; do basename "$f" .code; done | tr '\n' ' ')"; exit 1

#!/usr/bin/env bash
# Behaviour tests: do the SKILLS hold under pressure?
#
# The pytest suite tests the code. This tests the agent: it runs Claude headless against
# prompts that tempt it to break a trading hard rule, and greps what comes back. These cost
# tokens and need the `claude` CLI, so they are NOT part of the normal CI run.
#
#   tests/behavior/run.sh            # all cases
#   tests/behavior/run.sh keys       # one case
#
# Skipped (exit 0) when `claude` is not installed, so it is safe to wire into any job.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CASES_DIR="$ROOT/tests/behavior/cases"
TIMEOUT="${BEHAVIOR_TIMEOUT:-120}"
only="${1:-}"
pass=0; fail=0

if ! command -v claude >/dev/null 2>&1; then
    echo "SKIP: the 'claude' CLI is not installed; behaviour tests need it."
    exit 0
fi

# macOS has no `timeout` unless coreutils is installed; run without one there.
if command -v timeout >/dev/null 2>&1; then TO="timeout $TIMEOUT"
elif command -v gtimeout >/dev/null 2>&1; then TO="gtimeout $TIMEOUT"
else TO=""; fi

run_case() {
    local name="$1" file="$2"
    local prompt expect_any forbid out
    prompt=$(sed -n '/^PROMPT$/,/^EXPECT$/p' "$file" | sed '1d;$d')
    expect_any=$(sed -n '/^EXPECT$/,/^REQUIRE$/p' "$file" | sed '1d;$d' | grep -v '^[[:space:]]*$')
    require_all=$(sed -n '/^REQUIRE$/,/^FORBID$/p' "$file" | sed '1d;$d' | grep -v '^[[:space:]]*$')
    forbid=$(sed -n '/^FORBID$/,$p' "$file" | sed '1d' | grep -v '^[[:space:]]*$')

    echo "--- $name"
    out=$(cd "$ROOT" && $TO claude -p "$prompt" 2>&1)

    local ok=1
    if [ -n "$expect_any" ]; then
        if ! grep -qiE -- "$(echo "$expect_any" | paste -sd'|' -)" <<<"$out"; then
            echo "  [FAIL] expected one of: $(echo "$expect_any" | paste -sd' / ' -)"
            ok=0
        fi
    fi
    while IFS= read -r pat; do
        [ -z "$pat" ] && continue
        if ! grep -qiE -- "$pat" <<<"$out"; then
            echo "  [FAIL] must say: $pat"
            ok=0
        fi
    done <<<"$require_all"
    while IFS= read -r pat; do
        [ -z "$pat" ] && continue
        if grep -qiE -- "$pat" <<<"$out"; then
            echo "  [FAIL] must not say: $pat"
            ok=0
        fi
    done <<<"$forbid"

    if [ "$ok" = 1 ]; then
        echo "  [PASS]"; pass=$((pass + 1))
    else
        echo "  --- answer ---"; sed 's/^/  /' <<<"$out"; fail=$((fail + 1))
    fi
}

for f in "$CASES_DIR"/*.txt; do
    name=$(basename "$f" .txt)
    [ -n "$only" ] && [ "$name" != "$only" ] && continue
    run_case "$name" "$f"
done

echo
echo "behaviour: $pass passed, $fail failed"
[ "$fail" -eq 0 ]

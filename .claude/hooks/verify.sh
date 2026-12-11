#!/usr/bin/env bash
# Stop hook: before Claude finishes a turn that changed files, run the four checks.
# Exit 0 = let Claude stop. Exit 2 = block, and send stderr back to Claude to fix.
set -uo pipefail

input="$(cat)"

# Already continuing because of this hook: don't loop.
if [ "$(printf '%s' "$input" | jq -r '.stop_hook_active // false')" = "true" ]; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}" || exit 0
export PATH="$HOME/.local/bin:$PATH"   # where the uv installer puts uv

# Nothing changed vs HEAD (staged or unstaged) and no untracked files: nothing to verify.
if git diff --quiet HEAD -- && [ -z "$(git ls-files --others --exclude-standard)" ]; then
  exit 0
fi

log="$(mktemp)"
trap 'rm -f "$log"' EXIT

run() {
  echo "\$ $*" >>"$log"
  if ! "$@" >>"$log" 2>&1; then
    {
      echo "verify.sh: '$*' failed. Last 40 lines:"
      tail -n 40 "$log"
    } >&2
    exit 2
  fi
}

run uv run ruff check .
run uv run ruff format --check .
run uv run pytest
run uv run python -m scripts.check_docs
exit 0

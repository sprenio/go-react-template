#!/usr/bin/env sh
# Runs CI-like checks before git push, only for areas touched by outgoing commits.
set -eu

REPO_ROOT="$(git rev-parse --show-toplevel)"
FRONTEND_DIR="$REPO_ROOT/frontend"
BACKEND_DIR="$REPO_ROOT/backend"
TRANSLATIONS_SCRIPT="$REPO_ROOT/.cursor/scripts/check_translations.py"

ZERO_SHA="$(git hash-object --stdin </dev/null | tr '0-9a-f' '0')"

collect_changed_files_for_push() {
  collected_files=""

  while read -r local_ref local_sha remote_ref remote_sha; do
    if [ -z "${local_sha:-}" ]; then
      continue
    fi

    if [ "$local_sha" = "$ZERO_SHA" ]; then
      continue
    fi

    if [ "$remote_sha" = "$ZERO_SHA" ]; then
      merge_base="$(git merge-base main "$local_sha" 2>/dev/null || git merge-base master "$local_sha" 2>/dev/null || true)"
      if [ -n "$merge_base" ]; then
        revision_range="$merge_base..$local_sha"
      else
        revision_range="$local_sha"
      fi
    else
      revision_range="$remote_sha..$local_sha"
    fi

    range_files="$(git diff --name-only "$revision_range" 2>/dev/null || true)"
    if [ -n "$range_files" ]; then
      collected_files="$collected_files
$range_files"
    fi
  done

  printf '%s\n' "$collected_files" | sed '/^$/d' | sort -u
}

CHANGED_FILES="$(collect_changed_files_for_push)"

if [ -z "$CHANGED_FILES" ]; then
  exit 0
fi

printf '%s\n' "$CHANGED_FILES" | grep -q '^frontend/' && RUN_FRONTEND_CHECK=1 || RUN_FRONTEND_CHECK=0
printf '%s\n' "$CHANGED_FILES" | grep -q '^backend/' && RUN_BACKEND_TEST=1 || RUN_BACKEND_TEST=0
printf '%s\n' "$CHANGED_FILES" | grep -qE '^frontend/src/locales/|^backend/locale/' && RUN_TRANSLATIONS_CHECK=1 || RUN_TRANSLATIONS_CHECK=0

if [ "$RUN_FRONTEND_CHECK" -eq 0 ] && [ "$RUN_BACKEND_TEST" -eq 0 ] && [ "$RUN_TRANSLATIONS_CHECK" -eq 0 ]; then
  exit 0
fi

if [ "$RUN_TRANSLATIONS_CHECK" -eq 1 ] && [ -f "$TRANSLATIONS_SCRIPT" ]; then
  echo "pre-push: checking translations (pl source of truth)..." >&2
  if ! python3 "$TRANSLATIONS_SCRIPT"; then
    echo "" >&2
    echo "pre-push: translations check failed (pl is source of truth)." >&2
    echo "pre-push: fix missing keys in locale files, or ask the agent: sync translations" >&2
    exit 1
  fi
fi

if [ "$RUN_FRONTEND_CHECK" -eq 1 ]; then
  echo "pre-push: frontend changes detected — running npm run check..." >&2
  (cd "$FRONTEND_DIR" && npm run check)
fi

if [ "$RUN_BACKEND_TEST" -eq 1 ]; then
  echo "pre-push: backend changes detected — running go test ./..." >&2
  (cd "$BACKEND_DIR" && go test ./...)
fi
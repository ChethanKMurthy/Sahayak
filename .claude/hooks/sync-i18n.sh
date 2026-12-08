#!/usr/bin/env bash
# PostToolUse hook: after editing shared/i18n/strings.json, vendor the strings
# into web/lib/strings.shared.json so web and mobile never drift.
#
# The hook receives tool info on stdin as JSON. We check if the edited file
# path matches the i18n strings file.

set -euo pipefail

INPUT=$(cat)
TOOL=$(echo "$INPUT" | grep -o '"tool_name":"[^"]*"' | head -1 | cut -d'"' -f4 2>/dev/null || true)
FILE_PATH=$(echo "$INPUT" | grep -o '"file_path":"[^"]*"' | head -1 | cut -d'"' -f4 2>/dev/null || true)

if [[ "$FILE_PATH" == *"shared/i18n/strings.json"* ]]; then
    REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
    if command -v node >/dev/null 2>&1 && [ -f "$REPO_ROOT/web/scripts/sync-i18n.mjs" ]; then
        node "$REPO_ROOT/web/scripts/sync-i18n.mjs"
        echo '{"message": "i18n strings synced to web/lib/strings.shared.json"}'
    fi
fi

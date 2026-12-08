#!/usr/bin/env bash
# PreToolUse hook: block any write that contains a full 12-digit Aadhaar number.
# Enforces Sahayak's "masked to last 4, never stored" rule in the dev process.
#
# Receives tool info on stdin as JSON. Scans the content being written.
# Exits non-zero (blocks the write) if an unmasked Aadhaar is found.

set -euo pipefail

INPUT=$(cat)

# Extract the content/new_string being written
CONTENT=$(echo "$INPUT" | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    # Check new_string (Edit tool) or content (Write tool)
    text = data.get('input', {}).get('new_string', '') or data.get('input', {}).get('content', '')
    print(text)
except Exception:
    pass
" 2>/dev/null || true)

if [ -z "$CONTENT" ]; then
    exit 0
fi

# Check for unmasked 12-digit Aadhaar patterns:
# - 12 consecutive digits
# - 4-4-4 with spaces or hyphens
MATCH=$(echo "$CONTENT" | grep -oE '\b[0-9]{12}\b|[0-9]{4}[\s-][0-9]{4}[\s-][0-9]{4}\b' || true)

if [ -n "$MATCH" ]; then
    echo '{"error": "BLOCKED: Content contains what appears to be a full 12-digit Aadhaar number. Sahayak policy: only the last 4 digits may be stored. Use the aadhaar_last4 field type and mask the number before writing."}' >&2
    exit 1
fi

exit 0

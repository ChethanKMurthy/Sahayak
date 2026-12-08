#!/usr/bin/env python3
"""Validate Sahayak form and scheme consistency.

Checks:
  1. Every form JSON parses and has required top-level keys.
  2. Every scheme references a form_template_id that exists in shared/forms/.
  3. All criteria use valid operators.
  4. i18n strings have all 7 required languages.
  5. No full 12-digit Aadhaar numbers appear in forms, schemes, or code.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FORMS_DIR = ROOT / "shared" / "forms"
SCHEMES_DIR = ROOT / "shared" / "schemes"
I18N_FILE = ROOT / "shared" / "i18n" / "strings.json"

REQUIRED_LANGS = {"en", "hi", "kn", "ta", "te", "mr", "bn"}
VALID_OPS = {">=", "<=", ">", "<", "==", "!=", "in", "not_in", "exists", "is_true"}
VALID_FIELD_TYPES = {
    "text", "name", "date", "number", "integer", "currency",
    "boolean", "enum", "phone", "aadhaar_last4", "address", "ifsc",
}
AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")

errors: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)
    print(f"  ERROR: {msg}", file=sys.stderr)


def check_forms() -> dict[str, dict]:
    print("Checking forms...")
    forms = {}
    for f in sorted(FORMS_DIR.glob("*.json")):
        try:
            data = json.loads(f.read_text())
        except json.JSONDecodeError as e:
            err(f"{f.name}: invalid JSON — {e}")
            continue

        if isinstance(data, list):
            for item in data:
                forms[item.get("id", f.stem)] = item
                _check_one_form(f.name, item)
        else:
            forms[data.get("id", f.stem)] = data
            _check_one_form(f.name, data)
    return forms


def _check_one_form(filename: str, data: dict) -> None:
    for key in ("id", "version", "scheme_id", "title", "fields"):
        if key not in data:
            err(f"{filename}: missing required key '{key}'")

    for field in data.get("fields", []):
        ft = field.get("type", "text")
        if ft not in VALID_FIELD_TYPES:
            err(f"{filename}: field '{field.get('key')}' has invalid type '{ft}'")
        if ft == "aadhaar_last4":
            pass
        if field.get("key", "").endswith("aadhaar") and ft != "aadhaar_last4":
            err(f"{filename}: field '{field.get('key')}' should use type 'aadhaar_last4', not '{ft}'")

    text = json.dumps(data)
    for m in AADHAAR_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if len(digits) == 12:
            err(f"{filename}: contains what looks like a full Aadhaar number: {m.group()}")


def check_schemes(forms: dict[str, dict]) -> None:
    print("Checking schemes...")
    for f in sorted(SCHEMES_DIR.glob("*.json")):
        try:
            data = json.loads(f.read_text())
        except json.JSONDecodeError as e:
            err(f"{f.name}: invalid JSON — {e}")
            continue

        if not isinstance(data, list):
            err(f"{f.name}: expected a JSON array")
            continue

        for scheme in data:
            sid = scheme.get("id", "?")
            for key in ("id", "name", "category", "criteria"):
                if key not in scheme:
                    err(f"{f.name}/{sid}: missing required key '{key}'")

            tmpl = scheme.get("form_template_id")
            if tmpl and tmpl not in forms:
                err(f"{f.name}/{sid}: form_template_id '{tmpl}' not found in shared/forms/")

            for crit in scheme.get("criteria", []):
                op = crit.get("op")
                if op not in VALID_OPS:
                    err(f"{f.name}/{sid}: criterion has invalid op '{op}'")


def check_i18n() -> None:
    print("Checking i18n strings...")
    if not I18N_FILE.exists():
        err("shared/i18n/strings.json not found")
        return
    try:
        data = json.loads(I18N_FILE.read_text())
    except json.JSONDecodeError as e:
        err(f"strings.json: invalid JSON — {e}")
        return

    for key, translations in data.items():
        if not isinstance(translations, dict):
            continue
        missing = REQUIRED_LANGS - set(translations.keys())
        if missing:
            err(f"strings.json: key '{key}' missing languages: {', '.join(sorted(missing))}")


def check_no_aadhaar_in_code() -> None:
    print("Checking for full Aadhaar numbers in source...")
    for pattern in ("backend/**/*.py", "web/**/*.ts", "web/**/*.tsx", "web/**/*.mjs"):
        for f in ROOT.glob(pattern):
            if "__pycache__" in str(f) or "node_modules" in str(f):
                continue
            try:
                text = f.read_text()
            except (OSError, UnicodeDecodeError):
                continue
            for m in AADHAAR_RE.finditer(text):
                digits = re.sub(r"\D", "", m.group())
                if len(digits) == 12:
                    err(f"{f.relative_to(ROOT)}: contains full Aadhaar-like number: {m.group()}")


if __name__ == "__main__":
    forms = check_forms()
    check_schemes(forms)
    check_i18n()
    check_no_aadhaar_in_code()

    if errors:
        print(f"\n{len(errors)} error(s) found.", file=sys.stderr)
        sys.exit(1)
    else:
        print("\nAll checks passed.")
        sys.exit(0)

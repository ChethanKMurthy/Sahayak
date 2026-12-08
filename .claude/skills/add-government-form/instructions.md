# Skill: add-government-form

Add a new government form to Sahayak. This skill produces a consistent pull request
that covers all five touchpoints: form template, scheme data, i18n strings, engine
rules, and tests.

## Invocation

The user says something like: "add the old-age pension form" or "add a ration card
application form". Extract:

- **form_id**: kebab-case slug, e.g. `ration-card-application`
- **scheme_id**: the scheme this form serves, e.g. `ration-card-new`
- **category**: one of `pension`, `scholarship`, `identity`, `welfare`, `certificate`
- **form title** in English and Hindi (ask if not provided)
- **eligibility criteria** (fields, operators, values)

## Step-by-step checklist

### 1. Create the form JSON — `shared/forms/<form_id>.json`

Follow the schema in `shared/forms/nsap-pension.json`:

```json
{
  "id": "<form_id>",
  "version": "2024.1",
  "scheme_id": "<scheme_id>",
  "title": {"en": "...", "hi": "..."},
  "jurisdiction": {"country": "IN", "state": "*"},
  "fields": [ ... ],
  "attachments": [ ... ],
  "submit_to": { ... }
}
```

**Field conventions:**
- Every form starts with `applicant_name` (type `name`, required, source_hint `aadhaar.name`)
- Use `aadhaar_last4` type for Aadhaar — NEVER store full 12-digit numbers
- Use existing `FieldType` values: `text`, `name`, `date`, `number`, `integer`, `currency`, `boolean`, `enum`, `phone`, `aadhaar_last4`, `address`, `ifsc`
- `source_hints` reference `<document_type>.<field_key>` (e.g. `aadhaar.dob`)
- `validations`: `nonEmpty`, `pastDate`, `ifsc`, `age>=N`
- If the field is self-declared (like income), set `"self_declared": true`

**Attachment conventions:**
- Use existing `DocumentType` values: `aadhaar`, `ration_card`, `marksheet`, `land_record`, `income_cert`, `caste_cert`, `domicile_cert`, `disability_cert`, `death_cert`, `bank_passbook`, `passport_photo`
- Provide `note` in both `en` and `hi`

### 2. Create or update the scheme entry — `shared/schemes/<category>.json`

Append to the appropriate category file (e.g. `shared/schemes/pensions.json`):

```json
{
  "id": "<scheme_id>",
  "name": {"en": "...", "hi": "..."},
  "category": "<category>",
  "summary": {"en": "...", "hi": "..."},
  "criteria": [
    {"field": "age", "op": ">=", "value": 60, "description": {"en": "...", "hi": "..."}}
  ],
  "household_scheme": false,
  "requires_documents": ["aadhaar"],
  "prerequisite_schemes": [],
  "form_template_id": "<form_id>",
  "benefit": {"en": "...", "hi": "..."}
}
```

**Operator values:** `>=`, `<=`, `>`, `<`, `==`, `!=`, `in`, `not_in`, `exists`, `is_true`

If the scheme is only surfaced when a specific fact is known (e.g. disability),
add `"discovery_gate": ["disability_percent"]`.

### 3. Add i18n strings — `shared/i18n/strings.json`

Add entries for any new user-facing strings the form introduces. The file uses
7 languages keyed as: `en`, `hi`, `kn`, `ta`, `te`, `mr`, `bn`.

Every new key must have all 7 translations. Follow the naming pattern of
existing keys (lowercase, underscore-separated).

### 4. Register prerequisite document mappings (if needed)

If the new scheme issues a document that other schemes depend on, add it to the
two mappings in `backend/app/engine/rules.py`:

- `_PREREQUISITE_DOCS`: add the document type string
- `DOC_FOR_PREREQUISITE_SCHEME`: map `scheme_id` → document type

### 5. Run validation

```bash
python .claude/skills/add-government-form/validate.py
```

This checks:
- Every form JSON parses and has required fields
- Every scheme references a valid form_template_id
- All criteria use valid operators
- i18n strings have all 7 languages
- No full Aadhaar numbers appear anywhere in the codebase

Fix any errors before committing.

## Important rules

- **Never store full Aadhaar numbers.** Use `aadhaar_last4` type only.
- The rules engine (`backend/app/engine/rules.py`) is deterministic — the LLM
  never decides eligibility. Only add criteria that can be evaluated as typed
  predicates over facts.
- After editing `shared/i18n/strings.json`, the PostToolUse hook automatically
  runs `sync-i18n.mjs` to vendor the strings into `web/lib/strings.shared.json`.

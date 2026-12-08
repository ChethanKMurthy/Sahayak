"""Sahayak MCP Server — eligibility tools for any Claude client.

Exposes Sahayak's deterministic rules engine and form/scheme data as MCP tools.
The model calls these to answer eligibility questions; it never decides
eligibility itself.

All PII (Aadhaar numbers) is masked on arrival — the model never sees a full
12-digit number.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Resource,
    TextContent,
    Tool,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
FORMS_DIR = REPO_ROOT / "shared" / "forms"
SCHEMES_DIR = REPO_ROOT / "shared" / "schemes"

AADHAAR_RE = re.compile(r"\b(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})\b")

server = Server("sahayak-mcp")


def _mask_aadhaar(text: str) -> str:
    """Replace full 12-digit Aadhaar numbers with masked version (last 4 only)."""
    def _replace(m: re.Match) -> str:
        return f"XXXX-XXXX-{m.group(3)}"
    return AADHAAR_RE.sub(_replace, text)


def _mask_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively mask Aadhaar numbers in all string values."""
    masked = {}
    for k, v in data.items():
        if isinstance(v, str):
            masked[k] = _mask_aadhaar(v)
        elif isinstance(v, dict):
            masked[k] = _mask_dict(v)
        elif isinstance(v, list):
            masked[k] = [_mask_dict(i) if isinstance(i, dict) else
                         _mask_aadhaar(i) if isinstance(i, str) else i
                         for i in v]
        else:
            masked[k] = v
    return masked


def _load_forms() -> dict[str, dict]:
    """Load all form templates, keyed by form id."""
    forms: dict[str, dict] = {}
    for f in FORMS_DIR.glob("*.json"):
        data = json.loads(f.read_text())
        if isinstance(data, list):
            for item in data:
                forms[item["id"]] = item
        else:
            forms[data["id"]] = data
    return forms


def _load_schemes() -> list[dict]:
    """Load all schemes from every category file."""
    schemes: list[dict] = []
    for f in SCHEMES_DIR.glob("*.json"):
        data = json.loads(f.read_text())
        if isinstance(data, list):
            schemes.extend(data)
    return schemes


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="check_eligibility",
            description=(
                "Check a citizen's eligibility for government schemes. "
                "The profile is a dict of facts (age, income, bpl, gender, etc.). "
                "Returns eligibility status for every matching scheme. "
                "The rules engine is deterministic — this tool decides, the model explains."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "profile": {
                        "type": "object",
                        "description": "Citizen facts: age, income, bpl, gender, marital_status, disability_percent, caste_category, etc.",
                        "additionalProperties": True,
                    },
                    "documents_held": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Document types the citizen already has: aadhaar, ration_card, income_cert, caste_cert, etc.",
                        "default": ["aadhaar"],
                    },
                },
                "required": ["profile"],
            },
        ),
        Tool(
            name="get_form_schema",
            description="Get the full form template for a government form by its ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "form_id": {
                        "type": "string",
                        "description": "Form ID, e.g. 'nsap-pension', 'income-certificate'",
                    },
                },
                "required": ["form_id"],
            },
        ),
        Tool(
            name="required_documents",
            description="List the documents required to submit a form.",
            inputSchema={
                "type": "object",
                "properties": {
                    "form_id": {
                        "type": "string",
                        "description": "Form ID",
                    },
                },
                "required": ["form_id"],
            },
        ),
        Tool(
            name="list_schemes",
            description="List available government schemes, optionally filtered by category.",
            inputSchema={
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Filter by category: pension, scholarship, identity, welfare, certificate. Omit for all.",
                    },
                },
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    if name == "check_eligibility":
        return _check_eligibility(arguments)
    elif name == "get_form_schema":
        return _get_form_schema(arguments)
    elif name == "required_documents":
        return _required_documents(arguments)
    elif name == "list_schemes":
        return _list_schemes(arguments)
    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


def _check_eligibility(args: dict[str, Any]) -> list[TextContent]:
    profile = _mask_dict(args.get("profile", {}))
    docs_held = set(args.get("documents_held", ["aadhaar"]))
    schemes = _load_schemes()

    results = []
    for scheme in schemes:
        criteria_results = []
        all_passed = True
        has_unknown = False

        for crit in scheme.get("criteria", []):
            field = crit["field"]
            op = crit["op"]
            expected = crit["value"]
            actual = profile.get(field)

            if actual is None or actual == "":
                passed = None
                has_unknown = True
            else:
                passed = _eval_criterion(op, actual, expected)
                if passed is False:
                    all_passed = False

            criteria_results.append({
                "field": field,
                "op": op,
                "expected": expected,
                "actual": actual,
                "passed": passed,
                "description": crit.get("description", {}).get("en", ""),
            })

        # Check prerequisites
        missing_prereqs = [
            d for d in scheme.get("requires_documents", [])
            if d in {"income_cert", "caste_cert", "domicile_cert", "disability_cert"}
            and d not in docs_held
        ]

        if not all_passed:
            status = "does_not_qualify"
        elif missing_prereqs:
            status = "needs_prerequisite"
        elif has_unknown:
            status = "needs_info"
        else:
            status = "qualifies"

        results.append({
            "scheme_id": scheme["id"],
            "scheme_name": scheme.get("name", {}).get("en", scheme["id"]),
            "category": scheme.get("category", ""),
            "status": status,
            "criteria": criteria_results,
            "missing_prerequisites": missing_prereqs,
            "benefit": scheme.get("benefit", {}).get("en", ""),
        })

    # Sort: qualifies first, then needs_info, then needs_prerequisite, then does_not_qualify
    order = {"qualifies": 0, "needs_info": 1, "needs_prerequisite": 2, "does_not_qualify": 3}
    results.sort(key=lambda r: order.get(r["status"], 9))

    return [TextContent(type="text", text=json.dumps(results, indent=2, ensure_ascii=False))]


def _eval_criterion(op: str, actual: Any, expected: Any) -> bool | None:
    try:
        if op == ">=":
            return float(actual) >= float(expected)
        elif op == "<=":
            return float(actual) <= float(expected)
        elif op == ">":
            return float(actual) > float(expected)
        elif op == "<":
            return float(actual) < float(expected)
        elif op == "==":
            return str(actual).strip().lower() == str(expected).strip().lower()
        elif op == "!=":
            return str(actual).strip().lower() != str(expected).strip().lower()
        elif op == "in":
            return str(actual).strip().lower() in [str(v).strip().lower() for v in expected]
        elif op == "not_in":
            return str(actual).strip().lower() not in [str(v).strip().lower() for v in expected]
        elif op == "exists":
            return actual is not None and actual != ""
        elif op == "is_true":
            return bool(actual) is True
    except (ValueError, TypeError):
        return None
    return None


def _get_form_schema(args: dict[str, Any]) -> list[TextContent]:
    form_id = args.get("form_id", "")
    forms = _load_forms()
    if form_id not in forms:
        available = sorted(forms.keys())
        return [TextContent(
            type="text",
            text=f"Form '{form_id}' not found. Available forms: {', '.join(available)}",
        )]
    return [TextContent(type="text", text=json.dumps(forms[form_id], indent=2, ensure_ascii=False))]


def _required_documents(args: dict[str, Any]) -> list[TextContent]:
    form_id = args.get("form_id", "")
    forms = _load_forms()
    if form_id not in forms:
        available = sorted(forms.keys())
        return [TextContent(
            type="text",
            text=f"Form '{form_id}' not found. Available forms: {', '.join(available)}",
        )]

    form = forms[form_id]
    docs = []
    for att in form.get("attachments", []):
        docs.append({
            "document": att["doc"],
            "copies": att.get("copies", 1),
            "note_en": att.get("note", {}).get("en", ""),
            "note_hi": att.get("note", {}).get("hi", ""),
        })

    result = {
        "form_id": form_id,
        "form_title": form.get("title", {}).get("en", form_id),
        "submit_to": form.get("submit_to", {}).get("office", {}).get("en", ""),
        "fee": form.get("submit_to", {}).get("fee", 0),
        "required_documents": docs,
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2, ensure_ascii=False))]


def _list_schemes(args: dict[str, Any]) -> list[TextContent]:
    category = args.get("category")
    schemes = _load_schemes()

    if category:
        schemes = [s for s in schemes if s.get("category") == category]

    result = []
    for s in schemes:
        result.append({
            "id": s["id"],
            "name": s.get("name", {}).get("en", s["id"]),
            "category": s.get("category", ""),
            "summary": s.get("summary", {}).get("en", ""),
            "form_template_id": s.get("form_template_id"),
        })

    return [TextContent(type="text", text=json.dumps(result, indent=2, ensure_ascii=False))]


@server.list_resources()
async def list_resources() -> list[Resource]:
    resources = []

    for f in sorted(FORMS_DIR.glob("*.json")):
        resources.append(Resource(
            uri=f"sahayak://forms/{f.stem}",
            name=f"Form: {f.stem}",
            mimeType="application/json",
            description=f"Government form template: {f.stem}",
        ))

    for f in sorted(SCHEMES_DIR.glob("*.json")):
        resources.append(Resource(
            uri=f"sahayak://schemes/{f.stem}",
            name=f"Schemes: {f.stem}",
            mimeType="application/json",
            description=f"Government schemes in category: {f.stem}",
        ))

    return resources


@server.read_resource()
async def read_resource(uri: str) -> str:
    parts = uri.replace("sahayak://", "").split("/")
    if len(parts) != 2:
        return json.dumps({"error": f"Invalid resource URI: {uri}"})

    collection, name = parts
    if collection == "forms":
        path = FORMS_DIR / f"{name}.json"
    elif collection == "schemes":
        path = SCHEMES_DIR / f"{name}.json"
    else:
        return json.dumps({"error": f"Unknown collection: {collection}"})

    if not path.exists():
        return json.dumps({"error": f"Resource not found: {uri}"})

    return path.read_text()


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream)

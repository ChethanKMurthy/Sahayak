# sahayak-mcp

MCP server that exposes Sahayak's eligibility engine and form data to any Claude client.

## Tools

| Tool | Description |
|------|-------------|
| `check_eligibility(profile, documents_held?)` | Check citizen eligibility against all government schemes |
| `get_form_schema(form_id)` | Get the full form template JSON |
| `required_documents(form_id)` | List documents needed to submit a form |
| `list_schemes(category?)` | List available schemes, optionally by category |

## Resources

- `sahayak://forms/{form_id}` — form template JSON
- `sahayak://schemes/{category}` — scheme data by category

## PII safety

All Aadhaar numbers in tool inputs are automatically masked to `XXXX-XXXX-{last4}`
before processing. The model never sees a full 12-digit number.

## Claude Desktop configuration

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "sahayak": {
      "command": "python",
      "args": ["-m", "backend.app.mcp"],
      "cwd": "/path/to/Sahayak"
    }
  }
}
```

## Claude Code configuration

Add to `.claude/settings.json`:

```json
{
  "mcpServers": {
    "sahayak": {
      "command": "python",
      "args": ["-m", "backend.app.mcp"]
    }
  }
}
```

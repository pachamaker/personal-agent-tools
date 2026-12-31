"""Optional PreToolUse policy for legacy Things and Obsidian MCP calls."""
import json
from pathlib import PurePosixPath
import sys


def has_repeat(value):
    if isinstance(value, dict):
        return "repeat" in value or any(has_repeat(v) for v in value.values())
    if isinstance(value, list):
        return any(has_repeat(v) for v in value)
    return False


def denial(event):
    tool = event.get("tool_name", "")
    payload = event.get("tool_input", {})
    if tool.startswith("mcp__things__") and has_repeat(payload):
        return "Set recurrence manually in Things."
    if tool == "mcp__obsidian__vault_delete":
        return "Delete manually in Obsidian."
    if tool == "mcp__obsidian__vault_write":
        path = PurePosixPath(payload.get("path", ""))
        if ".." in path.parts or path.is_absolute() or len(path.parts) < 2 or path.parts[0] not in ("My Projects", "Inbox"):
            return "Check the destination. Use a reviewed edit for an existing note."
    return None


if __name__ == "__main__":
    reason = denial(json.load(sys.stdin))
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
              "permissionDecision": "deny", "permissionDecisionReason": reason}}))

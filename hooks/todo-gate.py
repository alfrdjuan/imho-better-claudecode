#!/usr/bin/env python3
"""PreToolUse hook (*): block every tool unless the session has at least one OPEN todo (create a new one when all are done).
shortcut: open = pending/in_progress in the transcript; fails open if the transcript is unreadable."""
import importlib.util, json, os, sys

CREATE = {"TodoWrite", "TaskCreate"}
EXEMPT = CREATE | {"TaskUpdate", "TaskList", "TaskGet", "ToolSearch", "AskUserQuestion", "EnterPlanMode", "ExitPlanMode",
                   "Read", "Grep", "Glob", "Skill", "WebFetch", "WebSearch"}  # read-only: never deadlock inspection
d = json.load(sys.stdin)
if d.get("agent_id") or os.environ.get("TODO_GATE_OFF"):  # subagent calls share the parent's todo list
    sys.exit(0)
if d.get("tool_name", "").startswith("mcp__"):  # shortcut: all MCP tools exempt, upgrade if a write-capable MCP needs gating
    sys.exit(0)
tool = d.get("tool_name", "")
if tool in EXEMPT:
    sys.exit(0)

def has_open(path):
    spec = importlib.util.spec_from_file_location("tj", os.path.join(os.path.dirname(os.path.abspath(__file__)), "todo-judge.py"))
    tj = importlib.util.module_from_spec(spec); spec.loader.exec_module(tj)
    if any(v[1] not in ("completed", "deleted") for v in tj.tasks(path).values()):
        return True
    last, bad = None, tj.failed(path)  # latest TodoWrite list that applied
    for line in open(path, encoding="utf8"):
        try: c = (json.loads(line).get("message") or {}).get("content")
        except ValueError: continue
        for b in c if isinstance(c, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "TodoWrite" and b.get("id") not in bad:
                last = (b.get("input") or {}).get("todos", [])
    return any(t.get("status") != "completed" for t in last or [])

try:
    if has_open(d["transcript_path"]):
        sys.exit(0)
except SystemExit:
    raise
except Exception:
    sys.exit(0)  # fail open
print("Todo gate: no open todo. Create a new one first with TodoWrite (or TaskCreate; load it via ToolSearch if deferred) for the next step, then retry this call. If neither tool exists in this session, set TODO_GATE_OFF=1.", file=sys.stderr)
sys.exit(2)

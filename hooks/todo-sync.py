#!/usr/bin/env python3
"""Port of omp TTSR rule sync-todo-with-progress.
PostToolUse(Bash): after `gh pr merge|close`, remind to sync todos.
Stop: if todos are open, ask the judge; block only on its verdict (done-but-unmarked, or unfinished and
unexplained), never on open todos alone. The same blocking verdict MAX_REPEAT times in a row lets the stop through;
a different verdict, "ok", or no open todos resets the counter. Every verdict is shown via systemMessage. Fail-open on any error, reported via systemMessage."""
import importlib.util, json, os, re, sys

MAX_REPEAT = 3  # shortcut: counter is per session and resets only on a verdict change/ok, upgrade if it should reset per user prompt
GH = re.compile(r"\bgh\s+pr\s+(merge|close)\b")
MSG = "Sync todo list now: mark items whose success you observed as completed (TaskUpdate/TodoWrite); leave unverified ones open."
Q = {"verdict": {"type": "choice",
     "instructions": "The agent is ending its turn with these todos still open. Judge ONLY from recent_activity and final_reply. Observed tool output (passing tests, build, command results, merged PR, produced artifacts) is evidence; claims are not.",
     "criteria": {"stale": "At least one open todo is evidently done per observed tool output but not marked completed.",
                  "unexplained": "At least one open todo is unfinished, the agent could still work on it, and final_reply does not tell the user why it is open.",
                  "ok": "Every open todo is unfinished and final_reply says why (blocked, waiting on the user, out of scope, or needs something outside this session)."}}}

spec = importlib.util.spec_from_file_location("tj", os.path.join(os.path.dirname(os.path.abspath(__file__)), "todo-judge.py"))
tj = importlib.util.module_from_spec(spec); spec.loader.exec_module(tj)


def open_todos(path):
    todowrite, last_text, bad = [], "", tj.failed(path)
    for line in open(path, encoding="utf8"):
        try: m = json.loads(line).get("message") or {}
        except ValueError: continue
        for b in m.get("content") if isinstance(m.get("content"), list) else []:
            if b.get("type") == "tool_use" and b.get("name") == "TodoWrite" and b.get("id") not in bad:
                todowrite = [t.get("content") for t in (b.get("input") or {}).get("todos", []) if t.get("status") != "completed"]
            elif b.get("type") == "text" and m.get("role") == "assistant":
                last_text = b.get("text", "")
    todos = todowrite + [f"#{k} {v[0]}" for k, v in tj.tasks(path).items() if v[1] not in ("completed", "deleted")]
    return todos, last_text


def main():
    d = json.load(sys.stdin); ev = d.get("hook_event_name")
    if ev == "PostToolUse" and GH.search((d.get("tool_input") or {}).get("command", "")):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": MSG}}))
    elif ev == "Stop" and not tj.off():
        sf = os.path.expanduser("~/.claude/state/todo-judge/" + re.sub(r"\W", "", d.get("session_id", "x")) + ".sync.json")
        try: prev = json.load(open(sf))
        except Exception: prev = {}
        todos, text = open_todos(d["transcript_path"])
        if not todos:
            if prev: os.remove(sf)
            return
        try: v = tj.ask(f"Open todos: {'; '.join(todos)}\nfinal_reply: {text[-2000:]}", d["transcript_path"], Q)
        except Exception as e:
            print(json.dumps({"systemMessage": f"todo-sync: judge ERROR, open todos not checked, allowing stop ({type(e).__name__}: {e}). Open: {todos}"})); return
        reason = {"stale": f"Judge: evidence shows some open todo(s) are done but not marked. Open: {todos}. {MSG}",
                  "unexplained": f"Judge: open todos are unfinished and your reply doesn't say why: {todos}. Finish them, or tell the user why each is still open."}.get(v)
        if not reason:  # ok: reset
            if prev: os.remove(sf)
            print(json.dumps({"systemMessage": f"todo-sync: verdict={v}, open todos explained: {todos}{tj.fallback_note}"})); return
        n = prev.get("n", 0) + 1 if prev.get("verdict") == v else 1  # verdict changed -> restart count
        if n >= MAX_REPEAT:
            os.remove(sf) if prev else None
            print(json.dumps({"systemMessage": f"todo-sync: verdict={v} {n}x in a row, allowing stop. Open todos: {todos}{tj.fallback_note}"})); return
        os.makedirs(os.path.dirname(sf), exist_ok=True)
        json.dump({"verdict": v, "n": n}, open(sf, "w"))
        print(json.dumps({"decision": "block", "reason": f"({n}/{MAX_REPEAT}) " + reason + tj.fallback_note}))


try:
    main()
except Exception as e:  # fail open, but visibly: exit-0 stderr is hidden
    print(json.dumps({"systemMessage": f"todo-sync: hook error, todo check skipped ({type(e).__name__}: {e})"}))

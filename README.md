# imho-better-claudecode

A Claude Code plugin that keeps Claude honest about its todo list: no changes without an open todo, and no "done" without evidence.

## Install

Inside Claude Code:

```
/plugin marketplace add alfrdjuan/imho-better-claudecode
/plugin install imho-better-claudecode@imho-better-claudecode
```

**Required on recent Claude Code:** turn on the todo tools, or `todo-gate` will block shell commands, edits and subagents with no way for Claude to unblock itself. Add this to `~/.claude/settings.json`:

```json
{
  "env": { "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1" }
}
```

Then restart Claude Code. To update later:

```
/plugin marketplace update imho-better-claudecode
/plugin update imho-better-claudecode@imho-better-claudecode
```

To remove: `/plugin uninstall imho-better-claudecode@imho-better-claudecode`.

## Hooks

| Hook | Event | What it does |
|---|---|---|
| `todo-gate` | `PreToolUse` (all tools) | Blocks a tool call unless the session has an open todo. |
| `todo-judge` | `PreToolUse` on `TodoWrite`, `TaskUpdate` | When a todo is marked done or removed, asks an LLM judge whether the transcript shows evidence for it. |
| `todo-sync` | `PostToolUse` on `Bash`, and `Stop` | After `gh pr merge` or `close`, reminds Claude to update todos. At stop, asks the judge whether open todos are done or unexplained. |

`todo-gate` always lets these through: `Read`, `Grep`, `Glob`, `Skill`, `WebFetch`, `WebSearch`, `ToolSearch`, `AskUserQuestion`, `EnterPlanMode`, `ExitPlanMode`, `TodoWrite`, `TaskCreate`, `TaskUpdate`, `TaskList`, `TaskGet`, every `mcp__*` tool, and calls made inside a subagent. Everything else needs an open todo, including `Agent` and `TaskStop`.

To limit loops, `todo-judge` allows a completion on the second consecutive `gap` verdict, and `todo-sync` allows the stop on the third identical blocking verdict in a row. A judge that keeps switching between `stale` and `unexplained` restarts that count.

A todo that is already completed the first time it appears in a `TodoWrite` list is not judged.

## Requirements

- macOS or Linux, with `python3` on `PATH`.
- A session that has `TodoWrite` or `TaskCreate` (see the setting above; checked on Claude Code 2.1.346, where a headless session had neither without it). If you can't get them, set `TODO_GATE_OFF=1` before starting Claude Code. Prefixing a command with it does nothing.

### The judge

`todo-judge` and the stop check ask a model for a verdict. With no setup they run `claude -p --model haiku --effort low` on your Claude Code login, which counts toward your usage and takes a few seconds per check.

Change it in the `env` block of `~/.claude/settings.json`:

| Variable | Default | Effect |
|---|---|---|
| `TODO_JUDGE` | on | `off` disables both checks. |
| `TODO_JUDGE_MODEL` | `haiku` | Model alias or ID. Required with `TODO_JUDGE_URL`. |
| `TODO_JUDGE_EFFORT` | `low` | Effort for the `claude -p` judge. Ignored with `TODO_JUDGE_URL`. |
| `TODO_JUDGE_URL` | unset | OpenAI-compatible base URL (or full `/chat/completions` URL) to use instead of `claude -p`. Must be `https`, except for localhost. |
| `TODO_JUDGE_API_KEY` | unset | Sent as a bearer token to `TODO_JUDGE_URL`. |
| `TODO_JUDGE_TIMEOUT` | `45` | Seconds, at most 55. |

```json
{
  "env": {
    "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1",
    "TODO_JUDGE_URL": "https://api.example.com/v1",
    "TODO_JUDGE_MODEL": "your-model"
  }
}
```

`settings.json` is plain text. To keep the key out of it, export `TODO_JUDGE_API_KEY` in your shell instead.

If the judge fails, the hooks report `judge ERROR` and let the action through.

Up to about 12 KB of recent transcript is sent to the judge. Secret redaction is pattern-based and can miss things. The stop check also sends the open todos and the end of Claude's last reply.

## Turning it off

- `TODO_GATE_OFF=1` disables `todo-gate` only. Set it before starting Claude Code.
- `/plugin disable imho-better-claudecode@imho-better-claudecode` disables everything.

State is kept in `~/.claude/state/todo-judge/`.

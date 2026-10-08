### The project file

A project can carry settings in `{{project_dir}}/config.json`, committed with the code so the whole team shares them. {{product}} reads three keys from it: `hooks`, `profiles` and `permissions`.

```json
{
  "hooks": {
    "session_start": [{ "command": "git log --oneline -5" }],
    "pre_tool_use": [{ "matcher": "run_command", "command": "./scripts/guard.sh", "timeout_ms": 5000 }]
  },
  "profiles": {
    "careful": { "effort": "high", "swarm_effort": "high" }
  },
  "permissions": {
    "deny": ["run_command(rm -rf*)"]
  }
}
```

A project file can never set where requests go or what they cost: provider choices, keys, the monthly budget and the workflow budget are ignored if a file contains them.

### Hooks

Hooks are shell commands that run at eight moments:

| Hook | When | What its result does |
|---|---|---|
| `session_start` | once when a chat turn starts | its output is added to the agent's instructions |
| `pre_tool_use` | before a tool runs, after approval | exit code 2 blocks the call; what it printed to stderr is the reason the agent sees |
| `post_tool_use` | after a tool returns | informational only |
| `user_prompt_submit` | when you send a message, before the run starts | exit code 2 refuses the message, and what the hook printed to stderr is the reason you see |
| `stop` | when a run ends | informational only |
| `notification` | when an approval or a question is waiting for you | informational only |
| `pre_compact` | before `/compact` summarises the conversation | informational only |
| `session_end` | when you quit {{product}} (it runs for every trusted project opened in that session) | informational only, within 5 seconds in all |

The hooks that cannot change anything never hold up the run.

Each hook has a `command`, an optional `matcher` (a regular expression tested against the tool name, for example `run_command` or `write_file|edit_file`), a `timeout_ms` between 1 and 30,000 (default 10,000) and an `output_cap` (how much of its output is kept) between 1 and 16,384 (default 4,096).

A hook runs only in a trusted project, with the same cleaned environment agent commands get. It can read these variables: `{{env_prefix}}EVENT` (the hook name), `{{env_prefix}}PROJECT` (the project folder) and, for tool hooks, `{{env_prefix}}TOOL` (the tool name). A few events add facts: `stop` sets `{{env_prefix}}STATUS` and `{{env_prefix}}RUN_ID`, `notification` sets `{{env_prefix}}KIND` (`approval` or `question`) and `{{env_prefix}}RUN_ID`, `pre_compact` sets `{{env_prefix}}RUN_ID`, and `user_prompt_submit` sets `{{env_prefix}}PROMPT` (the first 8 KB of the message). The same three values are also set under their earlier names, `SWARMCODE_EVENT`, `SWARMCODE_PROJECT` and `SWARMCODE_TOOL`, so existing hook scripts keep working.

### Permission rules {#permission-rules}

`permissions` holds three lists of rules, `allow`, `ask` and `deny`:

```json
{
  "permissions": {
    "allow": ["run_command(git status*)", "read_file"],
    "ask": ["run_command(git push*)"],
    "deny": ["run_command(rm -rf*)", "web_fetch(*.internal.example)"]
  }
}
```

A rule is a tool name, or a tool name with a pattern in brackets: a glob on the command for `run_command`, on the project-relative path for the file tools, or on the host for `web_fetch`. An MCP tool is named by its full name. A list keeps its first 100 rules; a rule longer than 256 bytes is ignored.

- **`deny`** beats the other lists: the call is refused, and the agent sees `blocked by rule <rule>`.
- **`ask`** always asks, in every approval mode, even Full access.
- **`allow`** skips the question, except for a command {{product}} classifies as dangerous and for a private-network fetch, which still follow the mode. It covers one plain command only, never a chained one (`;`, `&&`, `|`, a redirect or a substitution).
- A tool no rule names follows the approval mode as usual.

Rules are read only for a trusted project, like hooks.

### Profiles

A profile is a named set of choices you switch a conversation to in one step. Names are 1 to 32 letters, digits, `_` or `-`. A profile may set `model`, `swarm_model`, `effort` and `swarm_effort`; the conversation keeps its provider, so a model must be one your current provider offers.

<!-- source: D:lib/swarm_code/project_config.ex:9-17,87-96,118-160, D:lib/swarm_code/engine/rules.ex:1-37,40-60, D:lib/swarm_code/engine/operation.ex:295-333, D:lib/swarm_code/hooks.ex:1-63,296-320, D:lib/swarm_code/engine.ex:89, D:lib/swarm_code/engine/run_server.ex:4341-4346,4540-4545, D:lib/swarm_code/quit.ex:144-165 (ncode/B lib/swarm_code/hooks.ex:156-169 adds the NCODE_ names; the CLI gets them in phase-2 A3, C:apps/swarm_code_daemon/lib/swarm_code/domain/hooks.ex:147-151), D:lib/swarm_code_web/live/workspace_live.ex:7494-7556, D:lib/swarm_code/engine/project_context.ex:37-50 -->

---
title: Project instructions, memory and config
description: Tell agents how your project works with AGENTS.md, keep facts in memory, add your own commands, agent definitions and skills, and use the project file.
---

Everything on this page lives in files you can read, edit and commit: instruction files in the project, and a `{{project_dir}}` folder for memory, commands, agent definitions, workflows and the project file. The desktop app reads the same files.

## Instructions and memory

{{> shared/instructions}}

## In the terminal {#in-the-terminal}

- Instructions and hooks take effect only in a trusted project: type `/trust` once (see [Approvals and trust](/docs/cli/approvals/)).
- Settings has a **Memory & instructions** section, and a **Library** section for your custom commands, agent definitions, skills and workflows.
- `/agents` lists the agent definitions a swarm can use.
- `{{cmd}} config path` prints where the project's `config.json`, `MEMORY.md` and instruction file are.

## The project file and hooks

{{> shared/project-config}}

Hooks also receive the same values under their earlier names, `SWARMCODE_EVENT`, `SWARMCODE_PROJECT` and `SWARMCODE_TOOL`, so older hook scripts keep working; read the `{{env_prefix}}` names in new ones.

### More hook events {#more-hooks}

Besides the three hooks above, a project file can hook five more moments. They use the same `command`, `matcher`, `timeout_ms` and `output_cap`, run only in a trusted project, and get the same cleaned environment:

| Hook | When | What its result does |
|---|---|---|
| `user_prompt_submit` | when you send a message, before the run starts | exit code 2 refuses the message, and what the hook printed to stderr is the reason you see |
| `stop` | when a run ends | informational only |
| `notification` | when an approval or a question is waiting for you | informational only |
| `pre_compact` | before `/compact` summarises the conversation | informational only |
| `session_end` | when you quit the session (the app runs it when you quit it) | informational only, with a short time limit |

The hooks that cannot change anything never hold up the run.

### Permission rules {#permission-rules}

`permissions` is a third key of the project file: three lists of rules, `allow`, `ask` and `deny`.

```json
{
  "permissions": {
    "allow": ["run_command(git status*)", "read_file"],
    "ask": ["run_command(git push*)"],
    "deny": ["run_command(rm -rf*)", "web_fetch(*.internal.example)"]
  }
}
```

A rule is a tool name, or a tool name with a pattern in brackets: a glob on the command for `run_command`, on the project-relative path for the file tools, or on the host for `web_fetch`. An MCP tool is named by its full name. Each list holds at most 100 rules of at most 300 bytes.

- **`deny`** beats the other lists: the call is refused, and the agent sees `blocked by rule <rule>`. In a headless run that counts as a denied call.
- **`ask`** always asks, in every approval mode, even Full access.
- **`allow`** skips the question, except for a command {{product}} classifies as dangerous and for a private-network fetch, which still follow the mode.
- A tool no rule names follows the approval mode as usual.

Rules are read only for a trusted project, like hooks. Settings → **Project file** lists the hooks and the three rule lists, read-only, with `Edit {{project_dir}}/config.json; {{cmd}} reads it for trusted projects only.`

### The project file in the terminal

The terminal shows the project file (its hooks and rules) in Settings → **Project file**, read-only: edit `{{project_dir}}/config.json` in your editor and commit it. There is no `/profile` command in the terminal; switch a conversation's model and effort with `/model` and `/effort` (see [Modes and run types](/docs/cli/modes/#model-and-effort)).

<!-- source: C:README.md:244-245, C:docs/settings.md:7-9,113-121, C:apps/swarm_code_core/lib/swarm_code/commands.ex:13-50, C:apps/swarm_code_cli/lib/swarm_code_cli/release/config_command.ex:230-240, C:apps/swarm_code_daemon/lib/swarm_code/domain/hooks.ex:145-152, C:apps/swarm_code_daemon/lib/swarm_code/domain/workflows.ex:90-94, D:lib/swarm_code/engine/project_context.ex:108-116, D:lib/swarm_code/hooks.ex:12-16,157-163 -->
<!-- notes: depends on phase 2 (lane A3): the CLI sets only SWARMCODE_EVENT/PROJECT/TOOL today (C:apps/swarm_code_daemon/lib/swarm_code/domain/hooks.ex:147-151, unchanged on ncode/A 8a70a02); A3 adds NCODE_EVENT/PROJECT/TOOL beside them (plan-v2 §4.1 A3, assumption 7), as lane B already does for the desktop (ncode/B lib/swarm_code/hooks.ex:162-168). The shared partial's {{env_prefix}} names are true for 0.1.0 only with A3 merged; listed in lane-D.md. -->

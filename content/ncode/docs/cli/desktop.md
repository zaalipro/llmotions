---
title: Works with the desktop app
description: The CLI and the desktop app share one database on your Mac. How to switch between them, what only the app does, and how the two differ.
---

The `{{cmd}}` command and the {{product}} desktop app are two ways into the same work. If you use both on one Mac, this page is the one to read.

{{> shared/together}}

## When `{{cmd}}` refuses to start

With the app open, every `{{cmd}}` command except `--version` and `--help` stops at once with exit code `3`:

```term
The {{product}} app is open, and only one of them can use your conversations at a time.
Quit the {{product}} app, then run {{cmd}} again.
```

Quit the app ([[⌘Q]], closing its window is not enough), then run the command again. To continue a conversation you started in the app, open it with `/resume` in the session, or `{{cmd}} --resume <conversation-id>`.

On the other side, reopen the app only after you have quit every `{{cmd}}` session ([[Ctrl]]+[[C]] twice).

If you start the app while a `{{cmd}}` session is already open, the session shows a banner shortly after: `The {{product}} app is open on the same database. Quit it, or stop your runs here and quit (Ctrl-C twice).` Nothing is lost; quit one of the two.

## Upgrading together

Update both on the same day: {{product}} {{version}} (the app) goes with `{{cmd}}` {{cli_version}}. The app and the command are numbered separately, so their versions can differ; both are the 0.2 line. The database format changes with the app, and `{{cmd}}` refuses a database it does not understand rather than risk it. A `{{cmd}}` 0.1.0 refuses a database that a 0.2 app has upgraded, so update the command after the app, with the [installer](/docs/cli/install/#update):

| `{{cmd}}` says | Do this |
|---|---|
| `This {{product}} database needs an upgrade that only the {{product}} app makes.` | open the app once, quit it, run `{{cmd}}` again |
| `This {{product}} database was upgraded by a newer {{product}} app than this {{cmd}} supports.` | update `{{cmd}}`: re-run the [installer](/docs/cli/install/#update). The 0.2.0 message adds `Install the {{cmd}} CLI that matches your {{product}} app ({{cmd}} --version shows this one: …)` |

Neither message changes anything in the database.

## How the two differ

| Topic | Desktop app | `{{cmd}}` |
|---|---|---|
| Interface | a native window | full-screen terminal, plain line mode, headless `-p` |
| Ultra | missions: an orchestrator, workers and validators, with Mission Control | big tasks run as workflows; missions are not in `{{cmd}}` yet |
| Worker and Validator model | **Worker model** and **Validator model** settings | the same two settings, with the same words (the Validator model only matters for missions in the app) |
| Scheduled tasks | fire on their schedule | can be created, edited and run now; never fire (the library says so) |
| Storage retention | applied once a day | the settings are shared; not applied |
| `/resume` | resumes the last stopped run | opens a conversation (the run is `/resume-run`) |
| Model and approvals | controls in the composer | `/model`, `/worker_model`, `/approval`, `/trust` |
| Answering approvals | buttons | the keys `y Y A d D n`; Read-only asks in both, with approve, deny and deny and stop |
| Rewind a turn | edit and resend, which restores no files | `/rewind` and `/undo` put back the conversation, the files, or both |
| Provider presets | enter the details yourself | presets for Anthropic, OpenAI, OpenRouter, DeepSeek, Ollama, LM Studio and any OpenAI-compatible endpoint |
| MCP `.mcp.json` import | no | yes |
| Settings from scripts | no | [`{{cmd}} config`](/docs/cli/config/) |
| Themes | several themes, each dark and light | the same eight palettes, each dark and light, with an accent colour |

The desktop documentation has its own page on [using the app with the CLI](/docs/desktop/cli/).

<!-- source: C:apps/swarm_code_cli/lib/swarm_code_cli/release/persisted_session.ex:973-976,990-1003, C:apps/swarm_code_daemon/lib/swarm_code/daemon/schema/refusal.ex:12-52, C:README.md:66-68, C:README.md:111-118, C:AGENTS.md:123-137, C:apps/swarm_code_daemon/lib/swarm_code/daemon/boot.ex:14, C:apps/swarm_code_daemon/lib/swarm_code/domain/runtime.ex:4, C:docs/settings.md:67-83,164-169, C:apps/swarm_code_core/lib/swarm_code/settings/registry/actions.ex:8-80, C:apps/swarm_code_core/lib/swarm_code/commands.ex:22-23,38-42, D:lib/swarm_code_web/components/chat.ex:66 -->

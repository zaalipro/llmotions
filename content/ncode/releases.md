## 0.2.1 — 2026-10-08 {#v0-2-1}
- desktop: ncode-0.2.1.dmg sha256 d2771c02414c5d4b715e0c0975c0923178841f8a0df2fec3f46cc16313d4e018

### What's new in the Mac app

- **Read-only asks.** In read-only mode ncode now asks before each write and each command, instead of blocking them. Allow this one, deny it, or deny it and stop the run.
- **Rewind from a turn.** Pick a turn and go back: the files that turn and the later turns changed are restored, and the conversation returns with them, so you can edit the prompt and send it again.
- **Permission rules and hook events.** The project config file takes permission rules, and project hooks can now react to more events.
- **A live plan for multi-step work.** When a task takes several steps, the agent keeps a plan that updates as it works, so you can see what is done and what is next.
- **Effort slider.** The effort setting is now a slider that follows the theme colours.
- **Fixes.** Clearer messages when a rewind or a shell command cannot finish, and a round of smaller fixes.

The command-line app has its own release, CLI 0.2.0, which goes with this version. This developer preview requires macOS 15 or later on Apple silicon. The Mac app is not notarized; follow the [first-launch guide](/docs/desktop/install/#first-launch).

## CLI 0.2.0 — 2026-10-08 {#cli-v0-2-0}
- cli: ncode-0.2.0-darwin-arm64.tar.gz sha256 3a5d4c6bf376f10c56738d9b423c206ea83ccc1e748f427677f96f842bbc81e8

### What's new in the command-line app

- **Same engine as the Mac app.** The command-line app now shares the Mac app's 0.2 engine, so conversations, approvals, rewind and workflows behave the same in both. If the Mac app has upgraded your database to a version this command-line app does not know, it says so and leaves the database untouched. A database file with the wrong permissions gets its own message and the `chmod 600` command to fix it.
- **Read-only asks.** In read-only mode, ncode now asks before it writes or runs a command, instead of refusing outright. Allow this one, deny it, or deny it and stop the run. Manual approval picks trust the project like the Mac app does and say so.
- **Rewind.** `/rewind`, or Esc twice, lists your turns. Going back restores the files that turn and the later turns changed, and takes the conversation back with them, so you can edit the prompt and send it again.
- **A steadier terminal.** A slow terminal no longer ends your session, and a busy terminal pipe no longer crashes the screen. Queued messages survive switching conversation or quitting, `/queue` lists, edits and removes them, and a failed run shows the HTTP status and how to retry it.
- **Faster to drive.** Shift-Tab cycles Ask, Auto and Plan with one notice. Ctrl-R searches earlier prompts, Ctrl-V pastes an image, a draft that starts with `!` runs a shell command, drafts can be stashed, and Option-Left and Option-Right move by word. Pickers and lists are sized to their rows. The Worker and Validator model names match the Mac app, and the exit summary shows what the session spent.
- **Scripts and automation.** `ncode -p` reads UTF-8 input and writes the same output under any locale. `--output-format text|json|stream-json`, `--max-turns`, `--max-budget-usd`, `--approval read-only|auto|full` and `--fail-on-denied` make a headless run predictable, and `--resume` takes a conversation title or id prefix.
- **First run and settings.** A first run with no provider opens the Providers page. `ncode config` shows and edits settings from the shell, and permission rules, project hooks and the plan tool follow the Mac app.
- **Clean shutdown.** Closing the terminal window or sending SIGTERM now stops the session's runs and closes the session cleanly, with the summary printed, and the session-end hooks run when you quit.

This developer preview requires macOS 15 or later on Apple silicon and installs with the one-line installer; see [Install](/docs/cli/install/). Run the installer again to update from 0.1.0. Your conversations, settings and keys are kept.

## 0.2.0 — 2026-10-06 {#v0-2-0}
- desktop: ncode-0.2.0.dmg sha256 57f84ceec543458ea8cb8d1313a73e5c00ee8ecb821aad2b5829b82c249084e9

### What's new in the Mac app

- **Ultra missions.** In Ultra mode the orchestrator plans big work as a mission: a validation contract, features and milestones, an approval card above the message box, parallel isolated workers, scrutiny and user-testing validators, fix rounds, and a Mission Control view. Approving a mission lets its workers run non-dangerous commands without asking. See [Ultra missions](/docs/desktop/missions/).
- **Worker model.** The "Sub agent model" setting is now called Worker model.
- **Validator model.** A new Validator model setting chooses the model that checks a mission's work. By default it is the same as your main model.
- **Speed monitor.** The sidebar shows tokens per second and time to first token next to the memory chip: one row for chat, two rows (Main and Worker) for consensus or swarm runs, and three rows (Orchestrator, Worker and Validator) in Ultra. It shows a live estimate while a reply streams and the exact figure when it finishes.

The command-line app has its own release, CLI 0.2.0. This developer preview requires macOS 15 or later on Apple silicon. The Mac app is not notarized; follow the [first-launch guide](/docs/desktop/install/#first-launch).

## 0.1.0 — 2026-10-04 {#v0-1-0}
- cli: ncode-0.1.0-darwin-arm64.tar.gz sha256 78585c7667f906e7ef12f6252436213fa17f62da723a857fe46f28d550fd3ed7
- desktop: ncode-0.1.0.dmg sha256 d4634033708c0d7117b15a8110fb761b2c1b66484a93227bb5457c3b4ca1813e

### What's in this preview

- A local-first coding assistant for the terminal and the Mac desktop, sharing conversations and settings on your machine.
- Bring your own Anthropic or OpenAI-compatible provider key and choose models for different roles.
- Work in chat, swarm, consensus, plan or goal mode, with deterministic workflows and multi-step research.
- Keep control with project trust, command approvals, questions and guidance for running agents.
- Connect MCP tools, inspect activity and usage, and rewind file-tool edits to saved checkpoints.

This developer preview requires macOS 15 or later on Apple silicon. The Mac app is not notarized; follow the [first-launch guide](/docs/desktop/install/#first-launch).

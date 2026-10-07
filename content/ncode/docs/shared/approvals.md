### Approval modes

Every project has one approval mode. It decides what an agent may do without asking you first.

| Mode | Reads and searches | File writes | Shell commands | Fetching a local or private address |
|---|---|---|---|---|
| Read-only (shown as **Ask**) | allowed | asks | asks, for every command | asks |
| Auto | allowed | allowed | a *safe* command runs; any other command asks | asks |
| Full access | allowed | allowed | allowed | allowed |

Four rules sit on top of the table:

- **Read-only asks; it no longer refuses.** Every file write and every command, even a *safe* one, opens an approval card. You can approve it once or deny it, and the card for a Read-only project offers only approve, deny, and deny and stop. "Allow for this run" and "always allow" are not offered, and a command you allowed "always" in another mode does not skip the question here, so each write is yours to see.
- A command {{product}} classifies as **dangerous** always asks, even in Full access, and "always allow" can never cover it.
- A command classified as **safe** (for example `ls`, `git status` or `cat notes.txt | grep todo`) runs without asking in Auto and Full access.
- Reading a page on `localhost`, a private range such as `10.x` or `192.168.x`, or a link-local address asks in Read-only and Auto. Public pages never ask.

A workflow or swarm in a Read-only project waits on the same cards, and a card nobody answers times out after 10 minutes. A mode change applies to the next step: a card already waiting keeps the answers it was raised with.

### Project trust

A folder you add is **untrusted** and starts in Read-only, so its agents ask before every write and command. Until you trust it:

- its instruction files (`AGENTS.md` and friends) reach no prompt;
- its hooks do not run.

Trusting a project records your consent and moves it to Auto. A project you already put in Full access stays in Full access.

### Remembered commands

When you allow a command family "always", {{product}} stores that prefix with the project, so the next matching command in any conversation of that project runs without asking in Auto and Full access. Dangerous commands are never remembered, and a conversation without a project remembers nothing. In Read-only nothing is remembered and every command still asks. You can review and forget remembered prefixes later.

<!-- source: D:lib/swarm_code/engine/policy.ex:16-41, C:docs/superpowers/plans/2026-10-07-cli-0.2.0/00_contract.md:§7.1, D:lib/swarm_code/projects/project.ex:18,29, D:lib/swarm_code/projects.ex:175-189, D:lib/swarm_code/engine/project_context.ex:108-116, D:lib/swarm_code/hooks.ex:12-16, D:lib/swarm_code/engine/run_server.ex:1823-1832,4936-4952, D:lib/swarm_code/tools/web_fetch.ex:67-90, D:lib/swarm_code_web/live/settings_live.ex:1426-1432 -->

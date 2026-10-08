---
title: Providers and models
description: Add your own model providers from presets, paste keys, fetch model lists, choose the model and effort per role and per conversation, and track cost.
---

{{> shared/providers}}

## Adding a provider in the terminal

Open Settings at **Providers** (`{{cmd}} settings providers`, or [[F2]] in a session) and add one from a preset. The preset fills in the kind and the base URL:

| Preset | Kind | Base URL |
|---|---|---|
| Anthropic | Anthropic | `https://api.anthropic.com` |
| OpenAI | OpenAI-compatible | `https://api.openai.com/v1` |
| OpenRouter | OpenAI-compatible | `https://openrouter.ai/api/v1` |
| DeepSeek | OpenAI-compatible | `https://api.deepseek.com/v1` |
| Ollama | OpenAI-compatible | `http://localhost:11434/v1` |
| LM Studio | OpenAI-compatible | `http://localhost:1234/v1` |
| Other | OpenAI-compatible | the URL you enter |

The new provider starts as a draft. Paste the key, then press [[Ctrl]]+[[S]]: {{product}} creates it and tests the key against the endpoint. A provider on your own machine or private network (Ollama, LM Studio, a server on your LAN) needs no key.

Then **fetch models**: {{product}} reads the endpoint's model list and saves it, and the screen where you started the fetch says what happened, for example `12 models · 3 new · 2 removed`, or the error in a sentence, with nothing changed. The saved list replaces the old one, so a model the endpoint renamed (to an id such as `ms/glm-5.2`, slash included) appears under its new id and the old id is gone; a conversation that still names a removed model keeps sending it until you pick another. **Fetch every provider's models** does the same for every provider and lists one line per provider. A list of more than 2,000 models is only added to, never replaced, and says how many were kept. Each provider also has its own list of effort levels.

From a shell, the same steps are:

```sh
{{cmd}} config record add provider --preset openrouter
printf '%s' "$OPENROUTER_API_KEY" | {{cmd}} config secret provider:OpenRouter --stdin
{{cmd}} config set models.chat OpenRouter/<model-id>
```

The record takes the preset's name (`Anthropic`, `OpenRouter`, …) unless you give `--name`. The preset can be named by id or by display name, in any case; `--base-url` and `--kind anthropic|openai` override what the preset fills in. See [`{{cmd}} config`](/docs/cli/config/#records).

![OpenRouter provider settings with a masked API key, model settings and the fetched model list.](/assets/shots/cli/settings-providers.webp)

## Choosing models

| Where | Setting or command | Scope |
|---|---|---|
| Default chat model | **Chat model** (`models.chat`) in Models & effort | every new conversation |
| Default worker model | **Worker model** (`models.sub_agent`) | agents started from now on |
| Validator model | **Validator model** (`models.validator`); the setting reads "the main model" until you choose | checking a mission's work in the ncode app; the CLI's Ultra runs workflows and does not use it |
| Other roles | `models.scheduled`, `models.workflow`, `models.implementer` | their runs |
| This conversation | `/model`, `/worker_model` | this conversation, saved |
| This session only | `{{cmd}} --model <model>` or `--model provider/model` | until you quit or use `/model`; nothing is saved |

Until you choose, the chat and worker models are those of the first provider with a key. Effort works the same way: **Default effort**, **Worker effort** and **Validator effort** in Settings, `/effort` and `/worker_effort` in a conversation (see [Modes and run types](/docs/cli/modes/#model-and-effort)).

## Cost and budget

- `/cost` shows the tokens and cost of this conversation, by model.
- **Usage** in the [[Ctrl]]+[[P]] palette opens the usage view.
- Settings → **Pricing** holds the price per million tokens of each model and its context window.

## Context window

A model with no context window of its own gets **1,000,000 tokens**, and the status line shows what is used against it (`ctx 8k/1M`). {{product}} keeps the history it sends to 75 % of the window. Set a model's own window, from 8,000 to 2,000,000 tokens, in Settings → **Models & effort** under **context windows** (one row for each model the conversation uses; [[R]] puts a row back to the default) or in **Pricing**; the Mac app's Pricing page edits the same value. A model that has no price row yet opens its price draft first, because a window is stored on the price row. If a provider's real window is smaller than the one {{product}} assumes and it refuses a long history, {{product}} trims under what the provider named, keeps that smaller budget for the rest of the run and carries on.
- Settings → **Budget & usage** sets the monthly budget (`budget.monthly_usd`).

## Setting a provider from the environment

On a Mac where the database has no usable provider yet, the first launch can create one from `{{env_prefix}}PROVIDER`, `{{env_prefix}}MODEL`, `{{env_prefix}}BASE_URL` and `{{env_prefix}}API_KEY` (the model is required; `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` alone also default the endpoint). The provider is named after the matching preset, or after the host, and Settings says that the model came from `env {{env_prefix}}MODEL · first run`. After that, environment variables never add providers or change a conversation's model. See the [Quickstart](/docs/cli/quickstart/#from-the-environment).

<!-- source: C:apps/swarm_code_core/lib/swarm_code/settings/registry/actions.ex:8-80, C:apps/swarm_code_daemon/lib/swarm_code/daemon/service/settings/providers.ex:1062-1089, C:apps/swarm_code_daemon/lib/swarm_code/daemon/service/session_configuration.ex:107-121, C:README.md:13-18, C:README.md:155-158, C:README.md:223-224, C:README.md:240-241, C:README.md:255-258, C:README.md:264-272, C:docs/settings.md:15-37,171-175, C:apps/swarm_code_core/lib/swarm_code/commands.ex:19-23,44, C:AGENTS.md:45-51, C:apps/swarm_code_daemon/lib/swarm_code/daemon/service/settings/providers.ex, C:apps/swarm_code_daemon/lib/swarm_code/daemon/service/context_window.ex, D:CHANGELOG.md (ncode 0.2.2, pass 74 K1) -->

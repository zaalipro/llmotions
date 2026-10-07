---
title: Install
description: Install the ncode command with one line, check it, put it on your PATH, update it, remove it, or build it from source.
---

The `{{cmd}}` command installs into your home folder with one line. It needs no administrator password and touches nothing outside its own folders.

## One-line install

```sh
{{install}}
```

The installer:

1. checks that the Mac runs macOS {{min_macos}} or later on {{arch}}, and stops with a message otherwise;
2. downloads the release for version {{cli_version}} and checks its SHA-256 checksum against the one pinned in the installer; on a mismatch it stops and changes nothing;
3. puts the release in `~/.local/share/{{cmd}}` in one step, so an interrupted or failed install leaves the release you had (see [Update](#update)), clears any quarantine mark, and writes a small `{{cmd}}` command in `~/.local/bin`;
4. prints the installed version, the one line that puts the command on your `PATH` if it is not there yet, and what to do next:

```term
Installed {{cmd}} {{cli_version}}: ~/.local/bin/{{cmd}} -> ~/.local/share/{{cmd}}
{{cmd}} {{cli_version}}
Next: {{cmd}} settings providers  (add your model key; {{cmd}} has no built-in key)
```

It never touches your conversations, settings or keys: those live in the {{product}} data folder, `{{data_dir}}`, which the desktop app shares.

To install somewhere else, set a prefix. The release then goes to `<prefix>/share/{{cmd}}` and the command to `<prefix>/bin`:

```sh
curl -fsSL {{install_url}} | {{env_prefix}}PREFIX="$HOME/tools" sh
```

![The ncode 0.1.0 installer on Darwin arm64: download, checksum confirmation, isolated installation paths and a PATH hint.](/assets/shots/cli/install.webp)

This screenshot is the 0.1.0 installer; later versions also print the installed version and the next step, as shown above.

## Check that it works

```sh
{{cmd}} --version
```

This prints `{{cmd}} {{cli_version}}`. `{{cmd}} --help` prints every option, with examples, the short flags and the exit codes. Both are answered before anything else starts, so they work even while the desktop app is open. The plain words work too: `{{cmd}} version`, `{{cmd}} help` and `{{cmd}} doctor` (short for `{{cmd}} config doctor`). Any other single word that is not a folder is refused with `{{cmd}}: '<word>' is not a folder or a command. Did you mean --help? (To open a folder named <word>, use ./<word>.)`.

## Put ~/.local/bin on your PATH {#path}

If your shell says `command not found: {{cmd}}`, the folder is not on your `PATH` yet. The installer tells you when that is the case and prints the exact line to run; it never edits your shell files itself.

For zsh, the default shell on macOS:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

For bash:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bash_profile
source ~/.bash_profile
```

## Update

Run the same line again:

```sh
{{install}}
```

It replaces the release without a gap: the new release is unpacked beside the old one, the two are swapped, and if anything fails along the way the old release is put back. Your conversations, settings and keys stay where they are, so nothing is lost. Quit any running `{{cmd}}` session first, because a running session needs the files of the release it started from.

## Uninstall

```sh
{{uninstall}}
```

The installer first lists exactly what it will remove and asks:

```term
{{cmd}}: these paths will be removed:
  ~/.local/bin/{{cmd}}
  ~/.local/bin/{{old_cmd}}
  ~/.local/share/{{cmd}}
Remove these? [y/N]
```

The answer is read from your terminal, so it works even though the script comes through a pipe. Anything but `y` removes nothing. In a script with no terminal, add `--yes` (`... | sh -s -- --uninstall --yes`); without it the installer stops with `{{cmd}}: --uninstall needs --yes when not run from a terminal.` If a release from before the rename is still in `~/.local/share/{{old_cmd}}`, it is listed and removed too. By hand, the same is:

```sh
rm -f ~/.local/bin/{{cmd}} ~/.local/bin/{{old_cmd}}
rm -rf ~/.local/share/{{cmd}} ~/.local/share/{{old_cmd}}
```

> **Warning** Neither way deletes your data. `{{data_dir}}` holds your conversations, settings and provider keys, and the desktop app uses the same folder. Delete it only if you are removing the app too and want everything gone.

## Installer options {#installer-options}

When you run the installer from a pipe, put its options after `sh -s --`. It checks every option before it does anything, so a typo can never install or remove something:

| Option | Does |
|---|---|
| `--help`, `-h` | prints the usage and exits; nothing is installed or removed (also `--uninstall --help`) |
| `--uninstall` | lists what it removes, asks, then removes it |
| `--yes` | with `--uninstall` only: do not ask |

Any other option exits with code `2` and `{{cmd}}: unknown option '<x>'. Run with --help.`

## The old command name {#old-command}

{{product}} was called by another name before this release, and its command was `{{old_cmd}}`. The installer also writes `{{old_cmd}}` as an alias: it runs `{{cmd}}` with the same arguments and, in a terminal, prints a one-line note that the name has changed. Scripts that call `{{old_cmd}}` keep working; move them to `{{cmd}}` when you can, because the alias will be removed in a later release. The older `{{old_env_prefix}}…` environment variables are still read too (see [Environment variables](/docs/cli/env/)).

## Developer preview: why it opens without a warning {#developer-preview}

{{product}} {{cli_version}} is a developer preview. It is not notarized by Apple, because notarizing needs a paid Apple Developer ID, which {{product}} does not have yet.

macOS checks an unnotarized program when it carries a *quarantine* mark, which browsers and Mail add to everything they download. `curl` adds no such mark, so a release installed by the one-line installer starts without a Gatekeeper prompt. As a precaution the installer also removes any quarantine mark from the release it installs. A release you download with a browser and unpack yourself is quarantined, and macOS refuses to run its programs until the mark is removed (see the manual install below).

## Install the release by hand {#manual-install}

If you prefer not to pipe a script into `sh`, download [ncode-{{cli_version}}-darwin-arm64.tar.gz](https://code.llmotions.com/downloads/ncode-{{cli_version}}-darwin-arm64.tar.gz) directly:

```sh
cd ~/Downloads
curl -fLO https://code.llmotions.com/downloads/ncode-{{cli_version}}-darwin-arm64.tar.gz
shasum -a 256 ncode-{{cli_version}}-darwin-arm64.tar.gz
```

Compare the printed checksum with the one on the [releases page](/releases/); stop if they differ. Then unpack it and put it where the installer would:

```sh
tar -xzf ncode-{{cli_version}}-darwin-arm64.tar.gz
mkdir -p ~/.local/share ~/.local/bin
rm -rf ~/.local/share/{{cmd}}
mv ncode-{{cli_version}} ~/.local/share/{{cmd}}
chmod 0600 ~/.local/share/{{cmd}}/releases/COOKIE
ln -sf ~/.local/share/{{cmd}}/bin/{{cmd}} ~/.local/bin/{{cmd}}
```

If you downloaded the archive with a browser instead of `curl`, clear the quarantine mark before the first run, or macOS blocks the programs inside:

```sh
xattr -dr com.apple.quarantine ~/.local/share/{{cmd}}
```

## Build from source {#build-from-source}

For contributors. You need [mise](https://mise.jdx.dev), which installs the pinned Erlang, Elixir and Rust versions, plus a C11 compiler, `python3` and, on macOS, the Xcode command line tools (`clang` and `codesign`).

```sh
git clone {{cli_repo}}.git
cd swarm-code-cli
mise install
mise exec -- mix setup
scripts/install.sh
```

`scripts/install.sh` builds the release (including the native terminal helper) and installs it exactly like the one-line installer, into `~/.local/share/{{cmd}}` and `~/.local/bin`; `{{env_prefix}}PREFIX` changes the prefix. Re-run it after pulling changes.

> **Note** The full contributor gate, `mix precommit`, is for maintainers: it re-derives the shared engine from a checkout of the desktop app's repository at a pinned commit, which is not public. Building, installing and running the tests do not need it.

<!-- source: C:docs/superpowers/plans/2026-10-07-cli-0.2.0/00_contract.md:G1, code/install.sh (0.2.0 installer: options, atomic replace, quarantine, next steps), C:scripts/install.sh:4-37, C:README.md:179-186, C:rel/overlays/bin/swarmcode:66-79,165-168, C:scripts/dev/build_release.sh:9-24, C:AGENTS.md:16-19,25,27,42, C:.tool-versions:1-3 -->
<!-- notes:
carried over (the contributor installer today): C:scripts/install.sh:4-15 (prefix, share and bin paths), C:scripts/install.sh:22-25 (replace in place, COOKIE 0600), C:scripts/install.sh:27-37 (the command shim, the PATH hint), C:scripts/install.sh:7-9 (nothing outside the prefix, conversations survive), C:README.md:179-186 (update = re-run), C:rel/overlays/bin/swarmcode:66-79 (--version prints "<cmd> <vsn>", the launcher follows a symlink), C:rel/overlays/bin/swarmcode:165-168 (--help/--version answered by the launcher), C:scripts/dev/build_release.sh:9-24, C:AGENTS.md:16-19,25,27,42 (toolchain, mix setup, precommit needs the desktop checkout), C:.tool-versions:1-3.
post-rename (lane A branch ncode/A, not yet on main): scripts/install.sh:16-17 (NCODE_PREFIX, SWARMCODE_PREFIX still read, share/ncode), :30-41 (ncode and swarmcode shims), rel/overlays/bin/swarmcode:13-16 (the alias note on a terminal's stderr).
blocked on lane F (phase 3): --check --release must not pass until these are re-read from code/install.sh. Depends on lane F's install.sh (plan-v2 §4.6 steps 3, 5-13), re-verify before release: the macOS/arm64 refusal, the pinned SHA-256 check, --uninstall and what it removes, the tarball name and layout ncode-<v>/bin/ncode, the Releases download URL, the PATH hint wording, NCODE_PREFIX in the one-liner.
No signing claim: the only codesign step is the build's ad-hoc signature of the platform helper (C:apps/swarm_code_daemon/mix.exs:50-65); lane A dropped its 'signed' wording (ncode/A 8a70a02).
K11: quarantine applies to browser downloads, not curl (plan-critique K11; inv-docs §9, GUESSED standard macOS behaviour, not re-tested here).
-->

#!/bin/sh
# ncode one-line installer: curl -fsSL https://code.llmotions.com/install.sh | sh
#
# Downloads the pinned ncode release, checks its SHA-256 against the value
# below, and installs it into ~/.local/share/ncode with the command in
# ~/.local/bin. Nothing outside the prefix is touched; conversations,
# settings and keys live in the data folder and are never changed.
#
#   sh -s -- --help      print this usage and exit
#   sh -s -- --uninstall list the files it would remove, ask, then remove the release,
#                        the ncode command, the swarmcode alias and an old share/swarmcode
#   --yes                with --uninstall: do not ask (needed when there is no terminal)
#   NCODE_PREFIX=/path   install under /path/share/ncode and /path/bin
#   NCODE_VERSION        install another pinned version (the checksum below is for 0.2.0)
#   NCODE_TARBALL_URL    download the tarball from another URL (a mirror, or file:// for testing);
#                        the pinned checksum is still enforced
#   NCODE_TEST_SHA256    test suites only: replaces the pinned checksum
set -eu

usage() {
  cat <<'EOF'
Usage: install.sh [--uninstall [--yes]] [--help]

  (no option)         download ncode, check its checksum and install it
  --uninstall         list what would be removed, ask, then remove it
  --yes               with --uninstall: do not ask (needed without a terminal)
  -h, --help          print this text and exit; nothing is installed or removed

Environment:
  NCODE_PREFIX        install under PREFIX/share/ncode and PREFIX/bin (default ~/.local)
  NCODE_TARBALL_URL   download the tarball from another URL (the checksum is still enforced)

When piped from curl, pass options after "sh -s --":
  curl -fsSL https://code.llmotions.com/install.sh | sh -s -- --uninstall
EOF
}

# True when /dev/tty can be opened, so a question can be asked even when stdin is the script.
have_tty() {
  ( exec < /dev/tty ) 2>/dev/null
}

uninstall() {
  prefix="$1"
  share="$2"
  bin="$3"
  assume_yes="$4"
  legacy="$prefix/share/swarmcode"

  echo "ncode: these paths will be removed:"
  echo "  $bin/ncode"
  echo "  $bin/swarmcode"
  echo "  $share"
  if [ -e "$legacy" ]; then
    echo "  $legacy"
  fi
  echo "Your data folder is not touched."

  if [ "$assume_yes" != 1 ]; then
    if ! have_tty; then
      echo "ncode: --uninstall needs --yes when not run from a terminal." >&2
      return 2
    fi
    printf 'Remove these? [y/N] '
    answer=""
    read -r answer < /dev/tty || answer=""
    case "$answer" in
      y|Y|yes|YES|Yes) ;;
      *) echo "Nothing was removed."; return 0 ;;
    esac
  fi

  rm -f -- "$bin/ncode" "$bin/swarmcode"
  rm -rf -- "$share"
  if [ -e "$legacy" ]; then
    rm -rf -- "$legacy"
  fi
  echo "Removed ncode from $prefix. Your data folder was not touched."
}

main() {
  VERSION="${NCODE_VERSION:-0.2.0}"
  # The orchestrator replaces the next line with the checksum of the 0.2.0 tarball after the
  # release build. Until then the installer refuses to run (see the check below).
  SHA256="REPLACE_WITH_0.2.0_SHA256"
  if [ -n "${NCODE_TEST_SHA256:-}" ]; then
    SHA256="$NCODE_TEST_SHA256"
  fi
  name="ncode-${VERSION}-darwin-arm64.tar.gz"
  url="${NCODE_TARBALL_URL:-https://code.llmotions.com/downloads/${name}}"
  prefix="${NCODE_PREFIX:-${SWARMCODE_PREFIX:-$HOME/.local}}"
  share="$prefix/share/ncode"
  bin="$prefix/bin"

  want_help=0
  want_uninstall=0
  want_yes=0
  for arg in "$@"; do
    case "$arg" in
      -h|--help) want_help=1 ;;
      --uninstall) want_uninstall=1 ;;
      --yes) want_yes=1 ;;
      *)
        echo "ncode: unknown option '$arg'. Run with --help." >&2
        return 2
        ;;
    esac
  done
  if [ "$want_help" = 1 ]; then
    usage
    return 0
  fi
  if [ "$want_yes" = 1 ] && [ "$want_uninstall" != 1 ]; then
    echo "ncode: unknown option '--yes'. Run with --help." >&2
    return 2
  fi
  if [ "$want_uninstall" = 1 ]; then
    uninstall "$prefix" "$share" "$bin" "$want_yes"
    return $?
  fi

  case "$SHA256" in
    ""|*[!0-9a-f]*)
      echo "ncode: this installer has no checksum yet." >&2
      return 1
      ;;
  esac
  if [ "${#SHA256}" -ne 64 ]; then
    echo "ncode: this installer has no checksum yet." >&2
    return 1
  fi

  if [ "$(uname -s)" != "Darwin" ] || [ "$(uname -m)" != "arm64" ]; then
    echo "ncode: this release needs macOS 15 or later on Apple silicon (arm64)." >&2
    return 1
  fi
  major="$(sw_vers -productVersion | cut -d. -f1)"
  if [ "$major" -lt 15 ]; then
    echo "ncode: this release needs macOS 15 or later (this Mac runs $(sw_vers -productVersion))." >&2
    return 1
  fi

  tmp="$(mktemp -d "${TMPDIR:-/tmp}/ncode-install.XXXXXX")"
  # A signal runs the clean-up once through the EXIT trap; "exit" keeps the script from going on.
  trap 'rm -rf -- "$tmp" "$share.new"; rm -f -- "$bin/ncode.new" "$bin/swarmcode.new"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  echo "Downloading ncode $VERSION"
  curl -fsSL -o "$tmp/$name" "$url"

  actual="$(shasum -a 256 "$tmp/$name" | cut -d' ' -f1)"
  if [ "$actual" != "$SHA256" ]; then
    echo "ncode: checksum mismatch for $name (expected $SHA256, got $actual). Nothing was installed." >&2
    return 1
  fi
  echo "Checksum OK"

  tar -xzf "$tmp/$name" -C "$tmp"
  [ -x "$tmp/ncode-$VERSION/bin/ncode" ] || { echo "ncode: the archive has no bin/ncode" >&2; return 1; }

  # Replace the release atomically: the new tree is complete next to the old one before any
  # rename, and a failed rename puts the old release back.
  mkdir -p -- "$prefix/share" "$bin"
  rm -rf -- "$share.new" "$share.old"
  mv -- "$tmp/ncode-$VERSION" "$share.new"
  chmod 0600 "$share.new/releases/COOKIE"
  if [ -e "$share" ]; then
    mv -- "$share" "$share.old" || { echo "ncode: could not move the old release aside. Nothing was changed." >&2; return 1; }
  fi
  if ! mv -- "$share.new" "$share"; then
    if [ -e "$share.old" ]; then
      mv -- "$share.old" "$share" || true
    fi
    echo "ncode: could not put the new release in place; the previous release was restored." >&2
    return 1
  fi
  rm -rf -- "$share.old"
  # A copy that carries a quarantine mark (a browser download, a mirror) would stop at Gatekeeper.
  xattr -dr com.apple.quarantine "$share" 2>/dev/null || true

  printf '#!/bin/sh\nexec "%s/bin/ncode" "$@"\n' "$share" > "$bin/ncode.new"
  printf '#!/bin/sh\nexec "%s/bin/swarmcode" "$@"\n' "$share" > "$bin/swarmcode.new"
  chmod 0755 "$bin/ncode.new" "$bin/swarmcode.new"
  mv -f -- "$bin/ncode.new" "$bin/ncode"
  mv -f -- "$bin/swarmcode.new" "$bin/swarmcode"

  echo "Installed ncode $VERSION: $bin/ncode -> $share"
  installed="$("$bin/ncode" --version 2>/dev/null | head -n 1)" || installed=""
  if [ -n "$installed" ]; then
    echo "$installed"
  fi
  case ":$PATH:" in
    *":$bin:"*) ;;
    *)
      echo "$bin is not on your PATH. To add it:"
      echo "  echo 'export PATH=\"$bin:\$PATH\"' >> ~/.zshrc"
      ;;
  esac
  echo "Next: ncode settings providers  (add your model key; ncode has no built-in key)"
}

main "$@"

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
#   NCODE_VERSION        override the archive version; the platform checksum still applies
#   NCODE_TARBALL_URL    download the tarball from another URL (a mirror, or file:// for testing);
#                        the pinned checksum is still enforced
#   NCODE_TEST_SHA256    test suites only: replaces the pinned checksum
#   NCODE_TEST_UNAME_S, NCODE_TEST_UNAME_M, NCODE_TEST_LIBC
#                        test suites only: stand in for uname -s, uname -m and the glibc version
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

# pass 89a: the release this machine takes: darwin-arm64, linux-x86_64 or
# linux-arm64 (aarch64 is arm64). Anything else is refused in one sentence.
release_target() {
  os="${NCODE_TEST_UNAME_S:-$(uname -s)}"
  machine="${NCODE_TEST_UNAME_M:-$(uname -m)}"
  case "$os/$machine" in
    Darwin/arm64 | Darwin/aarch64) echo darwin-arm64 ;;
    Darwin/*)
      echo "ncode: this release needs macOS 15 or later on Apple silicon (arm64)." >&2
      return 1
      ;;
    Linux/x86_64 | Linux/amd64) echo linux-x86_64 ;;
    Linux/aarch64 | Linux/arm64) echo linux-arm64 ;;
    *)
      echo "ncode: there is no ncode release for $os $machine (macOS on Apple silicon, Linux x86_64 or arm64)." >&2
      return 1
      ;;
  esac
}

# pass 89a: Linux needs glibc 2.35 or later (Ubuntu 22.04+, Debian 12+);
# musl (Alpine) is not supported. The version must be two or three
# dot-separated decimal fields, its major and minor at most 4 digits each.
linux_glibc_ok() {
  libc="${NCODE_TEST_LIBC-$(getconf GNU_LIBC_VERSION 2>/dev/null || true)}"
  case "$libc" in
    "glibc "*) ;;
    *)
      echo "ncode: this Linux has no glibc (musl and Alpine are not supported); ncode needs glibc 2.35 or later." >&2
      return 1
      ;;
  esac
  version="${libc#glibc }"
  case "$version" in
    *[!0-9.]* | .* | *. | *..* | *.*.*.*) version="" ;;
    *.*) ;;
    *) version="" ;;
  esac
  major="${version%%.*}"
  rest="${version#*.}"
  minor="${rest%%.*}"
  if [ -z "$version" ] || [ "${#major}" -gt 4 ] || [ "${#minor}" -gt 4 ]; then
    echo "ncode: could not read the glibc version ($libc)." >&2
    return 1
  fi
  if [ "$major" -lt 2 ] || { [ "$major" -eq 2 ] && [ "$minor" -lt 35 ]; }; then
    echo "ncode: this Linux has glibc $version; ncode needs 2.35 or later (Ubuntu 22.04+, Debian 12+)." >&2
    return 1
  fi
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

finish_install() {
  result=$?
  trap - EXIT
  trap '' HUP INT TERM
  set +e
  # The last rename commits the release. File presence survives a signal between commands.
  if [ "$publishing" = 1 ] && [ -d "$stage/ncode.new" ]; then
    restored=1
    if [ -d "$stage/ncode.old" ]; then
      if [ -e "$share" ] || [ -L "$share" ] || ! mv -- "$stage/ncode.old" "$share"; then
        restored=0
      fi
    fi
    for cmd in swarmcode ncode; do
      [ ! -e "$wrappers/$cmd.new" ] || continue
      if [ -L "$bin/$cmd" ]; then
        restored=0
      elif [ "$bin/$cmd" -ef "$wrappers/$cmd.installed" ]; then
        if [ -f "$wrappers/$cmd.old" ]; then
          mv -f -- "$wrappers/$cmd.old" "$bin/$cmd" || restored=0
        else
          rm -f -- "$bin/$cmd" || restored=0
        fi
      else
        # An unexpected replacement is not ours to move or delete.
        restored=0
      fi
    done
    if [ "$restored" = 0 ]; then
      echo "ncode: incomplete restoration. Keep $stage and $wrappers for recovery." >&2
      stage= wrappers= lock=
    elif [ -d "$share" ]; then
      echo "ncode: the previous release was restored." >&2
    fi
    [ "$result" != 0 ] || result=1
  fi
  [ -z "$wrappers" ] || rm -rf -- "$wrappers"
  [ -z "$stage" ] || rm -rf -- "$stage"
  [ -z "$lock" ] || rmdir -- "$lock"
  rm -rf -- "$tmp"
  exit "$result"
}

main() {
  VERSION="${NCODE_VERSION:-1.0.0}"
  LINUX_VERSION="${NCODE_VERSION:-1.1.0}"
  # The next line holds the SHA-256 of the 1.0.0 Darwin tarball, stamped by the release build.
  SHA256="7ab64be74929f1a1277eaa881c9b6b38bade7ca662597d2868aec92a843377cb"
  SHA256_LINUX_X86_64="6b51f7751f237463f5972c6630788528ca96dd5afdbe236841e745d589a41996"
  SHA256_LINUX_ARM64="ac44ac8ca9009626e2f74907c816ded32aab150e50b0540c4ec583ec2a18f889"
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
  target="$(release_target)" || return 1
  case "$target" in
    darwin-arm64) pinned="$SHA256" ;;
    linux-x86_64) VERSION="$LINUX_VERSION"; pinned="$SHA256_LINUX_X86_64" ;;
    linux-arm64) VERSION="$LINUX_VERSION"; pinned="$SHA256_LINUX_ARM64" ;;
  esac
  if [ -n "${NCODE_TEST_SHA256:-}" ]; then
    pinned="$NCODE_TEST_SHA256"
  fi
  name="ncode-${VERSION}-${target}.tar.gz"
  url="${NCODE_TARBALL_URL:-https://code.llmotions.com/downloads/${name}}"

  case "$pinned" in
    ""|*[!0-9a-f]*)
      echo "ncode: this installer has no checksum yet for $target." >&2
      return 1
      ;;
  esac
  if [ "${#pinned}" -ne 64 ]; then
    echo "ncode: this installer has no checksum yet for $target." >&2
    return 1
  fi

  case "$target" in
    darwin-*)
      major="$(sw_vers -productVersion | cut -d. -f1)"
      if [ "$major" -lt 15 ]; then
        echo "ncode: this release needs macOS 15 or later (this Mac runs $(sw_vers -productVersion))." >&2
        return 1
      fi
      ;;
    linux-*)
      linux_glibc_ok || return 1
      ;;
  esac

  stage= wrappers= lock= publishing=0
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/ncode-install.XXXXXX")"
  trap finish_install EXIT
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM
  echo "Downloading ncode $VERSION ($target)"
  curl -fsSL -o "$tmp/$name" "$url"

  actual="$(sha256_of "$tmp/$name")"
  if [ "$actual" != "$pinned" ]; then
    echo "ncode: checksum mismatch for $name (expected $pinned, got $actual). Nothing was installed." >&2
    return 1
  fi
  echo "Checksum OK"

  tar -xzf "$tmp/$name" -C "$tmp"
  [ -x "$tmp/ncode-$VERSION/bin/ncode" ] || { echo "ncode: the archive has no bin/ncode" >&2; return 1; }

  mkdir -p -- "$prefix/share" "$bin"
  if ! mkdir -- "$prefix/share/.ncode-install.lock"; then
    echo "ncode: cannot acquire the installation lock. Check for another installer." >&2
    return 1
  fi
  lock="$prefix/share/.ncode-install.lock"
  if [ -L "$share" ] || { [ -e "$share" ] && [ ! -d "$share" ]; }; then
    echo "ncode: not a plain release directory: $share" >&2
    return 1
  fi
  stage="$(mktemp -d "$prefix/share/.ncode-install.XXXXXX")"
  wrappers="$(mktemp -d "$bin/.ncode-install.XXXXXX")"
  mv -- "$tmp/ncode-$VERSION" "$stage/ncode.new"
  chmod 0600 "$stage/ncode.new/releases/COOKIE"
  if [ "${target%%-*}" = darwin ]; then
    xattr -dr com.apple.quarantine "$stage/ncode.new" 2>/dev/null || true
  fi

  # Keep an inode reference to each new shim: rollback must never remove a replacement.
  for cmd in ncode swarmcode; do
    if [ -L "$bin/$cmd" ] || { [ -e "$bin/$cmd" ] && [ ! -f "$bin/$cmd" ]; }; then
      echo "ncode: not a plain launcher: $bin/$cmd" >&2
      return 1
    fi
    if [ -f "$bin/$cmd" ]; then
      ln -- "$bin/$cmd" "$wrappers/$cmd.old"
    fi
    printf '#!/bin/sh\nexec "%s/bin/%s" "$@"\n' "$share" "$cmd" > "$wrappers/$cmd.new"
    chmod 0755 "$wrappers/$cmd.new"
    ln -- "$wrappers/$cmd.new" "$wrappers/$cmd.installed"
  done

  publishing=1
  for cmd in ncode swarmcode; do
    mv -f -- "$wrappers/$cmd.new" "$bin/$cmd"
  done
  if [ -d "$share" ]; then
    mv -- "$share" "$stage/ncode.old"
  fi
  mv -- "$stage/ncode.new" "$share"
  publishing=0

  echo "Installed ncode $VERSION: $bin/ncode -> $share"
  installed="$("$bin/ncode" --version 2>/dev/null | head -n 1)" || installed=""
  if [ -n "$installed" ]; then
    echo "$installed"
  fi
  case ":$PATH:" in
    *":$bin:"*) ;;
    *)
      echo "$bin is not on your PATH. To add it:"
      if [ "${target%%-*}" = darwin ]; then
        echo "  echo 'export PATH=\"$bin:\$PATH\"' >> ~/.zshrc"
      else
        echo "  export PATH=\"$bin:\$PATH\""
        echo "  (add that line to ~/.bashrc, or to ~/.zshrc if you use zsh, to keep it)"
      fi
      ;;
  esac
  echo "Next: ncode settings providers  (add your model key; ncode has no built-in key)"
}

main "$@"

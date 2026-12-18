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
#   NCODE_VERSION        install another pinned version (the checksum below is for 1.0.0)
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

main() {
  VERSION="${NCODE_VERSION:-1.0.0}"
  # The next line holds the SHA-256 of the 1.0.0 tarball, stamped by the release build.
  SHA256="7ab64be74929f1a1277eaa881c9b6b38bade7ca662597d2868aec92a843377cb"
  SHA256_LINUX_X86_64="964be4c8c9cbac5c8eaef7aa19af832bd5c5d29d3c44cb1e1d49a1db2ccc5fb4"
  SHA256_LINUX_ARM64="daee5180e65d16955fc1223bc785e367d1cbf7437100a746d5df364ed17b9544"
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
    linux-x86_64) pinned="$SHA256_LINUX_X86_64" ;;
    linux-arm64) pinned="$SHA256_LINUX_ARM64" ;;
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

  tmp="$(mktemp -d "${TMPDIR:-/tmp}/ncode-install.XXXXXX")"
  # A signal runs the clean-up once through the EXIT trap; "exit" keeps the script from going on.
  trap 'rm -rf -- "$tmp" "$share.new"; rm -f -- "$bin/ncode.new" "$bin/swarmcode.new"' EXIT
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
  if [ "${target%%-*}" = darwin ]; then
    xattr -dr com.apple.quarantine "$share" 2>/dev/null || true
  fi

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

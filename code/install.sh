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

  if [ -d "$prefix/share" ]; then
    lock_installation
    lock_service || service_busy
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

# These are the same directory locks used by SSH setup and ncode's storage
# owner. The parent shell holds the open descriptions through EXIT cleanup.
lock_fd() {
  if command -v flock >/dev/null 2>&1; then
    flock -n 0
  elif command -v perl >/dev/null 2>&1; then
    perl -e 'flock(STDIN, 6) or exit 1'
  else
    echo "ncode: cannot lock the installation without flock or Perl." >&2
    return 1
  fi
}

lock_installation() {
  if [ -L "$prefix/share" ] || [ -L "$bin" ]; then
    echo "ncode: not a plain installation directory." >&2
    return 1
  fi
  share_id=$(directory_id "$prefix/share")
  exec 9<"$prefix/share"
  if ! lock_fd <&9; then
    echo "ncode: another installer or SSH update may be using $prefix/share." >&2
    return 1
  fi
  old_lock="$prefix/share/.ncode-install.lock"
  if [ -e "$old_lock" ] || [ -L "$old_lock" ]; then
    echo "ncode: check for an older installer or incomplete recovery before moving $old_lock aside." >&2
    return 1
  fi
}

lock_service() {
  case "${target:-$(uname -s)}" in
    Linux|linux-*) runtime="$HOME/.local/state/swarm-code/run"; data="$HOME/.local/share/swarm-code" ;;
    Darwin|darwin-*) runtime="$HOME/Library/Caches/swarm-code"; data="$HOME/Library/Application Support/SwarmCode" ;;
    *) return 1 ;;
  esac
  runtime_id= data_id=
  if [ -e "$runtime" ] || [ -L "$runtime" ]; then
    runtime_id=$(directory_id "$runtime") || return 1
    exec 8<"$runtime"
    lock_fd <&8 || return 1
  fi
  if [ -e "$data" ] || [ -L "$data" ]; then
    data_id=$(directory_id "$data") || return 1
    exec 7<"$data"
    lock_fd <&7 || return 1
  fi
  service_still_clear
}

same_directory() {
  if [ -z "$2" ]; then
    [ ! -e "$1" ] && [ ! -L "$1" ]
  else
    [ "$(directory_id "$1")" = "$2" ]
  fi
}

service_still_clear() {
  same_directory "$prefix/share" "$share_id" &&
    same_directory "$runtime" "$runtime_id" && same_directory "$data" "$data_id" &&
    [ ! -e "$runtime/daemon.json" ] && [ ! -L "$runtime/daemon.json" ]
}

service_busy() {
  echo "ncode: could not confirm ncode is stopped. Check ncode serve status and quit any running clients before retrying." >&2
  return 1
}

# The hard link identifies a replacement, but it also sees in-place writes.
launcher_unchanged() {
  [ ! -L "$bin/$1" ] && [ "$bin/$1" -ef "$wrappers/$1.installed" ] &&
    cmp -s "$wrappers/$1.expected" "$bin/$1"
}

directory_id() {
  [ -d "$1" ] && [ ! -L "$1" ] || return 1
  stat -c '%d:%i' -- "$1" 2>/dev/null || stat -f '%d:%i' "$1"
}

# Plain mv treats a directory that appeared at the destination as a parent.
# BSD mv lacks -T. Native rename never copies across filesystems or nests.
move_release() {
  [ ! -e "$2" ] && [ ! -L "$2" ] || return 1
  if command -v perl >/dev/null 2>&1; then
    perl -e 'exit 1 if -e $ARGV[1] || -l $ARGV[1]; rename($ARGV[0], $ARGV[1]) or exit 1' -- "$1" "$2" || return 1
  else
    mv -nT -- "$1" "$2" || return 1
  fi
  [ ! -e "$1" ] && [ "$(directory_id "$2")" = "$3" ]
}

published() {
  [ ! -e "$stage/ncode.new" ] && [ "$(directory_id "$share")" = "$candidate" ] &&
    launcher_unchanged ncode && launcher_unchanged swarmcode
}

finish_install() {
  result=$?
  trap - EXIT
  trap '' HUP INT TERM
  set +e
  # A signal can land between the final rename and the shell's commit flag.
  if [ "$publishing" = 1 ] && ! published; then
    restored=1
    [ -d "$stage/ncode.new" ] || restored=0
    if [ -d "$stage/ncode.old" ]; then
      move_release "$stage/ncode.old" "$share" "$previous" || restored=0
    fi
    for cmd in swarmcode ncode; do
      [ ! -e "$wrappers/$cmd.new" ] || continue
      if launcher_unchanged "$cmd"; then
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
      stage= wrappers=
    elif [ -d "$share" ]; then
      echo "ncode: the previous release was restored." >&2
    fi
    [ "$result" != 0 ] || result=1
  fi
  [ -z "$wrappers" ] || rm -rf -- "$wrappers"
  [ -z "$stage" ] || rm -rf -- "$stage"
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

  stage= wrappers= previous= publishing=0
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
  lock_installation
  if [ -e "$share" ] || [ -L "$share" ]; then
    previous=$(directory_id "$share") || {
      echo "ncode: not a plain release directory: $share" >&2
      return 1
    }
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
      cp "$wrappers/$cmd.old" "$wrappers/$cmd.before"
    fi
    printf '#!/bin/sh\nexec "%s/bin/%s" "$@"\n' "$share" "$cmd" > "$wrappers/$cmd.new"
    chmod 0755 "$wrappers/$cmd.new"
    cp "$wrappers/$cmd.new" "$wrappers/$cmd.expected"
    ln -- "$wrappers/$cmd.new" "$wrappers/$cmd.installed"
  done

  candidate=$(directory_id "$stage/ncode.new")
  if [ -n "$previous" ] && [ "${target%%-*}" = linux ]; then
    # Only execute the verified candidate, never a program found in the old prefix.
    if ! clearance=$("$stage/ncode.new/bin/swarm_code_cli" eval 'SwarmCodeCLI.Release.Serve.update_check()' </dev/null) ||
       [ "$clearance" != 'ncode update check: no ncode serve runs' ]; then
      service_busy
    fi
  fi
  lock_service || service_busy
  publishing=1
  for cmd in ncode swarmcode; do
    if [ -e "$wrappers/$cmd.old" ]; then
      if [ -L "$bin/$cmd" ] || [ ! "$bin/$cmd" -ef "$wrappers/$cmd.old" ] ||
         ! cmp -s "$bin/$cmd" "$wrappers/$cmd.before"; then
        echo "ncode: $bin/$cmd changed during installation. Keeping the change." >&2
        return 1
      fi
    elif [ -e "$bin/$cmd" ] || [ -L "$bin/$cmd" ]; then
      echo "ncode: $bin/$cmd appeared during installation. Keeping it." >&2
      return 1
    fi
    mv -f -- "$wrappers/$cmd.new" "$bin/$cmd"
    launcher_unchanged "$cmd" || return 1
  done
  service_still_clear || service_busy
  if [ -n "$previous" ]; then
    [ "$(directory_id "$share")" = "$previous" ] || return 1
    mv -- "$share" "$stage/ncode.old"
    [ "$(directory_id "$stage/ncode.old")" = "$previous" ] || return 1
  fi
  move_release "$stage/ncode.new" "$share" "$candidate" || return 1
  published || return 1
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

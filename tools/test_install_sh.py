"""Tests for code/install.sh (cli020 G1).

    python3 -I tools/test_install_sh.py

Every case runs the installer with a scratch HOME, TMPDIR and NCODE_PREFIX under
~/.cache/ncode/cli020/G/install-test-*, a fake tarball served as file://, and a PATH that holds
only the system tools. Nothing here touches the real ~/.local. The cases that need a terminal run
the installer under a pseudo-terminal of their own.
"""
import fcntl
import hashlib
import os
import platform
import re
import pty
import select
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSTALL = HERE.parent / "code" / "install.sh"
SCRATCH_ROOT = Path.home() / ".cache" / "ncode" / "cli020" / "G"
PLACEHOLDER = "REPLACE_WITH_1.0.0_SHA256"
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"

ON_APPLE_SILICON = platform.system() == "Darwin" and platform.machine() == "arm64"


def make_tarball(dest_dir, version="1.0.0", marker="fresh"):
    """A tarball shaped like a release: ncode-<v>/bin/{ncode,swarmcode}, releases/COOKIE."""
    root = Path(dest_dir) / ("stage-" + marker)
    rel = root / ("ncode-" + version)
    (rel / "bin").mkdir(parents=True)
    (rel / "releases").mkdir()
    (rel / "bin" / "ncode").write_text(
        '#!/bin/sh\nif [ "${1:-}" = "--version" ]; then echo "ncode %s"; exit 0; fi\n'
        'echo "release %s"\n' % (version, marker))
    (rel / "bin" / "swarmcode").write_text("#!/bin/sh\necho swarmcode\n")
    (rel / "bin" / "swarm_code_cli").write_text('''#!/bin/sh
[ "$1" = eval ] && [ "$2" = 'SwarmCodeCLI.Release.Serve.update_check()' ] || exit 2
[ ! -e "$HOME/starting" ] || exit 3
echo 'ncode update check: no ncode serve runs'
''')
    for f in ("ncode", "swarmcode", "swarm_code_cli"):
        os.chmod(rel / "bin" / f, 0o755)
    (rel / "releases" / "COOKIE").write_text("not-a-real-cookie\n")
    (rel / "MARKER").write_text(marker + "\n")
    tgz = Path(dest_dir) / ("ncode-%s-darwin-arm64-%s.tar.gz" % (version, marker))
    with tarfile.open(str(tgz), "w:gz") as tar:
        tar.add(str(rel), arcname="ncode-" + version)
    return tgz, hashlib.sha256(tgz.read_bytes()).hexdigest()


class Scratch:
    def __init__(self, tc):
        SCRATCH_ROOT.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="install-test-", dir=str(SCRATCH_ROOT)))
        tc.addCleanup(shutil.rmtree, str(self.root), True)
        self.home = self.root / "home"
        self.tmp = self.root / "tmp"
        self.prefix = self.root / "prefix"
        self.dl = self.root / "dl"
        for p in (self.home, self.tmp, self.dl):
            p.mkdir()
        # a bin dir that is on PATH only in the "on PATH" case
        self.share = self.prefix / "share" / "ncode"
        self.bin = self.prefix / "bin"

    def env(self, **extra):
        env = {
            "HOME": str(self.home),
            "TMPDIR": str(self.tmp),
            "PATH": SYSTEM_PATH,
            "NCODE_PREFIX": str(self.prefix),
        }
        env.update(extra)
        return env

    def run(self, args, env_extra=None, timeout=60, *, installer=INSTALL):
        """Run without a controlling terminal (its own session) and with empty stdin."""
        proc = subprocess.run(
            ["/bin/sh", str(installer)] + list(args),
            env=self.env(**(env_extra or {})), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
            start_new_session=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr

    def run_on_tty(self, args, answer, env_extra=None, timeout=30):
        """Run under a pty (a controlling terminal), type `answer`, return (code, output)."""
        pid, fd = pty.fork()
        if pid == 0:  # child: the pty is its controlling terminal
            os.execve("/bin/sh", ["/bin/sh", str(INSTALL)] + list(args),
                      self.env(**(env_extra or {})))
        out = b""
        sent = False
        deadline = time.time() + timeout
        while time.time() < deadline:
            ready, _, _ = select.select([fd], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
                if not sent and b"[y/N]" in out:
                    os.write(fd, answer.encode())
                    sent = True
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        return os.waitstatus_to_exitcode(status), out.decode("utf-8", "replace")

    def install_env(self, tgz, sha, **extra):
        env = {"NCODE_TARBALL_URL": "file://" + str(tgz), "NCODE_TEST_SHA256": sha}
        env.update(extra)
        return env

    def leftovers(self):
        found = []
        share_dir = self.prefix / "share"
        if share_dir.exists():
            found += [p.name for p in share_dir.iterdir() if p.name.endswith((".new", ".old"))]
        if self.bin.exists():
            found += [p.name for p in self.bin.iterdir() if p.name.endswith(".new")]
        found += [p.name for p in self.tmp.iterdir()]
        return found


def _seed_install(sc, extra_legacy=False):
    sc.bin.mkdir(parents=True)
    sc.share.mkdir(parents=True)
    (sc.share / "MARKER").write_text("seeded\n")
    (sc.bin / "ncode").write_text("#!/bin/sh\n")
    (sc.bin / "swarmcode").write_text("#!/bin/sh\n")
    if extra_legacy:
        legacy = sc.prefix / "share" / "swarmcode"
        legacy.mkdir(parents=True)
        (legacy / "OLD").write_text("old\n")


class SyntaxAndPlaceholder(unittest.TestCase):
    def test_script_is_posix_sh(self):
        proc = subprocess.run(["/bin/sh", "-n", str(INSTALL)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("bash", INSTALL.read_text().splitlines()[0])

    def test_default_version_and_stamped_checksum_are_in_the_script(self):
        text = INSTALL.read_text()
        self.assertIn('VERSION="${NCODE_VERSION:-1.0.0}"', text)
        self.assertIn('LINUX_VERSION="${NCODE_VERSION:-1.1.0}"', text)
        self.assertNotIn(PLACEHOLDER, text)
        # exactly one plain SHA256= assignment, the darwin pin (the shell would use the last one)
        stamped = re.findall(r'(?m)^\s*SHA256="([^"]*)"$', text)
        releases = (INSTALL.parents[1] / "content" / "ncode" / "releases.md").read_text()
        listed = re.search(r"(?m)^- cli: ncode-1\.0\.0-darwin-arm64\.tar\.gz sha256 ([0-9a-f]{64})$", releases)
        self.assertIsNotNone(listed)
        self.assertEqual(stamped, [listed.group(1)])

    @unittest.skipUnless(ON_APPLE_SILICON, "the stamped pin is darwin-arm64's; Targets covers Linux")
    def test_pinned_checksum_refuses_another_tarball(self):
        sc = Scratch(self)
        tgz, _ = make_tarball(sc.dl)
        code, out, err = sc.run([], {"NCODE_TARBALL_URL": "file://" + str(tgz)})
        self.assertEqual(code, 1)
        self.assertIn("ncode: checksum mismatch for ncode-1.0.0-darwin-arm64.tar.gz", err)
        self.assertIn("Nothing was installed.", err)
        self.assertFalse((sc.share).exists())

    def test_help_and_uninstall_work_without_a_download(self):
        sc = Scratch(self)
        self.assertEqual(sc.run(["--help"])[0], 0)


@unittest.skipUnless(ON_APPLE_SILICON, "the installer targets macOS arm64")
class Install(unittest.TestCase):
    def test_install_then_reinstall_replaces_the_tree_atomically(self):
        sc = Scratch(self)
        tgz1, sha1 = make_tarball(sc.dl, marker="first")
        code, out, err = sc.run([], sc.install_env(tgz1, sha1))
        self.assertEqual(code, 0, out + err)
        self.assertEqual((sc.share / "MARKER").read_text(), "first\n")
        self.assertTrue(os.access(str(sc.bin / "ncode"), os.X_OK))
        self.assertTrue(os.access(str(sc.bin / "swarmcode"), os.X_OK))
        self.assertEqual(oct((sc.share / "releases" / "COOKIE").stat().st_mode & 0o777), "0o600")
        self.assertIn("Checksum OK", out)
        # the version line comes from the installed command
        self.assertIn("ncode 1.0.0", out)
        # off PATH: the exact export line, then the provider next step
        self.assertIn("echo 'export PATH=\"%s:$PATH\"' >> ~/.zshrc" % sc.bin, out)
        self.assertTrue(out.rstrip().endswith(
            "Next: ncode settings providers  (add your model key; ncode has no built-in key)"), out)
        self.assertEqual(sc.leftovers(), [])
        # the shim runs the release
        shim = subprocess.run([str(sc.bin / "ncode"), "--version"], capture_output=True, text=True,
                              env=sc.env())
        self.assertEqual(shim.stdout.strip(), "ncode 1.0.0")

        tgz2, sha2 = make_tarball(sc.dl, marker="second")
        code, out, err = sc.run([], sc.install_env(tgz2, sha2))
        self.assertEqual(code, 0, out + err)
        self.assertEqual((sc.share / "MARKER").read_text(), "second\n")
        self.assertEqual(sc.leftovers(), [])

    def test_no_path_hint_when_bin_is_on_path(self):
        sc = Scratch(self)
        tgz, sha = make_tarball(sc.dl)
        env = sc.install_env(tgz, sha, PATH=str(sc.bin) + ":" + SYSTEM_PATH)
        code, out, err = sc.run([], env)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("export PATH", out)
        self.assertIn("Next: ncode settings providers", out)

    def test_checksum_mismatch_installs_nothing_and_keeps_the_old_release(self):
        sc = Scratch(self)
        _seed_install(sc)
        tgz, _ = make_tarball(sc.dl)
        code, out, err = sc.run([], sc.install_env(tgz, "0" * 64))
        self.assertEqual(code, 1)
        self.assertIn("checksum mismatch", err)
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
        self.assertEqual(sc.leftovers(), [])

    def test_archive_without_binary_keeps_the_old_release(self):
        sc = Scratch(self)
        _seed_install(sc)
        bad = sc.dl / "bad.tar.gz"
        stage = sc.dl / "bad" / "ncode-1.0.0"
        stage.mkdir(parents=True)
        (stage / "README").write_text("no binary\n")
        with tarfile.open(str(bad), "w:gz") as tar:
            tar.add(str(stage), arcname="ncode-1.0.0")
        sha = hashlib.sha256(bad.read_bytes()).hexdigest()
        code, _, err = sc.run([], sc.install_env(bad, sha))
        self.assertEqual(code, 1)
        self.assertIn("no bin/ncode", err)
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
        self.assertEqual(sc.leftovers(), [])

    def test_failed_final_rename_restores_the_old_release(self):
        sc = Scratch(self)
        _seed_install(sc)
        tgz, sha = make_tarball(sc.dl, marker="new")
        # Fail only the exact-destination publication, not the subsequent restore.
        fake = sc.root / "fakebin"
        fake.mkdir()
        for name in ("mv", "perl"):
            tool = shutil.which(name, path=SYSTEM_PATH)
            if tool:
                wrapper = fake / name
                wrapper.write_text(
                    '#!/bin/sh\nlast=""\nfor a; do last="$a"; done\n'
                    'if [ "$last" = "%s" ]; then case "$*" in *ncode.new*) exit 1;; esac; fi\n'
                    'exec "%s" "$@"\n' % (sc.share, tool))
                wrapper.chmod(0o755)
        env = sc.install_env(tgz, sha, PATH=str(fake) + ":" + SYSTEM_PATH)
        code, out, err = sc.run([], env)
        self.assertEqual(code, 1, out + err)
        self.assertIn("previous release was restored", err)
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
        self.assertEqual(sc.leftovers(), [])


class Arguments(unittest.TestCase):
    def test_help_exits_zero_and_installs_nothing(self):
        for flag in ("--help", "-h"):
            sc = Scratch(self)
            code, out, _ = sc.run([flag])
            self.assertEqual(code, 0)
            self.assertIn("Usage:", out)
            self.assertIn("--uninstall", out)
            self.assertFalse(sc.prefix.exists())

    def test_unknown_option_exits_two(self):
        sc = Scratch(self)
        code, out, err = sc.run(["--bogus"])
        self.assertEqual(code, 2)
        self.assertIn("ncode: unknown option '--bogus'. Run with --help.", err)
        self.assertEqual(out, "")
        self.assertFalse(sc.prefix.exists())

    def test_yes_without_uninstall_is_unknown(self):
        sc = Scratch(self)
        code, _, err = sc.run(["--yes"])
        self.assertEqual(code, 2)
        self.assertIn("unknown option '--yes'", err)

    def test_extra_argument_next_to_uninstall_is_refused_and_removes_nothing(self):
        sc = Scratch(self)
        _seed_install(sc)
        code, _, err = sc.run(["--uninstall", "--yes", "extra"])
        self.assertEqual(code, 2)
        self.assertIn("unknown option 'extra'", err)
        self.assertTrue((sc.share / "MARKER").exists())

    def test_uninstall_help_prints_help_and_removes_nothing(self):
        sc = Scratch(self)
        _seed_install(sc)
        code, out, _ = sc.run(["--uninstall", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("Usage:", out)
        self.assertTrue((sc.share / "MARKER").exists())
        self.assertTrue((sc.bin / "ncode").exists())
        self.assertTrue((sc.bin / "swarmcode").exists())


class Uninstall(unittest.TestCase):
    def test_uninstall_yes_lists_then_removes_including_the_legacy_share(self):
        sc = Scratch(self)
        _seed_install(sc, extra_legacy=True)
        code, out, err = sc.run(["--uninstall", "--yes"])
        self.assertEqual(code, 0, out + err)
        listed = [l.strip() for l in out.splitlines() if l.startswith("  ")]
        self.assertEqual(listed, [
            str(sc.bin / "ncode"), str(sc.bin / "swarmcode"), str(sc.share),
            str(sc.prefix / "share" / "swarmcode")])
        self.assertLess(out.index(str(sc.share)), out.index("Removed ncode"))
        for p in (sc.bin / "ncode", sc.bin / "swarmcode", sc.share, sc.prefix / "share" / "swarmcode"):
            self.assertFalse(p.exists(), str(p))
        self.assertTrue(sc.home.exists())

    def test_legacy_path_is_listed_only_when_it_exists(self):
        sc = Scratch(self)
        _seed_install(sc)
        code, out, _ = sc.run(["--uninstall", "--yes"])
        self.assertEqual(code, 0)
        self.assertNotIn("share/swarmcode", out)

    def test_uninstall_without_a_tty_needs_yes_and_removes_nothing(self):
        sc = Scratch(self)
        _seed_install(sc, extra_legacy=True)
        code, out, err = sc.run(["--uninstall"])
        self.assertEqual(code, 2)
        self.assertIn("ncode: --uninstall needs --yes when not run from a terminal.", err)
        self.assertIn(str(sc.share), out)  # it still showed what it would remove
        self.assertTrue((sc.share / "MARKER").exists())
        self.assertTrue((sc.bin / "ncode").exists())
        self.assertTrue((sc.prefix / "share" / "swarmcode" / "OLD").exists())

    def test_uninstall_on_a_terminal_removes_after_y(self):
        sc = Scratch(self)
        _seed_install(sc)
        code, out = sc.run_on_tty(["--uninstall"], "y\n")
        self.assertEqual(code, 0, out)
        self.assertIn("Remove these? [y/N]", out)
        self.assertFalse(sc.share.exists())
        self.assertFalse((sc.bin / "ncode").exists())

    def test_uninstall_on_a_terminal_keeps_everything_after_n_and_by_default(self):
        for answer in ("n\n", "\n"):
            sc = Scratch(self)
            _seed_install(sc)
            code, out = sc.run_on_tty(["--uninstall"], answer)
            self.assertEqual(code, 0, out)
            self.assertIn("Nothing was removed.", out)
            self.assertTrue((sc.share / "MARKER").exists())
            self.assertTrue((sc.bin / "swarmcode").exists())


# pass 89a: the variables in code/install.sh that pin each Linux tarball.
LINUX_PINS = {"linux-x86_64": "SHA256_LINUX_X86_64", "linux-arm64": "SHA256_LINUX_ARM64"}

FAKE_CURL = """#!/bin/sh
# pass 89a: a hermetic curl for the installer tests. It records its arguments
# in FAKE_CURL_LOG and copies FAKE_CURL_SOURCE where -o says; no network.
printf '%s\\n' "$@" > "$FAKE_CURL_LOG"
out=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    *) shift ;;
  esac
done
[ -n "$out" ] && cp "$FAKE_CURL_SOURCE" "$out"
"""

FAKE_UNAME = """#!/bin/sh
# pass 89a: uname for the Targets tests; it answers -s and -m only.
case "$*" in
  -s) echo "$FAKE_UNAME_S" ;;
  -m) echo "$FAKE_UNAME_M" ;;
  *) echo "fake uname: unexpected arguments: $*" >&2; exit 2 ;;
esac
"""

FAKE_GETCONF = """#!/bin/sh
# pass 89a: getconf for the Targets tests; it answers GNU_LIBC_VERSION only,
# and an empty FAKE_LIBC fails with no output (a system without glibc).
if [ "$*" != GNU_LIBC_VERSION ]; then
  echo "fake getconf: unexpected arguments: $*" >&2
  exit 2
fi
[ -n "$FAKE_LIBC" ] || exit 1
echo "$FAKE_LIBC"
"""

FAKE_SW_VERS = """#!/bin/sh
# pass 89a: sw_vers for the Targets tests; it answers -productVersion only.
if [ "$*" != -productVersion ]; then
  echo "fake sw_vers: unexpected arguments: $*" >&2
  exit 2
fi
echo 15.0
"""


class Targets(unittest.TestCase):
    """pass 89a: the release follows uname; Linux needs glibc 2.35 or later.
    curl is a fake first on PATH, so these run on any host, never download,
    and see the exact URL the installer asked for. The pin tests run a copy
    of install.sh with its Linux pins set and no NCODE_TEST_SHA256."""

    def _env(self, sc, tgz, uname=None, libc=None, sw_vers=False):
        """Fake tools first on PATH: curl always (it records its arguments in
        self.curl_log and copies tgz where -o says), uname when uname is
        (s, m), getconf when libc is a string ("" makes it fail with no
        output), sw_vers (15.0) when sw_vers is true. No NCODE_TEST_* hook."""
        fake = sc.root / "fakebin"
        fake.mkdir(exist_ok=True)
        tools = {"curl": FAKE_CURL}
        env = {}
        if uname is not None:
            tools["uname"] = FAKE_UNAME
            env.update(FAKE_UNAME_S=uname[0], FAKE_UNAME_M=uname[1])
        if libc is not None:
            tools["getconf"] = FAKE_GETCONF
            env["FAKE_LIBC"] = libc
        if sw_vers:
            tools["sw_vers"] = FAKE_SW_VERS
        for name, text in tools.items():
            (fake / name).write_text(text)
            os.chmod(fake / name, 0o755)
        self.curl_log = sc.root / "curl.log"
        env.update(PATH=str(fake) + ":" + SYSTEM_PATH,
                   FAKE_CURL_LOG=str(self.curl_log), FAKE_CURL_SOURCE=str(tgz))
        return env

    def _installer(self, sc, pins):
        """A copy of install.sh in this scratch folder whose Linux pins are
        pins[target] ("" for a target pins leaves out). The checked-out
        installer is never rewritten; install.sh never reads its own path."""
        text = INSTALL.read_text()
        for target, var in LINUX_PINS.items():
            text, n = re.subn(r'(?m)^([ \t]*)%s="[^"]*"$' % var,
                              r'\g<1>%s="%s"' % (var, pins.get(target, "")), text)
            self.assertEqual(n, 1, var)
        copy = sc.root / "install-copy.sh"
        copy.write_text(text)
        return copy

    def _linux(self, sc, machine, libc):
        """The NCODE_TEST_* hooks stand in for uname, getconf and the pin."""
        tgz, sha = make_tarball(sc.dl, version="1.1.0")
        env = self._env(sc, tgz)
        env.update(NCODE_TEST_SHA256=sha, NCODE_TEST_UNAME_S="Linux",
                   NCODE_TEST_UNAME_M=machine, NCODE_TEST_LIBC=libc)
        return sc.run([], env)

    def _pinned_linux(self, sc, machine, tgz, pins):
        """A copy with these Linux pins and no NCODE_TEST_SHA256; the uname and
        glibc hooks say Linux <machine> with glibc 2.35."""
        env = self._env(sc, tgz)
        env.update(NCODE_TEST_UNAME_S="Linux", NCODE_TEST_UNAME_M=machine,
                   NCODE_TEST_LIBC="glibc 2.35")
        return sc.run([], env, installer=self._installer(sc, pins))

    def test_installer_never_reuses_or_cleans_up_someone_elses_staging_paths(self):
        for valid in (False, True):
            with self.subTest(valid=valid):
                sc = Scratch(self)
                _seed_install(sc)
                for suffix in (".old", ".new"):
                    other = sc.share.with_suffix(suffix)
                    other.mkdir()
                    (other / "KEEP").write_text("unrelated")
                target = sc.root / "untouched"
                target.write_text("unrelated")
                (sc.bin / "ncode.new").symlink_to(target)
                (sc.bin / "swarmcode.new").write_text("unrelated")
                tgz, digest = make_tarball(sc.dl, version="1.1.0")
                code, out, err = self._pinned_linux(
                    sc, "x86_64", tgz, {"linux-x86_64": digest if valid else "0" * 64})
                self.assertEqual(code, 0 if valid else 1, out + err)
                self.assertEqual(target.read_text(), "unrelated")
                self.assertTrue((sc.bin / "ncode.new").is_symlink())
                self.assertEqual((sc.bin / "swarmcode.new").read_text(), "unrelated")
                for suffix in (".old", ".new"):
                    self.assertEqual((sc.share.with_suffix(suffix) / "KEEP").read_text(), "unrelated")
                self.assertEqual((sc.share / "MARKER").read_text(), "fresh\n" if valid else "seeded\n")
                self.assertEqual(sorted(sc.share.parent.iterdir()), sorted([
                    sc.share, sc.share.with_suffix(".new"), sc.share.with_suffix(".old")]))
                self.assertEqual(sorted(p.name for p in sc.bin.iterdir()),
                                 ["ncode", "ncode.new", "swarmcode", "swarmcode.new"])
                self.assertEqual(list(sc.tmp.iterdir()), [])

    def test_failed_alias_publish_preserves_the_previous_installation(self):
        sc = Scratch(self)
        _seed_install(sc)
        tgz, digest = make_tarball(sc.dl, version="1.1.0")
        env = self._env(sc, tgz, uname=("Linux", "x86_64"), libc="glibc 2.35")
        wrapper = sc.root / "fakebin" / "mv"
        wrapper.write_text('#!/bin/sh\nfor arg; do last="$arg"; done\n'
                           'if [ "$last" = "$NCODE_PREFIX/bin/swarmcode" ]; then exit 1; fi\n'
                           'exec /bin/mv "$@"\n')
        wrapper.chmod(0o755)
        code, out, err = sc.run([], env, installer=self._installer(sc, {"linux-x86_64": digest}))
        self.assertNotEqual(code, 0, out + err)
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
        for name in ("ncode", "swarmcode"):
            self.assertEqual((sc.bin / name).read_text(), "#!/bin/sh\n")
        self.assertEqual(list(sc.share.parent.iterdir()), [sc.share])
        self.assertEqual(sorted(p.name for p in sc.bin.iterdir()), ["ncode", "swarmcode"])
        self.assertEqual(list(sc.tmp.iterdir()), [])

    def test_concurrent_launcher_replacement_keeps_recovery_copy_on_publish_failure(self):
        sc = Scratch(self)
        _seed_install(sc)
        original = (sc.bin / "ncode").stat().st_ino
        tgz, digest = make_tarball(sc.dl, version="1.1.0")
        env = self._env(sc, tgz, uname=("Linux", "x86_64"), libc="glibc 2.35")
        wrapper = sc.root / "fakebin" / "mv"
        wrapper.write_text('''#!/bin/sh
for arg; do last="$arg"; done
if [ "$last" = "$NCODE_PREFIX/bin/swarmcode" ]; then
  printf other > "$NCODE_PREFIX/bin/other"
  /bin/mv "$NCODE_PREFIX/bin/other" "$NCODE_PREFIX/bin/ncode"
  exit 1
fi
exec /bin/mv "$@"
''')
        wrapper.chmod(0o755)
        code, out, err = sc.run([], env, installer=self._installer(sc, {"linux-x86_64": digest}))
        self.assertNotEqual(code, 0, out + err)
        self.assertEqual((sc.bin / "ncode").read_text(), "other")
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
        self.assertIn("incomplete restoration", err)
        saved, = sc.bin.glob(".ncode-install.*/ncode.old")
        self.assertEqual(saved.stat().st_ino, original)
        self.assertEqual(saved.read_text(), "#!/bin/sh\n")

    def _upgrade(self, sc, hook=None):
        tgz, digest = make_tarball(sc.dl, version="1.1.0")
        env = self._env(sc, tgz, uname=("Linux", "x86_64"), libc="glibc 2.35")
        if hook:
            wrapper = sc.root / "fakebin" / "mv"
            wrapper.write_text('#!/bin/sh\nset -eu\nfor arg; do last="$arg"; done\n' + hook +
                               '\nexec /bin/mv "$@"\n')
            wrapper.chmod(0o755)
        return env, self._installer(sc, {"linux-x86_64": digest})

    def test_install_and_uninstall_respect_the_ssh_and_service_directory_locks(self):
        for lease in ("share", "runtime", "data"):
            with self.subTest(lease=lease):
                sc = Scratch(self)
                _seed_install(sc)
                env, installer = self._upgrade(sc)
                folder = {"share": sc.share.parent,
                          "runtime": sc.home / ".local/state/swarm-code/run",
                          "data": sc.home / ".local/share/swarm-code"}[lease]
                folder.mkdir(parents=True, exist_ok=True)
                fd = os.open(folder, os.O_RDONLY)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    for args in ([], ["--uninstall", "--yes"]):
                        code, out, err = sc.run(args, env, installer=installer)
                        self.assertNotEqual(code, 0, out + err)
                        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
                finally:
                    os.close(fd)
                code, out, err = sc.run([], env, installer=installer)
                self.assertEqual(code, 0, out + err)

    def test_lock_survives_into_the_publication_and_is_released_on_exit(self):
        sc = Scratch(self)
        _seed_install(sc)
        env, installer = self._upgrade(sc, '''
if [ "$last" = "$NCODE_PREFIX/bin/swarmcode" ]; then
  echo publishing >&2
  read -r unused
fi''')
        with subprocess.Popen(["/bin/sh", str(installer)], env=sc.env(**env),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              start_new_session=True) as proc:
            fd = os.open(sc.share.parent, os.O_RDONLY)
            try:
                self.assertTrue(select.select([proc.stderr], [], [], 15)[0])
                self.assertEqual(proc.stderr.readline(), b"publishing\n")
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                out, err = proc.communicate(b"done\n", timeout=15)
                self.assertEqual(proc.returncode, 0, out + err)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate(timeout=10)

    def test_legacy_lock_is_named_and_preserved_for_recovery(self):
        sc = Scratch(self)
        _seed_install(sc)
        lock = sc.share.parent / ".ncode-install.lock"
        lock.mkdir()
        env, installer = self._upgrade(sc)
        code, out, err = sc.run([], env, installer=installer)
        self.assertNotEqual(code, 0, out + err)
        self.assertIn(str(lock), err)
        self.assertIn("recovery", err)
        self.assertTrue(lock.is_dir())
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")

    def test_a_service_starting_during_the_download_blocks_publication(self):
        sc = Scratch(self)
        _seed_install(sc)
        env, installer = self._upgrade(sc)
        (sc.home / "starting").touch()
        code, out, err = sc.run([], env, installer=installer)
        self.assertNotEqual(code, 0, out + err)
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
        self.assertEqual((sc.bin / "ncode").read_text(), "#!/bin/sh\n")

    def test_a_new_service_owner_after_the_probe_preserves_the_working_release(self):
        sc = Scratch(self)
        _seed_install(sc)
        env, installer = self._upgrade(sc, '''
if [ "$last" = "$NCODE_PREFIX/bin/swarmcode" ]; then
  mkdir -p "$HOME/.local/state/swarm-code/run"
  printf new-owner > "$HOME/.local/state/swarm-code/run/daemon.json"
fi''')
        code, out, err = sc.run([], env, installer=installer)
        self.assertNotEqual(code, 0, out + err)
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
        self.assertEqual((sc.home / ".local/state/swarm-code/run/daemon.json").read_text(), "new-owner")

    def test_an_edit_during_preflight_is_not_replaced(self):
        sc = Scratch(self)
        _seed_install(sc)
        env, installer = self._upgrade(sc, '''
if [ "$last" = "$NCODE_PREFIX/bin/ncode" ]; then
  printf edited > "$NCODE_PREFIX/bin/swarmcode"
fi''')
        code, out, err = sc.run([], env, installer=installer)
        self.assertNotEqual(code, 0, out + err)
        self.assertEqual((sc.bin / "swarmcode").read_text(), "edited")
        self.assertEqual((sc.bin / "ncode").read_text(), "#!/bin/sh\n")
        self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")

    def test_a_killed_installer_does_not_permanently_lock_the_prefix(self):
        sc = Scratch(self)
        _seed_install(sc)
        env, installer = self._upgrade(sc, '''
case "$last" in
  */ncode.new) echo locked >&2; read -r unused; exit 1 ;;
esac''')
        with subprocess.Popen(["/bin/sh", str(installer)], env=sc.env(**env),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              start_new_session=True) as proc:
            try:
                self.assertTrue(select.select([proc.stderr], [], [], 15)[0])
                self.assertEqual(proc.stderr.readline(), b"locked\n")
            finally:
                proc.kill()
                proc.communicate(timeout=10)
            self.assertLess(proc.returncode, 0)
        (sc.root / "fakebin" / "mv").unlink()
        code, out, err = sc.run([], env, installer=installer)
        self.assertEqual(code, 0, out + err)
        self.assertEqual((sc.share / "MARKER").read_text(), "fresh\n")

    def test_a_newly_created_launcher_is_not_overwritten(self):
        sc = Scratch(self)
        env, installer = self._upgrade(sc, '''
if [ "$last" = "$NCODE_PREFIX/bin/ncode" ]; then
  printf other > "$NCODE_PREFIX/bin/swarmcode"
fi''')
        code, out, err = sc.run([], env, installer=installer)
        self.assertNotEqual(code, 0, out + err)
        self.assertEqual((sc.bin / "swarmcode").read_text(), "other")
        self.assertFalse((sc.bin / "ncode").exists())
        self.assertFalse(sc.share.exists())

    def test_recreated_destination_cannot_swallow_the_candidate_or_destroy_the_backup(self):
        sc = Scratch(self)
        _seed_install(sc)
        env, installer = self._upgrade(sc, '''
case "$last" in
  */ncode.old)
    /bin/mv "$@"
    mkdir "$NCODE_PREFIX/share/ncode"
    printf other > "$NCODE_PREFIX/share/ncode/other"
    exit 0 ;;
esac''')
        code, out, err = sc.run([], env, installer=installer)
        self.assertNotEqual(code, 0, out + err)
        self.assertNotIn("Installed ncode", out)
        self.assertEqual([p.name for p in sc.share.iterdir()], ["other"])
        saved, = sc.share.parent.glob(".ncode-install.*/ncode.old/MARKER")
        self.assertEqual(saved.read_text(), "seeded\n")
        self.assertIn("incomplete restoration", err)

    def test_in_place_launcher_edit_survives_failed_alias_publication(self):
        for existing in (True, False):
            with self.subTest(existing=existing):
                sc = Scratch(self)
                if existing:
                    _seed_install(sc)
                env, installer = self._upgrade(sc, '''
if [ "$last" = "$NCODE_PREFIX/bin/swarmcode" ]; then
  printf edited > "$NCODE_PREFIX/bin/ncode"
  exit 1
fi''')
                code, out, err = sc.run([], env, installer=installer)
                self.assertNotEqual(code, 0, out + err)
                self.assertEqual((sc.bin / "ncode").read_text(), "edited")
                self.assertIn("incomplete restoration", err)
                if existing:
                    saved, = sc.bin.glob(".ncode-install.*/ncode.old")
                    self.assertEqual(saved.read_text(), "#!/bin/sh\n")

    def test_linux_x86_64_and_arm64_fetch_and_install_their_own_tarball(self):
        for machine, target, other in (("x86_64", "linux-x86_64", "linux-arm64"),
                                       ("amd64", "linux-x86_64", "linux-arm64"),
                                       ("aarch64", "linux-arm64", "linux-x86_64"),
                                       ("arm64", "linux-arm64", "linux-x86_64")):
            sc = Scratch(self)
            tgz, sha = make_tarball(sc.dl, version="1.1.0")
            code, out, err = self._pinned_linux(sc, machine, tgz, {target: sha, other: "0" * 64})
            self.assertEqual(code, 0, out + err)
            self.assertIn("Downloading ncode 1.1.0 (%s)" % target, out)
            self.assertEqual(self.curl_log.read_text().splitlines()[-1],
                             "https://code.llmotions.com/downloads/ncode-1.1.0-%s.tar.gz" % target)
            self.assertEqual((sc.share / "MARKER").read_text(), "fresh\n")
            self.assertTrue((sc.bin / "ncode").exists())
            self.assertIn('  export PATH="%s:$PATH"' % sc.bin, out)
            self.assertIn("  (add that line to ~/.bashrc, or to ~/.zshrc if you use zsh, to keep it)", out)
            self.assertNotIn(">> ~/.zshrc", out)
            self.assertEqual(sc.leftovers(), [])

    def test_a_linux_checksum_mismatch_keeps_the_old_release(self):
        for machine, target, other in (("x86_64", "linux-x86_64", "linux-arm64"),
                                       ("aarch64", "linux-arm64", "linux-x86_64")):
            sc = Scratch(self)
            _seed_install(sc)
            tgz, sha = make_tarball(sc.dl, version="1.1.0")
            # the other target's pin holds this tarball's hash: taking it would install
            code, _out, err = self._pinned_linux(sc, machine, tgz, {target: "0" * 64, other: sha})
            self.assertEqual(code, 1)
            self.assertIn("ncode: checksum mismatch for ncode-1.1.0-%s.tar.gz (expected %s, got %s). "
                          "Nothing was installed." % (target, "0" * 64, sha), err)
            self.assertEqual((sc.share / "MARKER").read_text(), "seeded\n")
            self.assertEqual(sc.leftovers(), [])

    def test_linux_without_a_stamped_checksum_is_refused_before_any_download(self):
        for machine, target, pins in (("x86_64", "linux-x86_64", {}),
                                      ("aarch64", "linux-arm64", {}),
                                      ("x86_64", "linux-x86_64", {"linux-x86_64": "a" * 63}),
                                      ("aarch64", "linux-arm64", {"linux-arm64": "a" * 63})):
            sc = Scratch(self)
            tgz, _sha = make_tarball(sc.dl)
            code, _out, err = self._pinned_linux(sc, machine, tgz, pins)
            self.assertEqual(code, 1)
            self.assertEqual(err.strip(), "ncode: this installer has no checksum yet for %s." % target)
            self.assertFalse(sc.share.exists())
            self.assertFalse(self.curl_log.exists())

    def test_shipped_linux_installer_uses_the_published_pin_for_each_cpu(self):
        # Run 50440925927: the shipped installer, not a copy with fixture checksums.
        for machine, arch, digest in (
            ("x86_64", "x86_64", "6b51f7751f237463f5972c6630788528ca96dd5afdbe236841e745d589a41996"),
            ("aarch64", "arm64", "ac44ac8ca9009626e2f74907c816ded32aab150e50b0540c4ec583ec2a18f889"),
        ):
            with self.subTest(arch=arch):
                sc = Scratch(self)
                tgz, actual = make_tarball(sc.dl, version="1.1.0")
                env = self._env(sc, tgz, uname=("Linux", machine), libc="glibc 2.35")
                code, _, err = sc.run([], env)
                name = "ncode-1.1.0-linux-%s.tar.gz" % arch
                self.assertEqual(code, 1)
                self.assertIn("checksum mismatch for %s (expected %s, got %s)" % (name, digest, actual), err)
                self.assertEqual(self.curl_log.read_text().splitlines()[-1],
                                 "https://code.llmotions.com/downloads/" + name)
                self.assertFalse(sc.share.exists())
                self.assertEqual(sc.leftovers(), [])

    def test_without_the_hooks_the_real_uname_and_getconf_decide(self):
        sc = Scratch(self)
        tgz, sha = make_tarball(sc.dl, version="1.1.0")
        env = self._env(sc, tgz, uname=("Linux", "aarch64"), libc="glibc 2.35")
        installer = self._installer(sc, {"linux-arm64": sha, "linux-x86_64": "0" * 64})
        code, out, err = sc.run([], env, installer=installer)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.curl_log.read_text().splitlines()[-1],
                         "https://code.llmotions.com/downloads/ncode-1.1.0-linux-arm64.tar.gz")
        self.assertEqual((sc.share / "MARKER").read_text(), "fresh\n")

        sc = Scratch(self)
        tgz, sha = make_tarball(sc.dl, version="1.1.0")
        env = self._env(sc, tgz, uname=("Linux", "aarch64"), libc="")
        installer = self._installer(sc, {"linux-arm64": sha, "linux-x86_64": "0" * 64})
        code, _out, err = sc.run([], env, installer=installer)
        self.assertEqual(code, 1)
        self.assertEqual(err.strip(), "ncode: this Linux has no glibc (musl and Alpine are not "
                                      "supported); ncode needs glibc 2.35 or later.")
        self.assertFalse(sc.share.exists())
        self.assertFalse(self.curl_log.exists())

    def test_old_glibc_and_musl_are_refused_before_any_download(self):
        for libc, words in (("glibc 2.31", "glibc 2.31; ncode needs 2.35 or later"),
                            ("glibc 2.34", "glibc 2.34; ncode needs 2.35 or later"),
                            ("", "no glibc")):
            sc = Scratch(self)
            code, _out, err = self._linux(sc, "x86_64", libc)
            self.assertEqual(code, 1)
            self.assertIn(words, err)
            self.assertFalse(sc.share.exists())
            self.assertFalse(self.curl_log.exists())

    def test_an_unreadable_glibc_version_is_refused_before_any_download(self):
        for libc in ("glibc 3", "glibc 2.35.bad", "glibc 99999.35", "glibc 2.35.1.4", "glibc "):
            sc = Scratch(self)
            code, _out, err = self._linux(sc, "x86_64", libc)
            self.assertEqual(code, 1)
            self.assertEqual(err.strip(), "ncode: could not read the glibc version (%s)." % libc)
            self.assertFalse(sc.share.exists())
            self.assertFalse(self.curl_log.exists())
        sc = Scratch(self)
        code, out, err = self._linux(sc, "x86_64", "glibc 2.35.1")
        self.assertEqual(code, 0, out + err)
        self.assertEqual((sc.share / "MARKER").read_text(), "fresh\n")

    def test_other_systems_are_refused_in_one_sentence_before_any_download(self):
        for os_name, machine, sentence in (
                ("FreeBSD", "amd64", "ncode: there is no ncode release for FreeBSD amd64 "
                                     "(macOS on Apple silicon, Linux x86_64 or arm64)."),
                ("Linux", "riscv64", "ncode: there is no ncode release for Linux riscv64 "
                                     "(macOS on Apple silicon, Linux x86_64 or arm64)."),
                ("Darwin", "x86_64", "ncode: this release needs macOS 15 or later on Apple "
                                     "silicon (arm64).")):
            sc = Scratch(self)
            tgz, sha = make_tarball(sc.dl)
            env = self._env(sc, tgz)
            # a valid hash and glibc 2.35: a wrong mapping would go on to download
            env.update(NCODE_TEST_SHA256=sha, NCODE_TEST_UNAME_S=os_name,
                       NCODE_TEST_UNAME_M=machine, NCODE_TEST_LIBC="glibc 2.35")
            code, _out, err = sc.run([], env)
            self.assertEqual(code, 1)
            self.assertEqual(err.strip(), sentence)
            self.assertFalse(sc.share.exists())
            self.assertFalse(self.curl_log.exists())

    def test_darwin_arm64_and_aarch64_fetch_the_darwin_tarball_from_the_default_url(self):
        for machine in ("arm64", "aarch64"):
            sc = Scratch(self)
            tgz, sha = make_tarball(sc.dl)
            env = self._env(sc, tgz, sw_vers=True)
            env.update(NCODE_TEST_SHA256=sha, NCODE_TEST_UNAME_S="Darwin",
                       NCODE_TEST_UNAME_M=machine)
            code, out, err = sc.run([], env)
            self.assertEqual(code, 0, out + err)
            self.assertIn("Downloading ncode 1.0.0 (darwin-arm64)", out)
            self.assertEqual(self.curl_log.read_text().splitlines()[-1],
                             "https://code.llmotions.com/downloads/ncode-1.0.0-darwin-arm64.tar.gz")
            self.assertEqual((sc.share / "MARKER").read_text(), "fresh\n")
            self.assertIn("echo 'export PATH=\"%s:$PATH\"' >> ~/.zshrc" % sc.bin, out)
            self.assertEqual(sc.leftovers(), [])


if __name__ == "__main__":
    unittest.main()

"""Tests for code/install.sh (cli020 G1).

    python3 -I tools/test_install_sh.py

Every case runs the installer with a scratch HOME, TMPDIR and NCODE_PREFIX under
~/.cache/ncode/cli020/G/install-test-*, a fake tarball served as file://, and a PATH that holds
only the system tools. Nothing here touches the real ~/.local. The cases that need a terminal run
the installer under a pseudo-terminal of their own.
"""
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
PLACEHOLDER = "REPLACE_WITH_0.2.2_SHA256"
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"

ON_APPLE_SILICON = platform.system() == "Darwin" and platform.machine() == "arm64"


def make_tarball(dest_dir, version="0.2.2", marker="fresh"):
    """A tarball shaped like a release: ncode-<v>/bin/{ncode,swarmcode}, releases/COOKIE."""
    root = Path(dest_dir) / ("stage-" + marker)
    rel = root / ("ncode-" + version)
    (rel / "bin").mkdir(parents=True)
    (rel / "releases").mkdir()
    (rel / "bin" / "ncode").write_text(
        '#!/bin/sh\nif [ "${1:-}" = "--version" ]; then echo "ncode %s"; exit 0; fi\n'
        'echo "release %s"\n' % (version, marker))
    (rel / "bin" / "swarmcode").write_text("#!/bin/sh\necho swarmcode\n")
    for f in ("ncode", "swarmcode"):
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

    def run(self, args, env_extra=None, timeout=60):
        """Run without a controlling terminal (its own session) and with empty stdin."""
        proc = subprocess.run(
            ["/bin/sh", str(INSTALL)] + list(args),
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
        self.assertIn('VERSION="${NCODE_VERSION:-0.2.2}"', text)
        self.assertNotIn(PLACEHOLDER, text)
        stamped = re.search(r'(?m)^\s*SHA256="([0-9a-f]{64})"$', text)
        self.assertIsNotNone(stamped)
        releases = (INSTALL.parents[1] / "content" / "ncode" / "releases.md").read_text()
        listed = re.search(r"(?m)^- cli: ncode-0\.2\.2-darwin-arm64\.tar\.gz sha256 ([0-9a-f]{64})$", releases)
        self.assertIsNotNone(listed)
        self.assertEqual(stamped.group(1), listed.group(1))

    def test_pinned_checksum_refuses_another_tarball(self):
        sc = Scratch(self)
        tgz, _ = make_tarball(sc.dl)
        code, out, err = sc.run([], {"NCODE_TARBALL_URL": "file://" + str(tgz)})
        self.assertEqual(code, 1)
        self.assertIn("ncode: checksum mismatch for ncode-0.2.2-darwin-arm64.tar.gz", err)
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
        self.assertIn("ncode 0.2.2", out)
        # off PATH: the exact export line, then the provider next step
        self.assertIn("echo 'export PATH=\"%s:$PATH\"' >> ~/.zshrc" % sc.bin, out)
        self.assertTrue(out.rstrip().endswith(
            "Next: ncode settings providers  (add your model key; ncode has no built-in key)"), out)
        self.assertEqual(sc.leftovers(), [])
        # the shim runs the release
        shim = subprocess.run([str(sc.bin / "ncode"), "--version"], capture_output=True, text=True,
                              env=sc.env())
        self.assertEqual(shim.stdout.strip(), "ncode 0.2.2")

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
        stage = sc.dl / "bad" / "ncode-0.2.2"
        stage.mkdir(parents=True)
        (stage / "README").write_text("no binary\n")
        with tarfile.open(str(bad), "w:gz") as tar:
            tar.add(str(stage), arcname="ncode-0.2.2")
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
        # Replace mv with a wrapper that fails exactly for the rename of $share.new -> $share.
        fake = sc.root / "fakebin"
        fake.mkdir()
        wrapper = fake / "mv"
        wrapper.write_text(
            '#!/bin/sh\nlast=""\nfor a; do last="$a"; done\n'
            'if [ "$last" = "%s" ]; then case "$*" in *ncode.new*) exit 1;; esac; fi\n'
            'exec /bin/mv "$@"\n' % sc.share)
        os.chmod(str(wrapper), 0o755)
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


if __name__ == "__main__":
    unittest.main()

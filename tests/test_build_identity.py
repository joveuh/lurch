"""Which app ID and signature a build gets. Nothing is compiled: the scripts run in a scratch repository, with
stand-ins for the Mac's build tools and keychain tool first on the PATH."""
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))
from scratch_home import SCRATCH_HOME  # noqa: E402
import lurch as tv  # noqa: E402

BASH = "/bin/bash"      # macOS's own bash, which is older than the one many people install
REAL_ID = tv.IDENTITY["bundle_id"]

STAND_INS = {
    "security": '[ -z "${FAKE_CERTIFICATE:-}" ] || echo "  1) 0123 \\"$FAKE_CERTIFICATE\\" (CSSMERR_TP_NOT_TRUSTED)"\n'
                'echo "$*" >> "$CALLS/security"',
    # swiftc and iconutil write an empty file where the real ones write their result
    "swiftc": 'while [ "$1" != -o ]; do shift; done; : > "$2"',
    "iconutil": 'while [ "$1" != -o ]; do shift; done; : > "$2"',
    "swift": ":",
    "codesign": 'echo "$*" >> "$CALLS/codesign"; exit "${FAKE_CODESIGN_EXIT:-0}"',
    "open": 'echo "$*" >> "$CALLS/open"',
}


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("git"), "needs macOS and git")
class BuildIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(tempfile.mkdtemp(prefix="build-identity-", dir=SCRATCH_HOME)).resolve()
        tools, cls.calls, cls.clone, cls.worktree = base / "tools", base / "calls", base / "clone", base / "worktree"
        for folder in (tools, cls.calls, cls.clone / "macapp" / "Sources", cls.clone / "web"):
            folder.mkdir(parents=True)
        for name, body in STAND_INS.items():
            (tools / name).write_text(f"#!/bin/sh\n{body}\n")
            (tools / name).chmod(0o755)
        for script in ("build.sh", "make-signing-certificate.sh"):
            shutil.copy(ROOT / "macapp" / script, cls.clone / "macapp" / script)
        shutil.copy(ROOT / "install.sh", cls.clone / "install.sh")
        shutil.copy(ROOT / "identity.json", cls.clone / "identity.json")
        (cls.clone / "lurch.py").write_text('VERSION = "1.2.3"\n')
        (cls.clone / "web" / "bubble.html").write_text("page\n")
        (cls.clone / "macapp" / "Sources" / "main.swift").write_text("// nothing\n")

        cls.env = {k: v for k, v in os.environ.items()
                   if not k.startswith("GIT_") and k not in ("LURCH_BUNDLE_ID", "SIGN_IDENTITY")}
        cls.env.update(PATH=f"{tools}{os.pathsep}{os.environ['PATH']}", CALLS=str(cls.calls), GIT_CONFIG_NOSYSTEM="1")
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false",
               "-c", "core.hooksPath=/dev/null", "-C", str(cls.clone)]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "scratch"],
                     ["worktree", "add", "-q", "--detach", str(cls.worktree)]):
            subprocess.run(git + args, check=True, capture_output=True, env=cls.env, timeout=30)

    def run_script(self, checkout, script, *args, **variables):
        return subprocess.run([BASH, str(checkout / "macapp" / script), *args], capture_output=True, text=True,
                              timeout=60, env={**self.env, **variables})

    def identity_lines(self, checkout, **variables):
        out = self.run_script(checkout, "build.sh", "--print-identity", **variables)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertFalse((checkout / "macapp" / "build").exists(), "--print-identity started a build")
        lines = out.stdout.splitlines()
        self.assertEqual(len(lines), 2, out.stdout)
        return lines

    def test_a_normal_clone_gets_the_app_id_of_identity_json(self):
        self.assertIn(f"App ID: {REAL_ID}, because identity.json", self.identity_lines(self.clone)[0])

    def test_a_linked_worktree_gets_the_test_app_id(self):
        self.assertIn(f"App ID: {REAL_ID}.test, because this checkout is a linked git worktree",
                      self.identity_lines(self.worktree)[0])

    def test_lurch_bundle_id_wins_in_both(self):
        for checkout in (self.clone, self.worktree):
            line = self.identity_lines(checkout, LURCH_BUNDLE_ID="com.example.mine")[0]
            self.assertIn("App ID: com.example.mine, because LURCH_BUNDLE_ID is set", line)

    def test_an_app_id_with_a_slash_or_a_space_is_refused(self):
        for bad in ("../up", "two words"):
            out = self.run_script(self.clone, "build.sh", "--print-identity", LURCH_BUNDLE_ID=bad)
            self.assertEqual(out.returncode, 1, out.stdout)

    def test_the_signature_is_ad_hoc_without_a_certificate_and_says_what_that_costs(self):
        line = self.identity_lines(self.clone)[1]
        self.assertTrue(line.startswith("Signature: ad hoc"), line)
        self.assertIn("Screen Recording and Accessibility again after every rebuild", line)

    def test_the_local_certificate_is_used_when_the_keychain_has_it_and_sign_identity_wins(self):
        line = self.identity_lines(self.clone, FAKE_CERTIFICATE="Lurch Local Signing")[1]
        self.assertTrue(line.startswith('Signature: "Lurch Local Signing"'), line)
        line = self.identity_lines(self.clone, FAKE_CERTIFICATE="Lurch Local Signing", SIGN_IDENTITY="My Own")[1]
        self.assertTrue(line.startswith('Signature: "My Own", because SIGN_IDENTITY is set'), line)

    def test_a_build_puts_the_same_app_id_in_both_files_and_leaves_identity_json_alone(self):
        before = (self.worktree / "identity.json").read_bytes()
        out = self.run_script(self.worktree, "build.sh", FAKE_CERTIFICATE="Lurch Local Signing")
        self.addCleanup(shutil.rmtree, self.worktree / "macapp" / "build", True)
        self.assertEqual(out.returncode, 0, out.stderr)
        contents = Path(out.stdout.splitlines()[-1]) / "Contents"
        info = plistlib.loads((contents / "Info.plist").read_bytes())
        inside = json.loads((contents / "Resources" / "server" / "identity.json").read_text(encoding="utf-8"))
        self.assertEqual((info["CFBundleIdentifier"], inside["bundle_id"]), (f"{REAL_ID}.test", f"{REAL_ID}.test"))
        self.assertEqual((self.worktree / "identity.json").read_bytes(), before)
        self.assertIn("--force --sign Lurch Local Signing ", (self.calls / "codesign").read_text())

    def test_the_certificate_script_changes_nothing_when_the_certificate_is_there(self):
        (self.calls / "security").unlink(missing_ok=True)
        out = self.run_script(self.clone, "make-signing-certificate.sh", FAKE_CERTIFICATE="Lurch Local Signing")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("nothing was changed", out.stdout)
        self.assertEqual((self.calls / "security").read_text().splitlines(), ["find-identity -p codesigning"])

    # -- install.sh, always into a scratch folder

    def install(self, folder, *args, **variables):
        (self.calls / "open").unlink(missing_ok=True)
        self.addCleanup(shutil.rmtree, self.clone / "macapp" / "build", True)
        return self.run_script(self.clone, "../install.sh", *args, FAKE_CERTIFICATE="Lurch Local Signing",
                               LURCH_INSTALL_FOLDER=str(folder), **variables)

    def folder(self):
        return Path(tempfile.mkdtemp(prefix="applications-", dir=SCRATCH_HOME)).resolve()

    def test_the_installer_leaves_1_copy_opens_it_and_updates_it(self):
        folder = self.folder()
        app = folder / f"{tv.APP_NAME}.app"
        out = self.install(folder)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(plistlib.loads((app / "Contents" / "Info.plist").read_bytes())["CFBundleIdentifier"], REAL_ID)
        self.assertFalse((self.clone / "macapp" / "build" / app.name).exists(), "a second copy stayed in the build folder")
        self.assertEqual((self.calls / "open").read_text().strip(), str(app))
        (app / "old-file").write_text("from the older copy")
        out = self.install(folder, "--no-open")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertFalse((app / "old-file").exists())
        self.assertFalse((self.calls / "open").exists())
        self.assertEqual([p.name for p in folder.iterdir()], [app.name])

    def test_the_installer_keeps_the_installed_copy_when_the_build_fails(self):
        folder = self.folder()
        out = self.install(folder)
        self.assertEqual(out.returncode, 0, out.stderr)
        kept = folder / f"{tv.APP_NAME}.app" / "kept"
        kept.write_text("still here")
        self.assertNotEqual(self.install(folder, FAKE_CODESIGN_EXIT="1").returncode, 0)
        self.assertTrue(kept.exists())

    def test_the_installer_leaves_another_app_with_the_same_name_alone(self):
        folder = self.folder()
        info = folder / f"{tv.APP_NAME}.app" / "Contents" / "Info.plist"
        info.parent.mkdir(parents=True)
        info.write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.other"}))
        out = self.install(folder)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("is another app", out.stderr)
        self.assertEqual(plistlib.loads(info.read_bytes())["CFBundleIdentifier"], "com.example.other")


if __name__ == "__main__":
    unittest.main()

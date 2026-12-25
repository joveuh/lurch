"""No page test may delete or write into a project folder, whatever LURCH_WEBTEST says."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch  # noqa: E402,F401  test_seal.py wants every test file to name the server
from webtest_folder import refusal  # noqa: E402

TESTS = Path(__file__).resolve().parent
PAGE_TEST_FILES = {"test_bubble", "test_desktop", "test_lurch", "test_notes", "test_one_tab", "test_rows",
                   "test_safety_table", "test_settings_guard", "test_tabs", "test_talk", "test_unnamed_spots",
                   "test_web_tasks"}
# Runs in a Python of its own, because the folder is judged when the tests are imported. It runs the tests named in
# argv[2], or those that are skipped for want of LURCH_WEBTEST, and says what became of them.
CHILD = """
import json, os, sys, unittest
sys.path.insert(0, sys.argv[1])

def each(suite):
    for item in suite:
        yield from each(item) if isinstance(item, unittest.TestSuite) else [item]

def why(test):
    for owner in (type(test), getattr(test, test._testMethodName)):
        if getattr(owner, "__unittest_skip__", False):
            return owner.__unittest_skip_why__
    return ""

found = {t.id(): t for t in each(unittest.defaultTestLoader.discover(sys.argv[1]))}
ids = json.loads(sys.argv[2]) or [i for i, t in found.items() if "LURCH_WEBTEST" in why(t)]
result = unittest.TestResult()
unittest.TestSuite(found[i] for i in ids).run(result)
import test_try_models, webtest_folder
print(json.dumps({"ids": ids, "skipped": {t.id(): reason for t, reason in result.skipped},
                  "folders": [webtest_folder.WEB, test_try_models.WEB, os.environ.get("LURCH_WEBTEST", "")]}))
"""


def everything_in(folder):
    return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None for p in Path(folder).rglob("*")}


class Folders(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="webtest-guard-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def folder(self, name, *files):
        """A new folder with these files, and with a jsdom, so that only the guard keeps the page tests off it."""
        folder = self.root / name
        for file in ("node_modules/jsdom/package.json", *files):
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            (folder / file).write_text("{}\n")
        return folder


class Refusal(Folders):
    def test_a_folder_under_git_is_refused(self):
        project = self.folder("project", ".git/HEAD")
        worktree = self.folder("worktree", ".git")                      # a linked worktree has .git as a file
        inside = self.folder("project/web/tests")
        for folder in (project, worktree, inside):
            said = refusal(folder)
            self.assertIn(str(folder), said)
            self.assertIn(".git", said)
            self.assertIn("~/lurch-webtest", said)

    def test_a_link_to_a_project_is_refused(self):
        project = self.folder("project", ".git/HEAD")
        (self.root / "link").symlink_to(project)
        self.assertIn(".git", refusal(self.root / "link"))

    def test_a_folder_with_a_src_of_its_own_is_refused(self):
        said = refusal(self.folder("app", "src/main.py"))
        self.assertIn("a src folder that these tests didn't make", said)
        self.assertIn("~/lurch-webtest", said)

    def test_a_clean_folder_is_accepted(self):
        self.assertEqual(refusal(self.folder("clean", "package.json")), "")
        self.assertEqual(refusal(self.root / "not-made-yet"), "")

    def test_a_home_folder_under_git_does_not_count_for_the_folders_in_it(self):
        home = self.folder("home", ".git/HEAD")
        self.assertEqual(refusal(self.folder("home/lurch-webtest"), home=home), "")
        self.assertIn(".git", refusal(home, home=home))


class PageTests(Folders):
    """Every test that uses LURCH_WEBTEST, run against a folder it must leave alone."""

    def run_child(self, folder, ids=()):
        env = {k: v for k, v in os.environ.items() if k != "LURCH_WEBTEST"}
        env["npm_config_offline"] = "true"                              # so a broken guard can't make npx download
        if folder:
            env["LURCH_WEBTEST"] = str(folder)
        out = subprocess.run([sys.executable, "-c", CHILD, str(TESTS), json.dumps(list(ids))],
                             capture_output=True, text=True, timeout=300, env=env)
        self.assertEqual(out.returncode, 0, out.stderr[-3000:])
        return json.loads(out.stdout.splitlines()[-1]), out.stderr

    def test_every_page_test_leaves_a_project_folder_alone(self):
        without, _ = self.run_child(None)                               # which tests need the folder at all
        self.assertEqual({i.split(".")[0] for i in without["ids"]}, PAGE_TEST_FILES)
        for folder in (self.folder("under-git", ".git/HEAD", "src/main.py"), self.folder("app", "src/main.py")):
            before = everything_in(folder)
            got, stderr = self.run_child(folder, without["ids"])
            said = refusal(folder)
            self.assertEqual(got["skipped"], {i: said for i in without["ids"]})
            self.assertEqual(got["folders"], ["", "", ""])
            self.assertIn(said, stderr)
            self.assertEqual(everything_in(folder), before)

    def test_a_clean_folder_reaches_the_tests(self):
        folder = self.folder("clean")
        got, _ = self.run_child(folder, ["test_webtest_folder.Refusal.test_a_clean_folder_is_accepted"])
        self.assertEqual(got["folders"], [str(folder)] * 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)

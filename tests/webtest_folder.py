"""The folder LURCH_WEBTEST names, where the page tests copy their files. A project folder is refused.

On 2026-12-24 a test run had LURCH_WEBTEST set to another app's checkout, and the react parts test deleted that app's
src folder. So a folder under git, or one with a src folder, is refused here before any test sees it. scratch_home.py
imports this, so every test file gets the check.
"""
import os
import pwd
import sys
from pathlib import Path

OWNER_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)     # the real one, because the tests move $HOME


def refusal(folder, home=OWNER_HOME):
    """Why no test may write into this folder, or "" if the tests may.

    A .git entry above the folder counts up to the home folder, not in it: a home under git holds no project."""
    path, home = Path(folder).resolve(), Path(home).resolve()
    why = hint = ""
    for place in (path, *path.parents):
        if place != path and place == home:
            break
        if os.path.lexists(place / ".git"):
            why = "it holds .git" if place == path else f"it is inside {place}, which holds .git"
            break
    if not why and os.path.lexists(path / "src"):
        why = "it holds a src folder that these tests didn't make"
        hint = " If that src in ~/lurch-webtest is left from an older run of these tests, delete it yourself."
    if not why:
        return ""
    return (f"The page tests refuse the folder in LURCH_WEBTEST, {path}, because {why}. They write into that folder, "
            f"so it can't be a project's. Use ~/lurch-webtest (CONTRIBUTING.md says how to make it).{hint}")


WEB = os.environ.get("LURCH_WEBTEST", "")
REFUSED = refusal(WEB) if WEB else ""
if REFUSED:
    print(REFUSED, file=sys.stderr)
    del os.environ["LURCH_WEBTEST"]         # so no test, and no program a test starts, can read it and write there
    WEB = ""

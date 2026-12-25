# Contributing to Lurch

Lurch clicks and types on a real Mac, so a mistake in it can send a message or delete a file. The rules below are short, and the one about practice mode matters most.

## Set up

You need a Mac, Apple's command line tools (`xcode-select --install`) and Python 3.10 or newer. The server and its tests use only the Python standard library, so there is nothing to `pip install`.

Clone the repository, then run this from its folder:

```bash
python3 lurch.py app --dry-run --port 36610
```

That starts Lurch in practice mode and opens its page in your browser. To stop it:

```bash
python3 lurch.py quit --port 36610
```

## Test changes in practice mode

In practice mode, Lurch works on a pretend screen inside the program. Nothing on your real screen is read, clicked or typed into.

- Use `--dry-run` with `lurch.py`, or `--practice` with the Mac app, for every check while you develop.
- A new test never touches the real screen, the microphone, a real model or any network address outside your Mac. The tests have stand-ins for all of them in `tests/test_lurch.py`. Tests don't see which apps your Mac has either, because a test that counts on them fails on a Mac with other apps. A test that needs apps names them, as `tests/test_app_names.py` does.
- A new test never counts on something being over within a moment. It waits for the thing itself, or it brings a clock of its own, because a busy Mac can hold any program up for a tenth of a second or longer.
- When a change can only be proved on a real screen, say so in the pull request, and say whether you tried it.

Give your test copy its own settings folder, so it can't change the settings you use every day:

```bash
export LURCH_HOME="$(mktemp -d)"
```

## Run the tests

Run 1 file at a time while you work:

```bash
python3 -m unittest discover -s tests -p test_bubble.py
```

Run them all before you open a pull request. It takes about 8 minutes:

```bash
python3 -m unittest discover -s tests
```

The tests make their own empty home folder and never open yours.

Some tests run Lurch's web pages in a simulated browser. They are skipped unless you have Node.js and name a folder that holds 4 packages. GitHub's Mac uses Node.js 26 and these versions:

```bash
mkdir -p ~/lurch-webtest
npm install --prefix ~/lurch-webtest jsdom@31.3.0 react@19.3.0 react-dom@19.3.0 esbuild@0.25.12
LURCH_WEBTEST=~/lurch-webtest python3 -m unittest discover -s tests
```

Give these tests a folder of their own, because they write into it. They refuse a folder that holds `.git` or is inside one that does (your home folder doesn't count), and a folder with a `src` folder in it. Those page tests are then skipped, and the reason is printed. If `~/lurch-webtest` still has a `src` from before this check, delete that `src`.

## Try whole tasks in web pages

`tests/whole_tasks.py` gives Claude commands of several steps on 2 sample sites in `tests/pages`, a shop and a list of people to reach out to, and judges each run by what the pages got. It uses your Claude plan, so the other tests leave it out. On the pretend screen it touches nothing:

```bash
python3 tests/whole_tasks.py --rehearse --packages ~/lurch-webtest
```

`cart` starts with an older tab of the sample shop's search results open, adds 3 things to the cart, and may open 1 tab at most. 2 of the tasks begin a message to each person who still has to hear from you and send none. In the middle, the owner says to skip 1 person and to note that she comes off the list. `drafts` is that task alone. In `drafts_busy`, the owner is also at work in a chat window that covers the browser, and none of Lurch's keys and clicks may reach it. To run only these 2, 3 times each:

```bash
python3 tests/whole_tasks.py --rehearse --packages ~/lurch-webtest --only drafts,drafts_busy --runs 3
```

Without `--rehearse --packages ~/lurch-webtest` it runs once in a real Brave window. Start that from a terminal that has Screen Recording and Accessibility. It opens a window of its own, works only while one of its pages is in front, closes the window at the end, and puts your clipboard and mouse pointer back.

## Try typing beside the owner

`tests/real_shared_keyboard.py` checks on the real screen that Lurch's keys reach its own window while another one is in front. It opens 2 empty text files of its own in TextEdit, asks before it starts, and takes about 2 minutes. Start it from a terminal that has Screen Recording and Accessibility, and leave the mouse and the keyboard alone until it is done:

```bash
python3 tests/real_shared_keyboard.py
```

## Try whole conversations

2 programs talk with the real Claude on the pretend screen, and check what it did. `tests/talk_bench.py` plays an owner who keeps talking, interrupts, asks for time, has 2 screens, says that a page is already open or wants a new session in the Claude app. `tools/memory_check.py` gives commands that only make sense with the ones before them. Both use your Claude plan and touch nothing:

```bash
python3 tests/talk_bench.py --all
python3 tools/memory_check.py
```

## Build the Mac app and test it

Build your test copy from a git worktree, or set its app ID yourself, so macOS never takes it for the Lurch you use every day:

```bash
LURCH_BUNDLE_ID=local.lurch.test bash macapp/build.sh
```

A build in a linked worktree gets `local.lurch.test` without the variable. A test copy is still named Lurch, so delete it when you are done.

The last line the build prints is the path of the app. The app's own test shows nothing on screen:

```bash
LURCH_HOME="$(mktemp -d)" macapp/build/Lurch.app/Contents/MacOS/Lurch \
  --self-test --port 36611
```

It ends with `PASS self-test done, 0 failed`. The app holds its own copy of `lurch.py` and `web/`, so build again after you change either one.

## Where things are

| Path | What it holds |
|---|---|
| `lurch.py` | The server, the safety checks, the models and the commands |
| `web/` | The settings page and the bubble's page |
| `macapp/` | The Mac app, in Swift |
| `overlay/` | The bubble you can start from Terminal |
| `tests/` | The tests |
| `docs/` | The long tables |

## Changes to the safety checks

The function `decide` in `lurch.py` says which steps wait for a Go. A change there needs a test for the step it now lets through and a test for the step it still holds. When Lurch can't tell what a step will do, it asks. Please keep it that way.

## Commit messages

Write 1 plain sentence that says what changed and why. These 2 are from the history:

> The quit test waits for the server to end instead of checking the instant the reply arrives

> The model's name under the bubble's words is now 12 px, the smallest size the design standard allows

Keep 1 change per commit. When you change how something works, change the page that describes it in the same commit.

## Pull requests

Say what changed, how you checked it, and what you could not check. By sending a change you agree that it is released under the [MIT License](LICENSE).

Please report a security problem in private. [SECURITY.md](SECURITY.md) says how.

# Changes

No version of Lurch has been released yet. The number in the code is 0.2.0. The dates are the days the work was done.

## 0.2.0, not released

### 2026-12-22

- `bash install.sh` installs Lurch in 1 step, and the same command updates it: it makes the signing certificate once, builds the app, moves it to Applications and opens it.
- The bubble does what you asked for last, however fast you press: the shortcut right after a close or a stop starts listening, and a closed bubble never leaves the microphone open. Before, a late answer from the server could undo either one.
- Lurch can close an app's window, in front or behind others. "Close the settings window" and "close the Safari window" run at once, with no model. Before, Lurch could only work on the window in front, so when you asked it to close System Settings it asked to open System Settings first. Closing the System Settings window needs no Go. Closing a window of Terminal, or of the other apps where every step asks, still does.
- "Close this window" closes Lurch's own window when that is the one in front. Before, it closed a window of the app behind it.
- When a plain command may already have worked, the task ends with a message that says so. Before, a model did the same step again.
- A task ends when nobody answers its question for 10 minutes, and its last message says what it was asking. Before, Lurch counted that as your No, and the model could try another way and ask again.
- A build in a git worktree gets the app ID `local.lurch.test`, `LURCH_BUNDLE_ID` sets any other, and `bash macapp/make-signing-certificate.sh` makes a certificate that keeps the signature requirement the same across rebuilds, because macOS gave permissions to 1 copy of Lurch and reopened another.
- A setup window walks you through Screen Recording, Accessibility and Microphone the first time the app opens.
- The settings page is a Mac-style window with a sidebar and 7 sections.
- The app has an About window, a Restart command and its own icon: 2 voice bars that grow into a mouse pointer.
- The bubble has a close button in every state, can be dragged, remembers where you put it and shows in screenshots.
- Answers from Claude start sooner, because the `claude` program starts when the microphone opens. The new setting `claude_effort` says how long Claude thinks before each step.
- A look at the screen takes about 2 seconds, down from about 7.
- When a macOS permission is missing, the command ends with 1 sentence that says which one.
- The tests run in an empty home folder of their own, so they can't touch your settings.
- No web page can get Lurch's token until you add the page to `allowed_origins`. Before, any page on this Mac's port 8788 could.

### 2026-12-21

- The app is called Lurch. It had another name while it was being built, and the first start moves the old settings folder to `~/.lurch`.
- A command given in the bubble stays in the app under it.

### 2026-12-20

- First version: a server in 1 Python file, a page in the browser, safety checks before each step, local models through oMLX or Ollama, and Claude through Claude Code.
- A Mac app starts the server, holds the shortcut and shows the bubble and the settings window.
- The bubble shows Listening, Working and a short title for the task. A sentence you say while it works joins the task.
- Speech to text can use any model that Handy has downloaded.
- Tool calls that Gemma 4 writes as plain text are read and run.
- `doctor` checks what the Mac has and says what is missing.

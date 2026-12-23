# Reporting a security problem

Lurch can click and type on your Mac, so a security problem in it is serious. Please don't open a public issue for one.

## How to report it

1. Open this repository on GitHub and go to its **Security** tab.
2. Choose **Report a vulnerability**. Only the maintainers can read what you write there.
3. Say what an attacker could do, the steps that show it, the version (it is in the About window) and your macOS version.

Leave out anything private: passwords, the `token` file, and lines from your own logs that you wouldn't show a stranger.

## What counts

- A step that sends, pays, deletes or submits without waiting for a Go, when the [README](README.md#what-waits-for-your-go) says it waits at the level you chose under **Ask for a Go before**.
- A model, a web page or an outside agent that loosens that level or another safety setting without a click of yours, or an outside agent whose steps don't wait although the README says they do.
- Text on a web page or in a document that gets Lurch to do something you didn't ask for.
- A web page or another computer that can give Lurch commands or read its state.
- Lurch typing into a password field, or reading a password manager's window.
- Anything private that Lurch sends off the Mac or writes to disk, when the README says it doesn't.

## What Lurch can't promise

- The safety checks read the names of buttons and fields. A button with a harmless name can still do harm, and Lurch will press it. Turn auto mode off for work that matters.
- With **Ask for a Go before** set to "Nothing", text on a web page or in an email can make Lurch send, pay or delete, and no card stops it. With "Booking, paying and deleting", the same holds for sending.
- Any program that runs under your own user account can read Lurch's settings folder, `~/.lurch`, and the token in it. With the token, it can give commands in your name and change the settings.
- `settings.json` is a plain file, and Lurch can't stop every change to it. A step in a window that shows Lurch's settings folder waits for a click, but Lurch sees that folder only in a window's title, in the file's address that macOS gives, or in the window's own fields. So a change that gets past this never loosens a safety setting by itself: at the next start Lurch keeps the stricter value and asks you on a card that takes a click.
- That protection ends where a program runs. The model could write a script in an editor and press a Run button there, ask another AI agent on your Mac to change the files, or use a terminal or launcher that isn't on Lurch's lists. A program that runs under your account can change `settings.json`, `settings.seal` and Lurch itself. Only a separate macOS user account for Lurch would close that.
- If both `settings.json` and `settings.seal` are deleted, Lurch starts with its built-in settings. What you had made stricter than those is lost, with no card. A step that deletes them waits for a click when Lurch can see the folder in the window.
- Problems in Peekaboo, Handy, Ollama, oMLX or Claude Code belong to those projects. Tell us too if Lurch makes one worse.

## Which version gets fixes

Only the newest version on the `main` branch gets fixes. There is no paid bounty.

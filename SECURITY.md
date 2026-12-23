# Reporting a security problem

Lurch can click and type on your Mac, so a security problem in it is serious. Please don't open a public issue for one.

## How to report it

1. Open this repository on GitHub and go to its **Security** tab.
2. Choose **Report a vulnerability**. Only the maintainers can read what you write there.
3. Say what an attacker could do, the steps that show it, the version (it is in the About window) and your macOS version.

Leave out anything private: passwords, the `token` file, and lines from your own logs that you wouldn't show a stranger.

## What counts

- A step that sends, pays, deletes or submits without waiting for a Go, when the [README](README.md#what-waits-for-your-go) says it waits.
- Text on a web page or in a document that gets Lurch to do something you didn't ask for.
- A web page or another computer that can give Lurch commands or read its state.
- Lurch typing into a password field, or reading a password manager's window.
- Anything private that Lurch sends off the Mac or writes to disk, when the README says it doesn't.

## What Lurch can't promise

- The safety checks read the names of buttons and fields. A button with a harmless name can still do harm, and Lurch will press it. Turn auto mode off for work that matters.
- Any program that runs under your own user account can read Lurch's settings folder, `~/.lurch`, and the token in it.
- Problems in Peekaboo, Handy, Ollama, oMLX or Claude Code belong to those projects. Tell us too if Lurch makes one worse.

## Which version gets fixes

Only the newest version on the `main` branch gets fixes. There is no paid bounty.

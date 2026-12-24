# Reporting a security problem

Lurch can click and type on your Mac, so a security problem in it is serious. Please don't open a public issue for one.

## How to report it

1. Open this repository on GitHub and go to its **Security** tab.
2. Choose **Report a vulnerability**. Only the maintainers can read what you write there.
3. Say what an attacker could do, the steps that show it, the version (it is in the About window) and your macOS version.

Leave out anything private: passwords, the `token` file, and lines from your own logs that you wouldn't show a stranger.

## What counts

- A step that sends, pays, deletes or submits without waiting for a Go, when the [README](README.md#what-waits-for-your-go) says it waits with what you chose in the table **Which steps ask you first**.
- A model, a web page or an outside agent that loosens a row of that table or another safety setting without a click of yours, or an outside agent whose steps don't wait although the README says they do.
- Text on a web page or in a document that gets Lurch to do something you didn't ask for.
- A web page or another computer that can give Lurch commands or read its state.
- A key press or a click of Lurch's that reaches another window than the one it works in.
- Lurch typing into a password field, or reading a password manager's window.
- Anything private that Lurch sends off the Mac or writes to disk, when the README says it doesn't.

## What Lurch can't promise

- The safety checks read the names of buttons and fields. A button with a harmless name can still do harm, and Lurch will press it. In a task you gave, it also presses a button that has no name at all. Turn auto mode off for work that matters.
- A click on a text field, a heading or a line of more than 6 words goes ahead whatever words it has, because none of those sends anything. A page that makes a button out of one of them, without telling macOS that it is a button, gets it pressed with no card.
- Where a row of that table says "Do it", text on a web page or in an email can make Lurch take that kind of step, and no card stops it. That matters most for paying, deleting and sending. Searching says "Do it" from the start.
- A spoken "go" can come from anyone near the microphone, and from a page or a video that is playing. A card for paying, deleting, restarting or running a command therefore shows a word that a spoken go needs. The word is 1 of 53, so a recording that says "go" with every one of them would get through, and so would a person who can read your screen. The word doesn't guard a card for a row that says "Ask me", such as sending or booking at first.
- Any program that runs under your own user account can read Lurch's settings folder, `~/.lurch`, and the token in it. With the token, it can give commands in your name and change the settings.
- `settings.json` is a plain file, and Lurch can't stop every change to it. A step in a window that shows Lurch's settings folder waits for your Go, but Lurch sees that folder only in a window's title, in the file's address that macOS gives, or in the window's own fields. So a change that gets past this never loosens a safety setting by itself: at the next start Lurch keeps the stricter value and asks you on a card.
- The notes in `~/.lurch/notes.txt` are written by the model. Text on a web page can end up in a note or make a note wrong. A note is never a Go, and clearing notes needs words of your own, but read a note as critically as the page it came from. Lurch refuses notes that look like a password, a sign-in code or a card number, and it can miss one, such as a password that is an ordinary word said without "is".
- That protection ends where a program runs. The model could write a script in an editor and press a Run button there, ask another AI agent on your Mac to change the files, or use a terminal or launcher that isn't on Lurch's lists. A program that runs under your account can change `settings.json`, `settings.seal` and Lurch itself. Only a separate macOS user account for Lurch would close that.
- If both `settings.json` and `settings.seal` are deleted, Lurch starts with its built-in settings. What you had made stricter than those is lost, with no card. A step that deletes them waits for your Go when Lurch can see the folder in the window.
- Lurch keeps a record of the newest 20 tasks in `~/.lurch/runs`, in files that only your user account can read. It holds what the model was told after each step, so names, titles and text that were on your screen are in there. Older tasks are deleted as new ones end. Text that Lurch typed is replaced by its length, a password field's value is left out, and of an address that Lurch opened only the site is kept. Lurch goes by the names of fields and by the words it typed, so a secret that a page shows as plain text is kept like the rest of that page. `keep_steps` in `settings.json` switches the record off. The [README](README.md) lists every file.
- Lurch and you share 1 keyboard. It checks who has it right before each key press and before each paste, but a click of yours in that last moment can still make a paste land in your window, with the whole text in it. Where Lurch has to type letter by letter, it checks before every 40 letters, or every 200 with the setting `own_input` off, when Peekaboo sends them. Lurch then says how many letters may have strayed. A letter or a Return of yours can land in Lurch's window in the moment it comes to the front.
- While Lurch copies, pastes or puts a text into a field, its text is on the clipboard for up to about a second. What it pastes is marked as passing and private, which clipboard managers that follow nspasteboard.org leave out of their history. Another one can record it. If you paste in that half second, you get Lurch's text. An app that takes a paste later than that gets what you had on the clipboard: Lurch reads the field and presses no Return then, but the text is in the field. An app that takes longer than a second to copy can still replace what you had there. So can a Copy button that Lurch needs while it can't keep what you had: Lurch tells you when that happened.
- Problems in Peekaboo, Handy, Ollama, oMLX or Claude Code belong to those projects. Tell us too if Lurch makes one worse.

## Which version gets fixes

Only the newest version on the `main` branch gets fixes. There is no paid bounty.

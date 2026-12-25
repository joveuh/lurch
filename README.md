# Lurch

[![Tests](https://github.com/joveuh/lurch/actions/workflows/tests.yml/badge.svg)](https://github.com/joveuh/lurch/actions/workflows/tests.yml)

Lurch is a free Mac app that does what you say: you speak or type a task, and an AI model reads the screen and does the clicking and typing. Steps that send, pay, delete or submit wait until you click Go, unless you choose otherwise in the settings.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/bubble-dark.png">
    <img src="docs/images/bubble-light.png" width="640" alt="This is Lurch's bubble, drawn 3 times to show what it says while you give it a task. First it says Listening, then Working, and then the task's short title, Write a shopping list. Under those words is the name of the model, Claude Opus, and beside them is a round black Stop button.">
  </picture>
</p>

## What it can and can't do

It can:

- Open an app or a web address, close a window, click buttons and links, choose menu items, scroll, press keys, put text into fields and copy text from one place to another. A task keeps to 1 tab for each site, unless you ask for another. It goes to any browser tab, in any window, by the tab's title.
- Work in a web page: it lists the page's buttons, links and fields and presses them, in Chrome, Brave, Edge and Arc and in apps built on the same engine, such as Claude, Slack and VS Code. Those apps list nothing inside a page until a program asks, so Lurch asks the app in front before each look. They also let no program press what is on that list, so Lurch moves your mouse pointer there and clicks. Leave the mouse alone while it does.
- Work beside you. It keeps to its own window, wherever you click, and waits for a pause in your typing before it brings that window to the front. Then it puts yours back.
- Do a task with several steps, such as "open Notes, make a new note and type milk, eggs and bread".
- Listen while it works, so you can add to the task, change your mind, ask a question, or say "wait a minute".
- Keep notes of its own, such as whom you told it to skip. They are in a text file on your Mac and are still there after a restart.
- Remember the conversation, so "do the same for the next person" or "go on" makes sense.
- Work on more than 1 screen, such as "move this window to my other screen".
- Run a plain command such as "open Safari" or "go to example.com" with no AI model at all.
- Work with a model on your own Mac, or with Claude.

It can't:

- **Promise to get it right.** AI models misread screens and press the wrong thing. Watch it, and start with tasks you can undo.
- Be sure of something it can't read by name. Games, drawings and some apps show macOS no names for their buttons. Lurch can click a spot in the picture there. In a task you gave, it does so without a card, so a button that hides what it does gets pressed.
- Type a password or a card number, or look inside a password manager. It asks you to do that part.
- Share the keyboard perfectly. A letter you type in the very moment its window comes up can land there, and it can't type while you never pause. It tells you what it couldn't do.
- Answer out loud, unless you switch that on in the settings, under Voice. It writes its answers in the bubble.
- Work on anything but a Mac.

Lurch is new. It has been built and used on 1 Mac, with an Apple chip and macOS 27. Its tests cover the safety checks, the pages and the talk with each model, and they use a pretend screen. Looking at a real screen and opening apps have worked. In a test page in Brave, every click, typed word and scroll arrived, each exactly once, and so did a click on a spot in the picture. Other browsers haven't been tried that way yet. **With Claude Opus and Claude Sonnet, tasks of several steps have been done on a real screen from start to finish, on that 1 Mac.** Thinking effort Low is the fastest setting, and Lurch starts with it. Models that run on your Mac are still being tested, and the small ones tried so far make more mistakes. Start in [practice mode](#practice-mode).

## What you need

| You need | Why |
|---|---|
| macOS 15 or newer | Peekaboo needs it |
| Apple's command line tools | They build the app. Run `xcode-select --install` |
| Python 3.10 or newer | It runs Lurch's server. The Python that comes with Apple's tools can be older |
| [Peekaboo](https://github.com/openclaw/Peekaboo) | It reads the screen, clicks and types. Free |
| 1 AI model | Claude, or a model on your Mac (below) |

Install Python from [python.org](https://www.python.org/downloads/macos/). Install Peekaboo with [Homebrew](https://brew.sh):

```bash
brew install openclaw/tap/peekaboo
```

Then pick 1 of these to do the thinking:

- **Claude**, through [Claude Code](https://code.claude.com/docs). Install it, run `claude` once in Terminal and sign in. It uses your Claude plan or an API key.
- **A model on your Mac**, through [Ollama](https://ollama.com) or [oMLX](https://github.com/jundot/omlx). It's free and needs a lot of memory.

To speak instead of typing, you also need [Handy](https://github.com/cjpais/Handy), a free app that turns speech into words on your Mac. Open it once and download a speech model in its settings, under Models.

Lurch was last checked with Peekaboo 4.9.12, Claude Code 2.1.353 and Python 3.14.6. Older versions of Claude Code may not know every option Lurch uses.

## Install it

1. In Terminal, clone Lurch and go into its folder:

   ```bash
   git clone https://github.com/joveuh/lurch.git
   cd lurch
   ```

2. Install it:

   ```bash
   bash install.sh
   ```

   If macOS asks for your login password, type it and choose **Always Allow**. That lets the build sign the app.

The command builds Lurch, moves it to your Applications folder and opens it. A setup window then walks you through the permissions. After that, open Lurch like any other app. Its icon in the menu bar opens Settings, About and Quit.

The first install also makes a certificate named "Lurch Local Signing" in your login keychain. Every build on your Mac is signed with it, which is how macOS can tell that an update is the same app. After **Always Allow**, any program that runs under your account could sign an app with that certificate.

You build the app yourself, so Apple hasn't checked it.

### Update it

In the same folder:

```bash
git pull
bash install.sh
```

It closes Lurch, swaps the old copy for the new one and opens it. The certificate stays the same, so your permissions should stay on. If one is off, open **Set Up Permissions…** and click its Allow button.

### If you build it by hand

- `bash macapp/build.sh` builds the app and installs nothing. Its last line says where the app is.
- **Keep only 1 copy of the real app on your Mac.** macOS can give a permission to one copy and then reopen another one.
- **Without the certificate**, the app is signed "ad hoc", and to macOS every rebuild is a new app. You then have to switch the permissions on again each time.
- **A build in a git worktree gets the app ID `local.lurch.test`**, so macOS never takes a test build for your real app, which is `local.lurch`.

This says which app ID and signature a build would get, and builds nothing:

```bash
bash macapp/build.sh --print-identity
```

## The 3 permissions

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/setup-screen-recording-dark.png">
    <img src="docs/images/setup-screen-recording-light.png" width="830" alt="This is Lurch's setup window on its Screen Recording step. The left side lists 3 steps: click Allow Screen Recording and then Open System Settings in the message macOS shows, switch on Lurch in the first list, and click Quit &amp; Reopen when macOS asks. The right side shows drawings of that macOS message and of the switch to look for.">
  </picture>
</p>

| macOS permission | What Lurch does with it |
|---|---|
| Screen Recording | Reads the window it works in |
| Accessibility | Clicks and types |
| Microphone | Hears you, only after you start it |

The setup window opens the right page of System Settings for each one. macOS 27 calls the Accessibility page "Device Control and Data Access". To see the steps again, choose **Set Up Permissions…** in Lurch's menu. If you only type, you can skip the microphone.

## Pick a model

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/settings-model-dark.png">
    <img src="docs/images/settings-model-light.png" width="770" alt="This is the Model section of Lurch's settings window, with Claude chosen. The Claude model is Opus, the thinking effort is Low, and Claude is paid by your Claude plan sign-in.">
  </picture>
</p>

Open **Settings…** from Lurch's menu and choose **Model**.

- **Claude**: choose Claude, then Opus, Sonnet or Haiku, or let Claude Code pick. Thinking effort is Low at first, because that answers fastest.
- **A local model**: choose Local model, then pick 1 from the list. The list shows what Ollama and oMLX are serving now.

A local model has to be able to call tools. With Ollama, `ollama pull gemma4:12b` gets one to start with. Small models make more mistakes. In a practice run, a small Gemma 4 model added the first product it saw to the cart and never checked the price. To compare the models you have on a pretend screen:

```bash
python3 lurch.py bench --all
```

That plays 5 small jobs with each model. `python3 tools/try_models.py --help` shows the longer comparison, on the conversations and tasks the tests use.

**Speech to text:** choose **Voice** in the settings and pick a model under Speech to text. The list shows the ones Handy has downloaded. Until you pick one, Lurch can only take typed tasks from the bubble. [docs/settings.md](docs/settings.md#speech-to-text-without-handy) shows how to use another program.

## Give it a task

**By typing:** open Lurch, type the task in the bubble and press Return.

**By voice:** press **Control + Option + Space** and talk. When you stop talking, Lurch starts. You can pause in the middle: after "open the", it waits a few seconds for the rest. It goes on listening, so your next sentence joins the task, and when it asks you something, you say the answer. Press the keys again to stop listening. You can change the keys in the settings, under General.

- While it works, keep talking. Add to the task, change your mind ("no wait, open Reminders"), or ask a question, and it answers while it goes on.
- Say "wait a minute" and it does nothing until you speak again, such as "okay, go on". Say "don't do anything yet, I'm thinking out loud", explain what you want, then say "okay, do it".
- Talk that isn't meant for Lurch, such as a phone call, does nothing. The model decides that from your words, so it can get it wrong. Speech that starts with another assistant's name (Alexa, Hey Siri, OK Google, Hey Google) is dropped before any model sees it.
- With more than 1 screen, you can say "on my other screen" or "move this window to my other screen".
- While a task runs, the bubble shows the task's name and the step under it. It moves off the spot a step is about to use, and shows a waiting card and the answer beside the window Lurch works in. When the task ends, it goes back to where you put it.
- To stop a task, say "stop" or click the round black button. The bubble then says in 1 line how far the task got. The X only hides the bubble and turns the microphone off, and the task goes on.
- When a step waits for you, click **Go** or **No** in the bubble. You never have to click: say "go", "send it" or "no", or turn a step down with a reason: "wait, change the name first". When the step pays, deletes or restarts the Mac, the card shows a word, and you say go with that word, as in "go maple".
- Each command builds on the ones before it: what you said, what Lurch did and what it answered. So you can say "open the second one", "no, the other one" or "do the same for the next person", tell it something once, or stop a task and say "go on" later.
- What the screen shows now wins over what Lurch remembers doing. If a page shows that a request wasn't sent, Lurch sends it again, and that still waits for your Go. What you told Lurch yourself still holds.
- To start over, say "forget that" or "new task". You can go straight on, as in "new task: open my calendar". The memory also ends when you close the bubble with its X, when you quit Lurch, or after 2 hours without a command.
- When 2 ways lead to what you asked for, Lurch is told to pick one and go on, and to ask only for what you alone know, such as which of 2 people you mean.
- A task that asks for several things, such as "draft these posts" or "add milk, bread and eggs", is checked part by part before Lurch answers, and the answer says how many of how many are done and why any are left.
- For a long list, such as every post on a page, Lurch saves what each screen shows to its notes as it scrolls. A task you gave goes on past 40 steps or 5 minutes by itself while its last steps still bring something new: a new note, new text on the screen or a new page. It asks "Go on?" when the last 10 steps brought nothing new, and at 400 steps or 60 minutes whatever they brought ([4 settings](docs/settings.md) change these numbers). The card says how many steps it took and how many notes it saved, and "yes" or "go" continues. A task from an outside agent, a script or another web page still asks after 40 steps or 5 minutes. If a task ends there, Lurch says how far it got, and "go on" carries on from the notes.
- Say "note that", "remember" or "skip this one" and Lurch writes it in its own notes at once, and the bubble shows the first words of the note ("Noted: …"). This needs no Go and works whatever app is in front. When you go on about the same note, it stays 1 note. It reads them back at the end of the task, and later you can ask "whom did I skip?", "what did you note?" or "read me your notes". "Open my Notes app" opens Apple's Notes. After "show me my notes", which could mean either, Lurch reads its own and says that Apple's Notes is a different place. "Forget that" leaves the notes. To remove one list, say "clear my skip list", or edit `~/.lurch/notes.txt` yourself.
- After a task works, say "save that as standup". "Run standup" does it again with no model.

These run at once, with no model: "open Safari", "open Chrome", "show me Brave", "minimize the Claude window", "hide Notes", "close the settings window", "scroll down", "press escape", "type hello" and "click New Note". A "type" command that names a search, text or address box, or says to click a button or link after the text, goes to the model. When speech to text spells an open app's name its own way ("clawed" for Claude), Lurch still shows, minimizes or hides it. "Minimize it" and "hide this" mean the window in front. Closing a window needs the exact name.

[docs/commands.md](docs/commands.md) lists the Terminal commands, and says how to give tasks through Handy from any app.

## Practice mode

In practice mode, Lurch works on a small pretend screen, and nothing on your Mac is read, clicked or typed into. It needs no permission and no Peekaboo.

Quit Lurch if it's open. Then:

```bash
open /Applications/Lurch.app --args --practice
```

Or try it with nothing built, from the repository's folder:

```bash
python3 lurch.py run "open Safari" --dry-run
```

That one needs no model. A longer task in practice mode still goes to the model you picked, and Claude still counts it as use.

For your first real tasks, turn **Auto mode** off in the settings, under Safety. Every click and every key then waits for your Go.

## Privacy

What leaves your Mac depends on the model:

| Model | What is sent | To whom |
|---|---|---|
| On your Mac | Nothing | No one |
| An Ollama model whose name ends in `cloud` | Your words, the screen list and pictures | Ollama |
| Claude | Your words, the screen list and pictures | Anthropic |

- **Your notes** go to the model when it reads them, and each command says how many notes each list holds. A note saved by a model on your Mac isn't shown to Claude or to an Ollama cloud model.
- **Your words** are the task and a record of the conversation before it: your earlier commands, the steps Lurch took, the text a model typed for you, the names of the windows and the answers. The record is at most 12,000 characters, about 3,000 tokens. Of a plain "type ..." command it holds only how long the text was.
- That record is kept in memory and never written to a file. The files that say what each task did are listed below, and Lurch never sends them anywhere. What you told a model on your Mac isn't passed on to Claude when you switch.
- **Your clipboard** is read only when Lurch copies, pastes or puts a text into a field, so that it can put back what you had there. That stays in memory for a moment, on your Mac, and goes to no model and into no file.
- **The screen list** is the names of the buttons and fields in the window Lurch works in, with the text in them. In a web page that means the page too: its links, buttons, fields and text, such as your messages or your feed.
- **The names of your open windows**: the model can ask for a list of the windows on all your screens, and of your browsers' windows in the Dock. It gets each one's app and the first 60 characters of its title. When a step opens an app, the answer names that app's other windows the same way. When a step changes a browser window that isn't in front, the answer names that window too. The password apps that Lurch never looks at are left out.
- **A picture** of that window goes along each time Lurch looks, which is after almost every step. With Claude you can't turn the pictures off.
- So anything you can read in that window can be sent, private messages included. Close what you don't want read, or use a model on your Mac.
- Your voice is turned into words on your Mac by Handy. If you set up another speech program, its own rules apply.

Lurch has no account, no usage tracking and no update check. Its server answers only to your own Mac. The programs it works with (Peekaboo, Handy, Ollama, oMLX and Claude Code) have their own privacy rules, and so do the web pages it opens for you.

**What stays on your Mac**, in `~/.lurch`, a folder only your user account can open:

| File | What it holds |
|---|---|
| `runs.jsonl` | 1 line for each task, with up to 200 characters of what you said, up to 200 of each sentence you added while it ran, and up to 400 of Lurch's answer |
| `runs/` | For each of the newest 20 tasks, a file `steps.jsonl`: each step with its details, what the model was told after it (up to about 2,000 characters, which includes the names and the text that were on the screen), how long it took, and Lurch's answer. It is there so that a task that went wrong can be explained |
| `actions.log` | 1 line for each step, with the app and the button's name. For typed text and for a note, only its length. For a step on a window, that window's number and not its title |
| `notes.txt` | The notes Lurch keeps, 1 dated line each, until you have them cleared or edit the file. It holds 600,000 characters at most. Lurch refuses a note that looks like a password, a sign-in code or a card number |
| `saved.json` | The commands you saved, with the text they type |
| `shots/` | The newest pictures of your screen, about 12 |
| `settings.json`, `token` | Your settings, and the key the pages use |
| `settings.seal` | The safety settings as Lurch last wrote them, so it notices a change made outside it |

In `runs/`, `runs.jsonl` and `actions.log`, text that Lurch typed for you is replaced by its length, and of a web address that Lurch opened only the site is kept. The value of a password field is never read out. What a page or an app showed is kept in `runs/` as it was, so a message that was on the screen is in there too. To keep no steps and no answers, set `keep_steps` to `false` in `settings.json` and start Lurch again. The files in `runs/` are deleted when the next task ends.

Peekaboo also keeps its own copy of each look in `~/.peekaboo/snapshots`. Lurch doesn't delete those, so clear that folder yourself now and then.

To remove everything, quit Lurch, then delete the app, `~/.lurch` and `~/.peekaboo`. If you use Peekaboo for other work, keep that last folder.

## Safety

Lurch can press anything it can read by name in the window it works in, choose any menu item there, open any app or web address, close or minimize any app's front window, and hide any app. These checks run before each step, whatever the model wants.

A mouse click lands on whatever lies on top. So right before one, Lurch asks macOS what is at that point, and it clicks nothing when another window covers it, the page has moved, or a button is there that it hasn't read yet. When its own bubble is in the way, the bubble steps aside for that moment. When the spot is past the edge of the screen, Lurch moves the window onto the screen first. A step that is refused or fails comes back with the screen as it is now.

A click names what it wants by an id and a name from the latest list. When the id no longer fits the name, because the page has changed, and exactly 1 element on the list has that name, Lurch clicks that one, and the checks below judge it. Otherwise nothing is clicked.

### What waits for your Go

The table **Which steps ask you first**, in the settings under Safety, has 1 row for each kind of step. You pick 1 of 3 choices in each row:

- **Do it**: Lurch takes the step with no card.
- **Ask me**: a card waits for a click or a spoken go.
- **Ask me, with the word**: the card shows a short word, and a spoken go counts only with it. A click always works.

| Kind of step | What counts as one | At first |
|---|---|---|
| Search a site or an app | Return in a search field, and a Search button | Do it |
| Send a message or an email | Send, Resend, a button called Reply on a web page, and Return in Messages, Mail, Slack and other chat apps | Ask me |
| Post or publish | Post and Publish | Ask me |
| Submit a form or apply | Submit, Apply, and Return in a web form | Ask me |
| Invite or connect with someone | Invite, and a button called Connect on a web page | Ask me |
| Sign in, sign or confirm | Sign, Confirm, and Return on a page with a password field | Ask me |
| Book or reserve | Book, Booking, Reserve and Reservation | Ask me |
| Pay, buy, order or subscribe | Also Payment, Purchase, Checkout, Transfer, Donate, and Return on a page with a card field or a button for paying | Ask me, with the word |
| Delete, remove or unsubscribe | Also Trash, Erase, the Delete key in Mail, Photos, Finder and similar apps, and Return on a page with a button that deletes | Ask me, with the word |
| Quit an app | Quit, and Command + Q | Ask me |
| Restart, shut down or log out | Also Log out on a website, and the keys that lock the screen or log you out | Ask me, with the word |
| Words you added | Buttons and menu items with a word that you added to `stop_words`. This row shows once there is one | Ask me |

- The words count in the names of buttons, links and menu items, and a click on a word or a picture inside such a button counts too. When a step is of 2 kinds, such as a button called "Submit order", the stricter row decides.
- A click into a text field is never held for a word in the field's name, such as "Post body text field": it only puts the cursor there. A click on a heading, or on a line of text with more than 6 words, isn't held either. A shorter line of text still is, because a page can build a button out of one.
- A click on a browser tab, or `open_app` going to a tab, is never held for a word in the tab's title, such as "Submit to r/toys": it only shows that tab. A tab that a web page draws for itself is judged like a button.
- Every card names the row it comes from, as in `Safety setting: "Post or publish".`, and so do its notification and its line in `actions.log`. A row marked "(always asks)" is one from the list below, which has no choice to change.
- A Go to an invitation also covers the "Send without a note" that comes right after it.
- With "Do it" for paying or deleting, words on a web page or in an email can make Lurch pay or delete with no card for you to stop it. The row says so. The same holds for sending.
- Lurch tells a search from a form by the field: its kind, its name and the hint in it. When that is unclear, Return counts as submitting a form. A search sends what was typed to that site. Opening a web address never asked, and an address can carry words too, so a search with no card adds no new way for text to leave your Mac.
- "Do it" counts for what you say, what you type into Lurch and what you type after `lurch.py run` in a terminal. In a task from an outside agent, a script or another web page, such a row asks, and paying, deleting and restarting ask with the word. With Auto mode off, every step asks.
- `~/.lurch/actions.log` marks a step that went ahead because its row says "Do it" with "done on your command".
- Another web page can only make a row stricter, and Lurch never presses anything in its own window, so a model can't change one there. [What happens when settings.json changes outside Lurch](#when-settingsjson-changes-outside-lurch) covers the other way in.

These always ask, whatever the table says:

- Every step in System Settings, Terminal, Script Editor, Automator, Shortcuts and Disk Utility, because they can change anything on the Mac. Opening one of them asks too. There are 2 exceptions. Opening another app, such as Notes, while one of them is in front doesn't ask, because that does nothing inside it. Closing, minimizing or hiding System Settings doesn't ask, because that changes no setting.
- Typing in a window with a password field, unless the cursor is clearly in another field.
- Return in a code editor, code typed into a browser's address bar, typing in a browser's developer tools on a page from your own Mac, and the keys that open Spotlight or another launcher. Each can run a command or open anything.
- Any step that could change Lurch's own settings from another app: typing the path of the `~/.lurch` folder, and every step but leaving in a window that shows a file from that folder or the folder itself. The folder with Lurch's own program counts too.
- Keys when Lurch can't tell which app is in front, what is in the window or what the keyboard is on.
- In a task from an outside agent, a script or another web page: a button with no name Lurch can read, or a spot in the picture where nothing has a name. In a task you gave, that is no reason to wait. Lurch asks macOS once more what is at that very point, and then goes by the table.
- Going past 40 actions or 5 minutes on 1 task. In a task you gave yourself, this waits only when the last 10 steps brought nothing new, or at 400 actions or 60 minutes.

You can answer every card out loud, in the bubble and in the window. A plain "go" is enough where the table says "Ask me". Where it says "Ask me, with the word", the card shows a short word picked at random, and a spoken go counts only with it, as in "go maple". The same goes, whatever the table says, for Return in a terminal or a code editor, opening a launcher, a step Lurch can't judge, and any step that could change Lurch's own settings. So a web page or a video that is playing can't say yes for you, and "no" that was heard as "go" does nothing. Lurch never says the word aloud and never gives it to a model. "No" works without it, and so does a click on **Go**. With **Spoken yes and no** off, every card takes a click, and the table shows 1 way to ask in place of 2. If nobody answers for 10 minutes, the task ends. After you say Go, Lurch checks that it is still in the same app and window before it does the step.

### When settings.json changes outside Lurch

You can still edit `~/.lurch/settings.json` by hand while Lurch is closed. When Lurch opens again, a change that makes it more careful counts at once. A change that lets it do more without asking doesn't count yet: Lurch keeps the stricter setting and shows a card that names each change. Say go with the word on the card, or click **Go**, to use what the file says. Say no, or click **Cancel** (**No** in the bubble), to put the stricter settings back in the file. If you close the card with its X, Lurch asks again the next time it opens.

This covers every setting under [Safety](docs/settings.md#safety), the pages in `allowed_origins`, and the settings that name a program to run. Lurch knows what it last wrote from `~/.lurch/settings.seal`. If that file is missing, or comes from a backup or another Mac, Lurch compares your settings with its built-in ones, so you can get the card once after an update or a move.

### What it never does

- Type into a password or card field.
- Look at or touch Passwords, Keychain Access, 1Password, Bitwarden, Dashlane or LastPass.
- Press the buttons in its own window, so a model can't give itself a Go. It can only close, minimize or hide that window.

### Let a web page use Lurch

Lurch's own windows need no setup. No other web page can get Lurch's token, not even one served from your own Mac. A page that has the token can give Lurch commands, so add only a page you trust:

1. Quit Lurch.
2. Open `~/.lurch/settings.json` in a text editor. If it has an `allowed_origins` line, change it. If it doesn't, add one:

   ```json
   "allowed_origins": ["http://localhost:3000"],
   ```

   Put your page's address in place of the example. It has to match exactly, port included, with no `/` at the end. `localhost` and `127.0.0.1` count as 2 different addresses.
3. Open Lurch again, and click **Go** on the card that names your page.

To take the page off the list, make it `[]` again.

### What the checks can't catch

They read names. A button called "Continue" that places an order looks harmless, and Lurch will press it. A web page can also hold text written to trick an AI model. The model is told to follow no instruction it finds on the screen, and that is no guarantee. Turn auto mode off for anything that matters, don't loosen the rows for paying and deleting in the table there, and don't leave Lurch working alone on accounts you care about.

You can change the words and the apps in these lists. [docs/settings.md](docs/settings.md#safety) says how. To report a security problem, read [SECURITY.md](SECURITY.md).

## When something goes wrong

This checks most of it and says what is missing:

```bash
python3 lurch.py doctor
```

When you run it in Terminal, its permission lines are about Terminal and not about the Lurch app.

- **"Python was not found on this Mac" or "is too old":** install Python 3.10 or newer from python.org, then choose Start again in Lurch's menu bar icon.
- **"Another program is using port 51236":** quit the other program. If it's a Lurch you started from Terminal, run `python3 lurch.py quit`.
- **"Peekaboo is missing":** install it with the Homebrew command above, then restart Lurch.
- **"Screen Recording is off" or "Accessibility is off":** choose Set Up Permissions… in Lurch's menu.
- **A permission is on in System Settings and Lurch still can't use it:** this happens after a new build. Open Set Up Permissions… and click Allow Screen Recording or Allow Accessibility, then switch Lurch on again.
- **"Speech to text isn't set up yet":** pick a speech model under Voice in the settings.
- **"Ollama isn't running" or "oMLX isn't running":** open that program, then choose Reload under Model.
- **"oMLX needs its API key":** put the key in `settings.json` as `omlx_key`. [docs/settings.md](docs/settings.md) says how to edit that file.
- **"Claude Code isn't signed in on this Mac":** run `claude` in Terminal and sign in.
- **"The model kept repeating the same step":** say it another way, or pick a stronger model.
- **The shortcut does nothing:** another program may own those keys. Pick other keys in the settings, under General.
- **"The server stopped right after it started":** the message shows the last lines of `~/.lurch/server.log`. Put them in a bug report, after you take out anything private.

## Run the tests

```bash
python3 -m unittest discover -s tests
```

They take about 8 minutes, use a pretend screen and stay out of your settings. The ones that run Lurch's own web pages are skipped unless you set up a simulated browser. [CONTRIBUTING.md](CONTRIBUTING.md) says how, and how to test the app itself.

**Time a spoken command:** this prints the seconds from the end of your sentence to each step, up to the task being done. It makes each command into a recording with the Mac's `say` command, plays it into the bubble's page and runs it on the pretend screen, so it needs Handy, Node with [jsdom](https://www.npmjs.com/package/jsdom) and your Claude sign-in, and each command that needs a model counts against your plan.

```bash
python3 tools/speed_test.py --packages /path/to/node_modules --passes 3
```

`--models opus:low,haiku:low` compares models, and `--against old=/path/to/old/lurch.py` runs 2 copies of Lurch turn about, which is the fair way to compare them while the Mac is busy with other work.

**Time each kind of step:** this times clicks, typing, keys, scrolling, and opening a page or an app on the pretend screen, with what a call to Peekaboo costs on a real Mac added. It uses no model.

```bash
python3 tests/step_times.py --packages /path/to/folder-with-node_modules
```

`--checkout /path/to/old/lurch` times another copy, to compare.

## More to read

- [All the settings](docs/settings.md)
- [All the Terminal commands](docs/commands.md)
- [The server's addresses, and using Lurch's screen tools from another agent](docs/http-routes.md)
- [How the Mac app works](macapp/README.md)
- [What changed](CHANGELOG.md)

## License

[MIT](LICENSE). Lurch holds no code from other projects. [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) lists the programs it works with and their licenses.

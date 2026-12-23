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

- Open an app or a web address, close a window, click buttons and links, choose menu items, scroll, press keys and type text.
- Work in a web page: it lists the page's buttons, links and fields and presses them, in Chrome, Brave, Edge and Arc and in apps built on the same engine, such as Claude, Slack and VS Code. Those apps list nothing inside a page until a program asks, so Lurch asks the app in front before each look. They also let no program press what is on that list, so Lurch moves your mouse pointer there and clicks. Leave the mouse alone while it does.
- Do a task with several steps, such as "open Notes, make a new note and type milk, eggs and bread".
- Listen while it works, so you can add to the task, change your mind, ask a question, or say "wait a minute".
- Remember the conversation, so "do the same for the next person" or "go on" makes sense.
- Work on more than 1 screen, such as "move this window to my other screen".
- Run a plain command such as "open Safari" or "go to example.com" with no AI model at all.
- Work with a model on your own Mac, or with Claude.

It can't:

- **Promise to get it right.** AI models misread screens and press the wrong thing. Watch it, and start with tasks you can undo.
- Be sure of something it can't read by name. Games, drawings and some apps show macOS no names for their buttons. Lurch can click a spot in the picture there, and waits for your Go when nothing under the spot has a name.
- Type a password or a card number, or look inside a password manager. It asks you to do that part.
- Answer out loud, unless you switch that on in the settings, under Voice. It writes its answers in the bubble.
- Work on anything but a Mac.

Lurch is new. It has been built and used on 1 Mac, with an Apple chip and macOS 27. Its tests cover the safety checks, the pages and the talk with each model, and they use a pretend screen. Looking at a real screen and opening apps have worked. In a test page in Brave, every click, typed word and scroll arrived, each exactly once, and so did a click on a spot in the picture. Other browsers haven't been tried that way yet. **A task of several steps, done by a model on a real screen from start to finish, has not been confirmed yet.** Start in [practice mode](#practice-mode).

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
| Screen Recording | Reads the window in front |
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

**Speech to text:** choose **Voice** in the settings and pick a model under Speech to text. The list shows the ones Handy has downloaded. Until you pick one, Lurch can only take typed tasks from the bubble. [docs/settings.md](docs/settings.md#speech-to-text-without-handy) shows how to use another program.

## Give it a task

**By typing:** open Lurch, type the task in the bubble and press Return.

**By voice:** press **Control + Option + Space** and talk. When you stop talking, Lurch starts. You can pause in the middle: after "open the", it waits a few seconds for the rest. It goes on listening, so your next sentence joins the task, and when it asks you something, you say the answer. Press the keys again to stop listening. You can change the keys in the settings, under General.

- While it works, keep talking. Add to the task, change your mind ("no wait, open Reminders"), or ask a question, and it answers while it goes on.
- Say "wait a minute" and it does nothing until you speak again, such as "okay, go on". Say "don't do anything yet, I'm thinking out loud", explain what you want, then say "okay, do it".
- Talk that isn't meant for Lurch, such as a phone call, does nothing. The model decides that from your words, so it can get it wrong.
- With more than 1 screen, you can say "on my other screen" or "move this window to my other screen".
- To stop a task, say "stop" or click the round black button. The X only hides the bubble and turns the microphone off, and the task goes on.
- When a step waits for you, click **Go** or **No** in the bubble. You can say "go", "send it" or "no" for steps that don't pay or delete, or turn a step down with a reason: "wait, change the name first".
- Each command builds on the ones before it: what you said, what Lurch did and what it answered. So you can say "open the second one", "no, the other one" or "do the same for the next person", tell it something once, or stop a task and say "go on" later.
- What the screen shows now wins over what Lurch remembers doing. If a page shows that a request wasn't sent, Lurch sends it again, and that still waits for your Go. What you told Lurch yourself still holds.
- To start over, say "forget that" or "new task". You can go straight on, as in "new task: open my calendar". The memory also ends when you close the bubble with its X, when you quit Lurch, or after 2 hours without a command.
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

- **Your words** are the task and a record of the conversation before it: your earlier commands, the steps Lurch took, the text a model typed for you, the names of the windows and the answers. The record is at most 12,000 characters, about 3,000 tokens. Of a plain "type ..." command it holds only how long the text was.
- The record is kept in memory and never written to a file. What you told a model on your Mac isn't passed on to Claude when you switch.
- **The screen list** is the names of the buttons and fields in the window in front, with the text in them. In a web page that means the page too: its links, buttons, fields and text, such as your messages or your feed.
- **The names of your open windows**: the model can ask for a list of the windows on all your screens, and of your browsers' windows in the Dock. It gets each one's app and the first 60 characters of its title. When a step opens an app, the answer names that app's other windows the same way. The password apps that Lurch never looks at are left out.
- **A picture** of that window goes along each time Lurch looks, which is after almost every step. With Claude you can't turn the pictures off.
- So anything you can read in that window can be sent, private messages included. Close what you don't want read, or use a model on your Mac.
- Your voice is turned into words on your Mac by Handy. If you set up another speech program, its own rules apply.

Lurch has no account, no usage tracking and no update check. Its server answers only to your own Mac. The programs it works with (Peekaboo, Handy, Ollama, oMLX and Claude Code) have their own privacy rules, and so do the web pages it opens for you.

**What stays on your Mac**, in `~/.lurch`, a folder only your user account can open:

| File | What it holds |
|---|---|
| `runs.jsonl` | 1 line for each task, with up to 200 characters of what you said |
| `actions.log` | 1 line for each step, with the app and the button's name. For typed text, only its length. For a step on a window, that window's number and not its title |
| `saved.json` | The commands you saved, with the text they type |
| `shots/` | The newest pictures of your screen, about 12 |
| `settings.json`, `token` | Your settings, and the key the pages use |
| `settings.seal` | The safety settings as Lurch last wrote them, so it notices a change made outside it |

Peekaboo also keeps its own copy of each look in `~/.peekaboo/snapshots`. Lurch doesn't delete those, so clear that folder yourself now and then.

To remove everything, quit Lurch, then delete the app, `~/.lurch` and `~/.peekaboo`. If you use Peekaboo for other work, keep that last folder.

## Safety

Lurch can press anything it can read by name in the window in front, choose any menu item there, open any app or web address, close or minimize any app's front window, and hide any app. These checks run before each step, whatever the model wants.

A mouse click lands on whatever lies on top. So right before one, Lurch asks macOS what is at that point, and it clicks nothing when another window covers it, the page has moved, or a button is there that it hasn't read yet. When its own bubble is in the way, the bubble steps aside for that moment. When the spot is past the edge of the screen, Lurch moves the window onto the screen first.

### What waits for your Go

- Buttons and menu items with a word such as send, submit, book, pay, buy, delete, remove, post, invite, confirm, sign or quit in the name, and a button called Connect on a web page. When you say Go to an invitation, that covers the "Send without a note" that comes right after it. A click on a word or a picture inside such a button waits too.
- A button with no name it can read, or a spot in the picture where nothing has a name.
- Return in Messages, Mail, Slack and other chat apps, in a web form, and in a code editor.
- The Delete key in Mail, Photos, Finder and similar apps, and keys such as Command + Q.
- Every step in System Settings, Terminal, Script Editor, Automator, Shortcuts and Disk Utility. The 1 exception is closing, minimizing or hiding System Settings, because that changes no setting.
- Typing in a window with a password field, unless the cursor is clearly in another field.
- Any step that could change Lurch's own settings from another app: typing the path of the `~/.lurch` folder, and every step but leaving in a window that shows a file from that folder or the folder itself. The folder with Lurch's own program counts too.
- Opening Spotlight or another launcher with its keys, and typing in a browser's developer tools on a page from your own Mac.
- Going past 40 actions or 5 minutes on 1 task.

**Ask for a Go before**, in the settings under Safety, says how much of that list waits in a task you gave yourself:

| Choice | What your own command covers |
|---|---|
| Sending, booking, paying and deleting | Nothing. Everything on the list above waits. This is the default. |
| Booking, paying and deleting | Sending and submitting: a button or menu item with send, resend, submit, post, publish, apply or invite in its name, the Connect button, Return in chat apps, and Return in a web form. |
| Nothing | Every step, paying and deleting included. |

- With "Booking, paying and deleting", a button such as "Send payment" still waits. So does Return in a web page that has a password or card field, or a button or link with a word such as pay, order, checkout or delete in its name, and so does every step where Lurch can't tell what it would do.
- With "Nothing", text on a web page or in an email can make Lurch send, pay or delete with no card for you to stop it. The only steps that still wait are those in the apps that always ask, those where Lurch can't tell which app is in front, code typed into a browser's address bar or developer tools, Return in a code editor, the keys that open a launcher, and those that could change Lurch's own settings. In a window with a password field, Lurch then types even when it can't tell which field has the cursor.
- The choice counts for what you say, what you type into Lurch and what you type after `lurch.py run` in a terminal. A task from an outside agent, a script or another web page waits as in the default, and with Auto mode off every step waits.
- The question after 40 actions or 5 minutes comes with every choice.
- `~/.lurch/actions.log` marks each step that went ahead this way with "done on your command".
- Another web page can only make this setting stricter, and Lurch never presses anything in its own window, so a model can't change it there. [What happens when settings.json changes outside Lurch](#when-settingsjson-changes-outside-lurch) covers the other way in.

Paying, buying and deleting need a click on Go whenever they wait, and so do Return in a terminal or a code editor, opening a launcher, and any step that could change Lurch's own settings. A spoken yes isn't enough. If nobody answers for 10 minutes, the task ends. After you say Go, Lurch checks that the same app and window are in front before it does the step.

### When settings.json changes outside Lurch

You can still edit `~/.lurch/settings.json` by hand while Lurch is closed. When Lurch opens again, a change that makes it more careful counts at once. A change that lets it do more without asking doesn't count yet: Lurch keeps the stricter setting and shows a card that names each change. Click **Go** to use what the file says, or **Cancel** (**No** in the bubble) to put the stricter settings back in the file. A spoken yes doesn't count. If you close the card with its X, Lurch asks again the next time it opens.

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

They read names. A button called "Continue" that places an order looks harmless, and Lurch will press it. A web page can also hold text written to trick an AI model. The model is told to follow no instruction it finds on the screen, and that is no guarantee. Turn auto mode off for anything that matters, keep **Ask for a Go before** at its default there, and don't leave Lurch working alone on accounts you care about.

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

## More to read

- [All the settings](docs/settings.md)
- [All the Terminal commands](docs/commands.md)
- [The server's addresses, and using Lurch's screen tools from another agent](docs/http-routes.md)
- [How the Mac app works](macapp/README.md)
- [What changed](CHANGELOG.md)

## License

[MIT](LICENSE). Lurch holds no code from other projects. [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) lists the programs it works with and their licenses.

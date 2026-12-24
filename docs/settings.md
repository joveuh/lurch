# Settings

Lurch keeps its settings in `~/.lurch/settings.json`. Most people only need the settings window.

To change the file by hand, quit Lurch first, save the file, then open Lurch again. Lurch reads the file when it starts and writes it again when you change something in the window, so an edit made while it runs is lost.

If your edit lets Lurch do more without asking, Lurch keeps the stricter setting when it opens and shows a card. Answer **Go** to use your edit. This holds for the settings under [Safety](#safety), for `allowed_origins`, and for `claude_bin`, `peekaboo_bin`, `handy_bin`, `say_bin` and `transcribe_cmd`. An edit that makes Lurch more careful counts at once.

**Window** means the settings window can change it. **File** means you change it in the file.

## Who answers

| Setting | What it does | Default | Where |
|---|---|---|---|
| `source` | `local` or `claude` | `local` | Window |
| `local_model` | The oMLX or Ollama model that answers | none | Window |
| `claude_model` | `opus`, `sonnet`, `haiku`, or empty to let Claude Code pick | empty | Window |
| `claude_effort` | How long Claude thinks before each step: `low`, `medium`, `high`, `xhigh` or `max` | `low` | Window |
| `claude_auth` | `plan` (your Claude sign-in) or `api_key` | `plan` | Window |
| `local_thinking` | Lets a local model think before each step, which is slower | off | Window |
| `send_screenshots` | Gives a local model a picture as well as the list of what is on screen. Claude always gets the picture | on | Window |
| `local_runner` | `loop` (built in), or `claude-code` to run a local model through Claude Code | `loop` | File |
| `local_context` | Tokens of context asked of Ollama | 16384 | File |
| `omlx_url`, `ollama_url` | Where the model servers are | this Mac, ports 8000 and 11434 | File |
| `omlx_key` | The API key of your oMLX server, if it has one | empty | File |
| `memory_minutes` | How many minutes without a command end the conversation that a new command builds on. 0 turns the memory off | 120 | File |

## Voice

| Setting | What it does | Default | Where |
|---|---|---|---|
| `voice_path` | `app`, `handy`, or `direct` (sound straight to a local model on oMLX) | `app` | Window |
| `speech_model` | The Handy model that turns speech into words | empty | Window |
| `audio_models` | Local models you marked as taking sound | none | Window |
| `transcribe_cmd` | A command that prints the words. `{wav}` stands for the recording | empty | File |
| `transcribe_model`, `transcribe_url` | A speech server and its model. An empty address means Ollama | empty | File |
| `wake_words` | The words that make a Handy transcript a command. Capitals make no difference | `Lurch` | File |
| `speak` | Reads cards aloud: `off`, `needs` or `all` | `off` | Window |
| `shortcut` | The keys that open the bubble | `ctrl+option+space` | Window |
| `mic_quiet_minutes` | Closes the microphone after this long with nothing said | 15 | File |

`speech_model` wins over `transcribe_cmd`, and `transcribe_cmd` wins over `transcribe_model`.

## Safety

| Setting | What it does | Default | Where |
|---|---|---|---|
| `auto_mode` | Off means every step that acts asks first | on | Window |
| `step_search` | What happens with a search: `do` (no card), `ask` (a card) or `word` (a card whose spoken go needs the word on it). [What each kind of step covers](../README.md#what-waits-for-your-go) | `do` | Window |
| `step_message`, `step_post`, `step_form`, `step_invite`, `step_agree`, `step_book`, `step_quit` | The same 3 choices for sending, posting, submitting a form, inviting, signing in or confirming, booking, and quitting an app | `ask` | Window |
| `step_pay`, `step_delete`, `step_restart` | The same 3 choices for paying, for deleting, and for restarting, shutting down or logging out | `word` | Window |
| `step_own` | The same 3 choices for the words you added to `stop_words` | `ask` | Window, once you added a word |
| `voice_confirm` | A spoken "go" or "no" answers a card. Off means every card takes a click | on | Window |
| `stop_words` | Words in a button or menu name that make it ask. `invite` always does, on this list or not | 33 words, such as `send` and `pay` | File |
| `always_ask_apps` | Apps where every step asks. Closing, minimizing or hiding System Settings is the 1 exception | System Settings, terminals and 4 more | File |
| `blocked_apps` | Apps it never looks at or touches | 7 password managers | File |
| `only_apps` | When it holds names, the only apps Lurch may look at or touch | empty | File |
| `enter_sends_apps` | Apps where Return asks, because it sends. In every other app that isn't a browser, Return also asks in a field whose name has the word prompt, message, reply, chat or comment | Messages, Mail, Slack and 11 more | File |
| `enter_runs_apps` | Editors where Return asks, because it can run a command | 12 editors | File |
| `browser_apps` | Browsers: a web address opens only in one of these, and Return asks there unless a search box has the cursor | 29 browsers | File |
| `delete_asks_apps` | Apps where the Delete key asks | Mail, Photos, Finder and 5 more | File |
| `max_actions`, `max_minutes` | How much 1 command may do before it can ask whether to go on. A task from an outside agent, a script or another web page asks here. A task you gave goes on by itself while its last 10 steps (or `max_actions` steps, when that is fewer) brought a new note, new text on the screen or a new page | 40 actions, 5 minutes | File |
| `max_total_actions`, `max_total_minutes` | Where a task you gave asks even while it finds new things. A value no higher than `max_actions` or `max_minutes` turns going on by itself off for that limit | 400 actions, 60 minutes | File |

Another web page can only make one of these stricter, such as turning `auto_mode` off, even when it has the token. Setting it back takes Lurch's own window or the file.

A list in the file replaces the whole built-in list. Copy the built-in one from `DEFAULTS` in `lurch.py` first, then change it.

## Everything else

| Setting | What it does | Default | Where |
|---|---|---|---|
| `quick_commands` | Plain commands such as "open Safari" or "go to example.com" run with no model | on | Window |
| `step_aside` | A command given in the settings window goes to the app behind it | on | Window |
| `notify` | A macOS notification when a question waits for you | on | Window |
| `auto_look` | Looks at the screen again after each step | on | File |
| `own_input` | Lurch sends keys, letters, clicks and the wheel itself, which is quicker. Off, Peekaboo sends them all. A change counts from the next start | on | File |
| `steps_in_a_row` | Claude can send 2 to 5 steps in 1 answer, such as click a field, type and press Return. Each step is still checked by itself. It is off because, with it on, a sample task with a badly placed label was done 48 times out of 64, and 52 with it off | off | File |
| `keep_steps` | Keeps the steps and the answers of the newest 20 tasks in `~/.lurch/runs`. Off, the next task to end deletes them | on | File |
| `peekaboo_bin`, `claude_bin`, `handy_bin`, `say_bin` | Where those programs are | their names | File |
| `peekaboo_capture_engine` | How Peekaboo takes a picture. `auto` lets Peekaboo choose | empty | File |
| `allowed_origins` | Web pages on this Mac that may ask for the token. [How to allow one](../README.md#let-a-web-page-use-lurch) | none | File |

## Speech to text without Handy

`transcribe_cmd` can be any command that prints the words. This one uses mlx-whisper through `uv`, which downloads the model the first time:

```json
"transcribe_cmd": [
  "uv", "run", "--with", "mlx-whisper", "python", "-c",
  "import sys, mlx_whisper as m; print(m.transcribe(sys.argv[1], path_or_hf_repo=sys.argv[2])['text'])",
  "{wav}", "mlx-community/whisper-large-v3-turbo"
]
```

The recording is a WAV file with 16,000 samples a second and 1 channel. This example has not been tried with this version of Lurch.

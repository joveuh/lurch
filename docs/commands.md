# Terminal commands

The Mac app needs none of these. Run them from the repository's folder.

| Command | What it does |
|---|---|
| `python3 lurch.py doctor` | Checks what this Mac has and says what is missing |
| `python3 lurch.py app` | Starts the server and opens its page in the browser |
| `python3 lurch.py bubble` | Starts the server and shows the bubble |
| `python3 lurch.py serve` | Starts the server only |
| `python3 lurch.py run "open Notes"` | Runs 1 command and prints what happens |
| `python3 lurch.py stop` | Stops the task |
| `python3 lurch.py quit` | Stops the server |
| `python3 lurch.py models` | Lists the local models being served |
| `python3 lurch.py bench --all` | Tries every local model on a pretend screen |
| `python3 lurch.py stats` | Shows how often each model finished |
| `python3 lurch.py listen` | Starts Handy, and takes what you say as a command |
| `python3 lurch.py autostart on` | Starts the server at login. `off` undoes it |
| `python3 lurch.py mcp` | Gives the screen tools to another agent |
| `python3 lurch.py token` | Prints the server's token |

Options:

- `--dry-run` with `app`, `bubble`, `serve` or `run` starts practice mode.
- `--auto-mode off` with `app`, `bubble` or `serve` makes every step ask first. It changes the saved setting.
- `--port 36610` uses another port than 51236. `app`, `bubble`, `serve`, `stop`, `quit`, `listen` and `autostart` take it.
- `--no-open` with `app` opens no page.
- `--pick` with `bench` keeps the best model as the one in use.

`doctor` takes 1 real look at the window in front, to see that Peekaboo works. The picture stays on your Mac.

A server started from Terminal gets its macOS permissions from Terminal. In System Settings, turn on Terminal in place of Lurch.

## Use Handy to give commands from anywhere

[Handy](https://github.com/cjpais/Handy) types what you say into any app. With Lurch's hook, a sentence that starts with "Lurch" becomes a command and isn't typed.

1. Copy `handy/transcription` into a folder named `hooks` inside Handy's own data folder, `~/Library/Application Support/com.pais.handy`. Keep the file name.
2. Open the copy and check that its last line has the right path to `lurch.py`.
3. In Lurch's settings, under Voice, set Voice input to "Handy, anywhere on the Mac".
4. Say "Lurch, open Notes" while you dictate with Handy.

This hook has been tested only against a stand-in for Handy.

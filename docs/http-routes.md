# The server's addresses

The Mac app and both pages talk to a small server on `http://127.0.0.1:51236`. It listens on this Mac only, so another computer can't reach it. It also refuses a request that comes from a web page on any other site.

A route marked "token" needs the `X-Lurch-Token` header. The token is in `~/.lurch/token`, and `python3 lurch.py token` prints it. Anyone who has it can give Lurch commands, so treat it like a password.

| Route | What it does | Needs |
|---|---|---|
| `GET /voice/health` | The version, the app's name, and whether this is practice mode | nothing |
| `GET /`, `/bubble` | The settings page and the bubble's page | a page opened on its own |
| `GET /voice/token` | The token | a page listed in `allowed_origins`, which is empty until you add one |
| `GET /voice/state` | What is happening now | token |
| `GET`, `POST /voice/settings` | Reads or changes settings | token |
| `GET /voice/models` | The models oMLX and Ollama serve | token |
| `GET /voice/speech-models` | The speech models Handy knows | token |
| `GET /voice/stats`, `/voice/saved`, `/voice/activity` | The tables on the page | token |
| `POST /voice/command` | A command, typed or spoken. A spoken one can say in `spoken_ago` how many ms ago it began | token |
| `POST /voice/speech` | A recording to turn into words and run as a command | token |
| `POST /voice/words` | A recording to turn into words only. The bubble joins the parts of a sentence and sends the command itself. `X-Lurch-Spoken-Ago` says how many ms ago the part began. The answer says whether the sentence is over (`unfinished`), already holds a finished one (`whole`), should go at once (`now`), or waits because you said "hold on" (`waits`) | token |
| `POST /voice/audio` | A recording for the model itself | token |
| `POST /voice/transcript` | Words from Handy | token |
| `POST /voice/listening`, `/voice/handy/listen` | Starts or stops listening. `{"on": false, "closed": true}` to the first also ends the conversation Lurch remembers | token |
| `POST /voice/ask` | A question answered without the screen | token |
| `POST /voice/stop`, `/voice/quit` | Stops the task, or the server | token |
| `POST /voice/cards/<id>/answer`, `/voice/cards/<id>/dismiss` | Answers or closes a card | token |
| `POST /voice/saved/delete` | Forgets a saved command | token |
| `POST /internal/tool`, `/internal/session`, `/internal/session/end` | The screen tools for another agent | token, and no web page |
| `GET /app/start`, `POST /app/shortcut` | Used by the Mac app | the app's own key |

`POST /voice/settings` refuses the settings that name a program to run, the shortcut and `allowed_origins`. It also refuses a model address that isn't on this Mac. Those can be changed only in `settings.json`. A request from any page but Lurch's own can only make a setting listed under [Safety](settings.md#safety) stricter, and can't answer the card about a safety setting that was changed in the file, with a click or with words.

A card in `GET /voice/state` that waits for a Go has a `word` when a spoken go needs one, else `null`. `missed` is true once a yes came without it. `POST /voice/command`, `/voice/speech` and `/voice/transcript` then answer with `needs_word` and the card's id.

The Mac app makes a new key each time it starts and gives it to the server it starts. A server started from Terminal has no such key, so it answers 403 on both `/app/` routes.

## Give another agent the screen

Any agent that speaks MCP can use Lurch's screen tools (18, and 1 more when the Mac has 2 or more screens), behind the same safety checks. With Lurch open, run this from the repository's folder:

```bash
claude mcp add lurch-screen -- python3 "$PWD/lurch.py" mcp
```

A command you give yourself ends the other agent's turn. After you say stop, the other agent is held until you say "go on". What that agent sees on your screen goes to whatever model it uses.

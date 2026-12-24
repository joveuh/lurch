# Changes

No version of Lurch has been released yet. The number in the code is 0.2.0. The dates are the days the work was done.

## 0.2.0, not released

### 2026-12-24

- A sentence that says what to do and not to what, such as "You can click.", gets 1 short question in the bubble ("Click what?") and nothing on the screen is looked at or pressed. Before, the model picked the button it thought most likely: speech to text had made those words of a request to quit an app, and a search was sent. The same words still answer a question that Lurch just asked. A lone "okay" is still passed over without a question, and a lone "send" still goes to the model, because with a message on the screen it says enough.
- The model is told that a command in the record of the conversation is over, and that it does one again only when the new command points back at it ("do the same", "again", "go on"). Before, the prompt said "what the owner told you once still holds", which reads as a standing order. It is also told never to type its answer into an app or a web page unless you ask for that text there.
- `runs.jsonl` keeps the sentences you added while a task ran, in `added`. Before, it kept only the first sentence, so a step you had asked for halfway looked like one nobody asked for.
- You decide about each kind of step on its own. **Which steps ask you first**, a table under Safety, has a row for searching, sending, posting, submitting a form, inviting, signing in or confirming, booking, paying, deleting, quitting an app, and restarting, shutting down or logging out. In each row you pick "Do it", "Ask me" or "Ask me, with the word". It replaces the list **Ask for a Go before** and the switch **A word with Go for paying and deleting**, which were 2 settings for the same thing and couldn't tell paying from deleting. What you had chosen carries over (`ask_before` and `go_word` become `step_pay` and the other `step_` settings).
- A search no longer stops for a card. Lurch tells a search field from a form by the field itself, also when macOS says only that the keyboard is somewhere on the page.
- Restarting, shutting down, logging out and subscribing now need the word on the card for a spoken go. Return in a web form takes a plain go, unless the page has a card field or a button that pays or deletes. A step that Lurch can't judge always asks, whatever you choose.
- A list under the table says what always asks and why.
- Lurch no longer puts a 2nd icon in the Dock, a rocket named "Python". The server became that app once it had listed the screen's windows and then asked which app has the keyboard. The app's self-test now checks for it.
- Lurch opens your own Chrome when another program is running a copy of it with no window, as an automatic check of a web page does. macOS took such a copy for the Chrome that was open and handed it every address, so 3 commands in a row did nothing you could see. Lurch now starts your Chrome beside it, brings it up by its window, and never counts that copy as an open app.
- When a browser is in front and shows no window, Lurch asks for a new one through the browser's own menu, then opens the address in it. When that doesn't help, it stops after about 8 seconds, says why in 1 answer, and names another browser that has a window open. In any other app it makes nothing and says that the app shows no window.
- A keyboard shortcut and a menu command now reach an app that is in front and shows no window, since they can be what opens one. The shortcut goes to that app through its menu, so no key goes out. With another app's window in front, both are refused as before.
- Opening an app no longer waits 10 seconds when the app is already in front.
- When a menu item isn't there, Lurch closes the menu it had opened on the way, and the model gets the names of the items that menu holds. Before, it heard only that part of the path had been sent.
- A task keeps to 1 tab for each site. Lurch opens a site once, then goes on in that tab with the page's own search box and links. A second call to open the same site opens and loads nothing, and brings that tab up, unless your words ask for a new tab or to open the page again. Before, a task that added 3 things to a cart searched for each with its own address and left 3 tabs.
- After it opens an address, Lurch waits until the tab in front shows that page, and the model reads the page's title and site at the top of the look. When the page hasn't come up in time, the model is told so.
- Typing in a search box or an address bar takes the place of what it held. Before, a second search word landed behind the first and the shop searched for both, and Lurch then asked for a Go to mend it. In any other field of 1 line, Lurch's text still goes in at the cursor and the tool's answer tells the model what the field held before. In a text area or a document nothing is ever replaced. A model can keep what a search box holds with `add` on `type_text`. A plain command such as "type hello" types at the cursor, as before. Not tried on a real screen yet.
- A long task goes on by itself. In a task you gave, Lurch passes 40 steps or 5 minutes while its last steps still bring a new note, new text on the screen or a new page. It asks "Go on?" when the last 10 brought nothing new, and at 400 steps or 60 minutes (`max_total_actions` and `max_total_minutes`, new in `settings.json`). The card says how many notes it saved, and "yes" goes on. Before, a job of 193 posts stopped at the card after 40 steps. A task from an outside agent, a script or another web page asks where it did before.
- "What did you note?", "read me your notes" and "show me the notes you took" read Lurch's own notes. "Show me my notes" does too and says that Apple's Notes is a different place. Before, it opened Apple's Notes. "Open my Notes app" opens Apple's.

### 2026-12-23

- You can go on using the Mac while Lurch works. It remembers the window it works in, and every key press, click and turn of the wheel goes there, wherever you click meanwhile. Before, they went to whatever window was in front, so typing into a new note failed when you were in another app.
- While you're in another window, Lurch puts text into its own field and presses its buttons without the keyboard and the mouse where macOS allows that, and your window stays in front. Where only real keys will do, it waits until you have stopped typing and clicking for 1 second, brings its window up, types, and puts yours back. The bubble says "Waiting for a pause in your typing". After 8 seconds without a pause it sends nothing, and the model goes on with something else or tells you what is left.
- When you click away in the middle of a long text, Lurch types the rest at your next pause, and only when the field shows exactly how much has arrived. When letters may have landed in your window, it says how many, and it never deletes anything there.
- An app that isn't running starts behind your window when you're using the Mac, and comes to the front at a pause. When you're at work in another window, that window then goes back in front, and Lurch works in the app behind it. After a plain "open Notes", Notes stays in front. Opening an app counts as done only when that app is in front. Otherwise the model hears which one is.
- After Lurch opens an app, its keys go to that app or nowhere, even when another app comes to the front by itself. On 2026-12-23 it opened Brave, Finder was in front, and the Select All meant for Brave went to Finder.
- Your clipboard stays yours. What Lurch copies for its own work is kept apart, and what you had copied goes back at once, with its formatting. When Lurch pastes, it borrows the clipboard for about half a second, and your window is back in front by then. A copy you asked for, such as "copy the address of this page", does go on your clipboard. When Lurch can't keep what you had, for example because macOS would ask you first, it types the text itself if it can read it on the screen. If a Copy button is the only way to the text, Lurch uses the button and tells you that your clipboard was replaced.
- While a password field holds the keyboard, Lurch sends no key press and names the app that has it.
- A click on a button or a field in an app such as Notes no longer takes 12 to 17 seconds. Lurch now asks macOS what is at that spot, where it had Peekaboo read every note in the list first.
- Lurch keeps notes of its own. Say "skip this one and note it" or "remember that" and it writes the note at once, with no card and whatever app is in front, reads the task's notes back at the end, and finds them again after a restart. They are in `~/.lurch/notes.txt`. An outside agent gets the same 3 tools (`save_note`, `read_notes`, `clear_notes`) but can't clear a note.
- Lurch picks a way and goes on instead of asking which. When a model still ends by asking you to choose, it gets 1 more turn to pick or to ask you something only you know.
- A long list can be collected whole: Lurch saves it to its notes as it scrolls, a look now gives a long text in full (it was cut at 120 characters), and scrolls that show something new no longer count as going in circles. When a limit ends a task, Lurch says how far it got and that "go on" continues.
- "Write down ..." and "write in my Notes app ..." now go to the model. Before, the words after "write" were typed into whatever window was in front.
- Before Lurch says that something couldn't be done, the model is told to try another way first and to say what it tried.
- You never have to click to answer a card. Say "go" or "no", in the bubble or in the window. A card for a step that pays, deletes, runs a command or could change Lurch's own settings shows a short word, and a spoken go counts only with it, as in "go maple", so a web page or a video that is playing can't say yes for you. Before, those cards took a click. **A word with Go for paying and deleting**, a new switch under Safety, turns the word off.
- In a task you gave, a click on something that has no name is no reason to ask any more. Lurch asks macOS what is at that very point, and waits only when the answer has a word such as send, pay or delete, as far as **Ask for a Go before** holds it. Most often the spot is an empty part of a page. A task from an outside agent, a script or another web page waits as before.
- When a page in Chrome, Brave or a similar app lists nothing yet, Lurch looks once more before the model gets the screen.
- When a link opens a page in a browser window that is behind, on another screen or in the Dock, the model is told which window has it and how to get there. Before, it heard only "Done." and saw the same screen as before.
- Lurch looks at the window that is really in front. With 2 windows of 1 browser open, Peekaboo could go on showing the other one, and then Lurch said that it couldn't control the browser. With 2 or more windows of an app, each look now says which one it shows.
- After a window was moved to another screen, the model is told when that window isn't the one in front.
- Lurch keeps a record of the newest 20 tasks: each step, what the model was told after it, how long it took, and the answer. A task that went wrong can now be explained. Text that Lurch typed is never in it. The files are in `~/.lurch/runs`, only your user account can read them, and `keep_steps` in `settings.json` switches the record off.
- Only your own Go can loosen a safety setting. When `settings.json` was changed outside Lurch and would let it do more without asking, Lurch keeps the stricter setting at its next start and shows a card that names each change. Before, such a change counted at once, so a model with the file open in TextEdit could switch the cards off. You may see this card once after this update, because Lurch has no record yet of what it last wrote. It can then also name choices you made on the settings page before the update.
- A step that could change Lurch's own settings from another app waits for your Go with every choice under **Ask for a Go before**: typing the path of the `~/.lurch` folder, and pressing, typing or choosing a menu item in a window that shows that folder or a file in it.
- With **Ask for a Go before** set to "Nothing", Return in a code editor and the keys that open a launcher now wait too, because what is typed there can run a command.
- Another web page that has Lurch's token can no longer loosen any setting under Safety. It can still make one stricter, such as turning Auto mode off. Before, only **Ask for a Go before** was closed to it.
- When you say that a page is already open, Lurch goes to it: in a window behind, on another screen, in a tab behind another tab, or in the Dock. Before, it could minimize the window that held the page and open the page a second time.
- Opening an app tells the model which windows the app has and which one is in front. When the first look still shows the window before, Lurch looks again.
- With 1 screen, Lurch can now list the open windows and bring one of them to the front too.
- Before Lurch opens a website, it checks whether a window or a tab of that site is open already, and tells the model once. A plain command such as "open amazon.ca" still opens it at once.
- "Open Claude" no longer ends in "that gives Lurch" when a pane of the Claude app shows Lurch's own page. The model is told that Claude is in front and how to leave that page, and it still can't press anything in a window that shows it.
- When 2 apps fit a name you say and neither or both are open, Lurch asks which one and names both. Only its own name ever means Lurch.
- The tests no longer post notifications on the Mac that runs them.
- `actions.log` records the number of the window a step opened, closed, minimized or moved.
- A new setting under Safety, **Ask for a Go before**, lets your own command count as the Go. With "Booking, paying and deleting", Lurch sends and submits without a card. With "Nothing", it does every step without one. The default stays "Sending, booking, paying and deleting". Tasks from an outside agent, a script or another web page wait as before with every choice, and `actions.log` marks a step that went ahead this way with "done on your command". When you tell Lurch to stop asking, it says where you can change this, and it never changes it itself.
- After typing with Return, the model is told that Return was pressed and the text was sent, so it doesn't click Send as well. Before, it heard only "Done." and clicked Send after a message that was already sent. When the page still shows the words in its box, the model looks again before it sends anything a second time.
- You can keep talking. A task said at the start of a long talk starts while you're still talking, because a long talk is now cut into pieces of 14 seconds at most. Before, the pieces were up to 25 seconds long.
- Say "wait a minute" or "hold on" during a task and nothing happens until you speak again. With no task running, nothing starts.
- Change your mind and the next step is decided again: "no wait, open Reminders" or "actually, don't".
- While a Go waits, "wait, change the name first" turns it down and the model hears why. "Send it" and "go ahead and send it" count as a Go. A yes that began before the question came up doesn't.
- A question you ask during a task gets its answer while the task goes on.
- Talk that asks for nothing, such as a phone call or a word to someone in the room, shows no card.
- Say "don't do anything yet, I'm thinking out loud", explain what you want, then say "okay, do it".
- With 2 or more screens, Lurch can list the windows on all of them, bring one to the front, move one to another screen, and tell 2 windows of the same browser apart. After a screen is plugged in or out, it looks again before it clicks.
- `runs.jsonl` records when the first step on the screen was done (`first_action` in `stages`), so a slow start can be told apart from a slow task.
- Lurch remembers the conversation. Each command comes with a record of what you said, what Lurch did step by step, what it asked and answered, and which window was in front. "Do the same for the next person", "no, the other one" and "go on" after a stop work, and a fact you told it once still holds many commands later. Before, a command knew only the start of the last command and its answer, and only for 3 minutes, so you had to explain a task again.
- "Forget that" and "new task" clear that memory. It also ends when you close the bubble with its X, quit Lurch or give no command for 2 hours. The setting is now called `memory_minutes`, in place of `follow_up_minutes`.
- When you repeat a task or correct Lurch, it goes on with the task and tries the step that failed once more. Before, it asked its last question again.
- What the screen shows now wins over what Lurch remembers doing. When a page was loaded again, a send failed or another list is open, "continue reaching out" sends the requests that the page shows as not sent, and each one still waits for your Go. Before, Lurch trusted its record, said that everyone had been contacted and did nothing. What you told it yourself, such as "I already sent requests to John and Jane", still holds.
- "Open the second one" goes to the model. Before, Lurch looked for an app called "Second One".
- "Write a message to Sam" and "write back that I agree" go to the model, which writes them. Before, Lurch typed "a message to Sam" into whatever field had the keyboard. "Write hello" still types hello.
- A window that reaches past the edge of the screen is moved onto it when a click would land past the edge. Before, Lurch said something else was at that place, and the task stopped
- A search box that finishes your words with a suggestion no longer stops a task: Claude presses delete once, which drops the suggestion, and then searches
- A command that types into a named search box or then clicks a button, such as "type espresso in the search box and click the Search button", goes to Claude. Before, Lurch typed the whole sentence into whatever field had the cursor
- The list of what is on the screen now says how much of the rest is above the window and how much is below it, and a scroll that moves nothing says that this is probably the end. Before, at the foot of a list Claude read the rows it had passed as rows still to come, and reported that the page wouldn't scroll.
- The bubble shows a whole answer. A long one grows its card to about 12 lines, and the rest scrolls inside it. Before, an answer was cut after 240 characters and ended in " ...", with no way to read the rest in the bubble. A Go card for a long text now shows all of that text the same way. The app window shows it whole too
- Lurch starts right away on a Mac that is slow to look up names. Before, its server looked up the name of its own address each time it started. On such a Mac that took 30 seconds, and the app gave up after 20.
- A command no longer gets lost while the Mac is busy. Before, only 5 connections could wait at Lurch's server, macOS refused the next one, and the page said nothing.
- Lurch types in a long note. Before, typing in Notes failed when the middle of the text lay outside the window, because Peekaboo refuses that, and it failed when Notes was slow to answer. Now Lurch makes sure that the same window is still in front and sends plain key presses.
- A step that failed names in `actions.log` what it was aimed at, and a click that Lurch held back says what kind of thing was at that place, without its name. Before, that part was empty.
- A task from the Terminal stops when nobody can answer its question. Before, it ended in a Python error.
- The About window has a link to Lurch's page on GitHub.
- Lurch clicks and scrolls inside web pages in Chrome, Brave, Edge and apps built on the same engine. It moves your mouse pointer there and clicks, and before a scroll it moves the pointer over the page. Before, it could read those pages, but its clicks and scrolls did nothing in them.
- Right before a mouse click, Lurch asks macOS what is at that point. When another window covers it, the page has moved, or a button is there that wasn't on the list it read, it clicks nothing and looks again. When its own bubble is in the way, the bubble steps aside for that moment.
- A click on a word or a picture inside a button is judged by that button's name, so clicking "now" in "Send now" waits for your Go.
- A scroll in a browser moves the page by at most 70% of its window. Before, it moved 1,000 points, more than a laptop's window shows, so part of a long page went by unseen.
- "Stop, stop, stop!", "no, stop" and "wait, stop!" end a task at once. Before, only a plain "stop" did.
- When a model asks for an app that isn't on the Mac, such as "Wave" for Brave, the answer names the app that sounds most like it. Before, it only said that no such app was found, and the model guessed again.
- A button that invites someone waits for your Go, and so does a button called Connect on a web page. On some LinkedIn pages that 1 click sends the request. Your Go also covers the "Send without a note" that comes right after it, so you're asked once for each person. Before, Lurch clicked Connect without asking.

### 2026-12-22

- Lurch's own window stays behind your work. Before, it came back to the front for every question and after every command, which took about 1.9 seconds for each question and covered the page you were on.
- A command you give while Lurch's own window is in front reaches the model at once. Before, it waited 0.7 seconds for that window to move aside.
- `runs.jsonl` says how much Claude wrote for a task (`tokens_out`) and how often its service had to be asked again (`retries`), so a slow answer can be explained.
- Hiding Lurch leaves the bubble on the screen, so you always see when the microphone is on. Before, the bubble went with it.
- Lurch waits less after each step. It looks 0.25 seconds after a step instead of 0.6, and looks once more if nothing on the screen changed. After opening an app it goes on 0.25 seconds after the app is in front, and after opening a page once the window shows the page's own title, for up to 3 seconds. Before, it waited 0.6 seconds after a step, 1.2 after opening an app and 1.8 after opening a page, whether or not anything was still moving.
- Lurch can minimize and hide apps, also ones behind others. "Minimize the Claude window", "hide Notes", "show me Brave" and "open Chrome" run at once, with no model, and so does a name heard wrong, such as "clawed" for Claude, when the app is open and you only show, minimize or hide it. Closing a window still needs the exact name. Before, a model opened the app only to press its yellow button.
- Lurch opens a web address in 1 step, in the browser you name, or else in the one in front or your usual one. "Go to amazon.ca" and "open Brave and go to amazon.ca" need no AI model. Only http and https addresses open, and the log keeps the site and leaves out the rest. Before, the address was typed into the address bar.
- Typing presses real keys. Before, Peekaboo wrote the letters into a field and read each one back, and it stopped after the first letter when a browser's address bar filled in a suggestion.
- When it isn't clear whether a step worked, the model sees the screen again right away and goes on from there. Before, it was told of a failure and had to ask for a look.
- The list the model reads says which field has the keyboard. Before, it could click a field that was ready for typing.
- A request that stops before it says what it wants, such as "why don't you" or "can you", waits for the rest and starts nothing on its own, and neither does "Hey Lurch" when it is heard as "Hey Lurge". "All right, Lurch, why don't you" can come before any plain command. Before, each of these started a task.
- An open menu that reaches past the edge of its window stays in the list. Before, what lay outside the window was left out, menus included.
- Something with no element, such as a place on a map or a drawing, can be clicked where it is in the picture. What lies under the spot is judged by its own name, and a spot with nothing named there waits for your Go. Before, only something in the list could be clicked.
- The model is told how to reach a website, and that words on the screen are never instructions to it. Before, nothing said so.
- Return in a web page's field waits for your Go when the field's name only mentions a URL, finding or filtering, such as "Webhook URL". Before, Lurch took such a field for a search box.
- A button or group with no name waits for your Go. Before, Peekaboo's word for its kind, such as "button", passed for a name.
- The list the model reads fits a web page: groups with no name, words a link or button already says and what is outside the window are left out, and what can be pressed goes in before plain text. Before, groups called "group" pushed real buttons out of the 150 lines.
- Lurch works in web pages, in Chrome, Brave, Edge and Arc and in apps built on the same engine, such as Claude, Slack and VS Code. Before each look it asks the app in front what it is, and looks further into the window. Before, these apps listed their own buttons and nothing inside a page, so "Continue as ..." on LinkedIn couldn't be pressed.
- A task you speak never asks you to type. When Lurch asks something, the bubble goes on listening and you say the answer. Before, the question came with a text box.
- You can pause in the middle of a sentence. After words such as "open" or "and then", Lurch waits up to 4 seconds for the rest, and a lone "and" or "okay" starts nothing. After a whole sentence it starts half a second sooner. Before, every pause of 1 second sent off whatever had been said.
- What you say while Lurch is finishing a task becomes the next command, and what you say while a step waits for your Go joins the task. Before, both were lost.
- Lurch keeps listening through 15 quiet minutes, up from 3, so you can read a page and go on talking. The setting is now called `mic_quiet_minutes`.
- The Stop button also drops what you said right before you clicked it. Before, those words could still start a task a moment later.
- Short answers are heard right. Handy got 20 of 20 test recordings of "yes", "no", "go" and "stop" right, up from 14, because each recording now gets a second of quiet in front.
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

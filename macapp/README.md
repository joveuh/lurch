# The desktop app

A Mac app that starts the server in `lurch.py`, shows the bubble at the top of the screen, holds the shortcut and opens the settings page in a window of its own. Its name, bundle ID, program name and settings folder come from `identity.json` at the repo root. A `homepage` address in that file, when there is one, becomes a link in the About window. Below, `<name>` is the name in that file and `<program>` is its `executable`.

## Build

`bash install.sh` at the repo root builds the app and installs it. This only builds it:

```bash
bash macapp/build.sh
```

The last line it prints is the path of the app, `macapp/build/<name>.app`. It needs Apple's command line tools (`swiftc`, `iconutil`, `codesign`) and `python3`. The app holds its own copy of `lurch.py` and `web/`, so build again after a change to either.

`bash macapp/build.sh --print-identity` says which app ID and signature a build would use, and builds nothing.

### The app ID

The app ID is what macOS calls the bundle ID. The build takes the first of these:

1. `LURCH_BUNDLE_ID`, when it is set.
2. `bundle_id` from `identity.json` with `.test` added, in a linked git worktree.
3. `bundle_id` from `identity.json`.

The same ID goes into `Info.plist` and into the app's own copy of `identity.json`. The file in the repository is not changed. Keep only 1 copy of the app with the real ID on a Mac, because macOS can give a permission to one copy and reopen another.

### The signature

The build takes the first of these:

1. `SIGN_IDENTITY="<certificate name>"`, when it is set.
2. The certificate named `Lurch Local Signing`, when the keychain has it.
3. Ad hoc, with no certificate.

This makes the `Lurch Local Signing` certificate in your login keychain. Run it once. It does nothing when the certificate is already there:

```bash
bash macapp/make-signing-certificate.sh
```

macOS ties a permission to the app's signature requirement. For an ad hoc build that is a hash of the exact build, so **every rebuild loses the 3 permissions below**, and the setup window opens again to walk you through them. With a certificate the requirement is the app ID and the certificate, which stay the same from 1 build to the next.

## Self-test

It opens nothing on screen and starts the server in practice mode only. It prints 1 line per check, starting with PASS, FAIL or SKIP, and exits 0 when nothing failed. It needs an empty test folder and a free port, and it refuses the real settings folder and port 51236.

```bash
LURCH_HOME="$(mktemp -d)" "macapp/build/<name>.app/Contents/MacOS/<program>" --self-test --port <free port>
```

## Pictures of the native windows

This draws every step of the setup window, the small card, the About window and the menu bar icon to PNG files, in light and in dark. It shows nothing on screen and asks macOS for nothing. The states in the pictures are made up.

```bash
"macapp/build/<name>.app/Contents/MacOS/<program>" --snapshot <folder>
```

## What the app does when it opens

1. It looks for a server that is already running on port 51236. If there is one, it asks whether to stop it and start its own.
2. It finds Python 3.10 or newer and starts the server from inside the app. The server's output goes to `server.log` in the settings folder. If the server can't start, 1 alert says why and shows the last lines of that log.
3. It loads the bubble and turns on the saved shortcut.
4. On the first launch, and on any launch where Screen Recording or Accessibility is off, it opens the setup window. In practice mode it doesn't, because practice mode needs no permission.
5. Otherwise it shows the bubble with its text line ready and the microphone off. Opening the app again shows the bubble again. The X, or Escape, hides it, and the app keeps running. Drag it anywhere; it stays there the next time the app opens, and a double-click puts it back at the top centre.

The app's own menu at the top of the screen, while the app is in front, and the icon in the menu bar, which is there all the time, hold the same 6 commands: About `<name>` (the version, what the app does and its license), Settings… (Command + Comma), Set Up Permissions…, Move the Bubble Back to the Top, Restart `<name>` and Quit `<name>`. The menu bar icon also shows which model answers and starts listening. Quitting the app stops the server it started.

The menu bar icon is `macapp/icon/MenuBarIcon.pdf`. A build without that file shows a stock waveform.

`--practice` starts the server in practice mode, where nothing on screen is touched. `--port N` uses another port.

macOS says no to a new shortcut when a macOS shortcut that is switched on uses the keys, or when another program holds them exclusively. Most programs don't hold their keys exclusively and macOS gives no way to find them. In that case the keys work in this app and stop working in the other program while this app is open.

## The setup window

It walks through the 3 permissions the app needs, 1 step each: Screen Recording, Accessibility and Microphone. Open it any time with Set Up Permissions… in either menu.

- Each step says what the permission is for, shows whether it is on, and has a drawing of the page in System Settings with the switch to click. The page names are read from macOS, so they match the Mac it runs on.
- **Allow Screen Recording** and **Allow Accessibility** do the whole job with 1 click. When macOS says no to this copy and to a newly started one, the app first runs `tccutil reset ScreenCapture <bundle ID>` or `tccutil reset Accessibility <bundle ID>`. That makes macOS forget the answer it holds for this app ID, so a row left by another build goes away, and it touches no other app. Then the app asks macOS once. macOS shows its own message, and the button Open System Settings in that message opens the page. If the reset fails, the app opens the page itself and asks nothing.
- After that click the button says **Open System Settings**. It opens the page and brings it to the front, and it never resets or asks again until the app is opened again. So macOS's message comes at most once per permission and launch.
- A small card stays beside System Settings and says what to switch on. It waits until System Settings is in front, so that it stays off macOS's message. If the app isn't in the list, drag the icon on the card into it. The card can be dragged and closed.
- No app can see where a switch stands in System Settings. The window shows what macOS answers: Off, On, or On after a restart. It asks inside the app twice a second and through a newly started copy once a second, and it goes to the next step by itself when a permission turns on.
- After Screen Recording, macOS asks to quit and reopen the app. Click Quit & Reopen, or Restart `<name>` in the window. The app comes back to the same step. Restart always opens the same copy.
- When other copies of the app are on the Mac, the window says how many and where, because macOS can give a permission to one copy and reopen another. **Show in Finder** shows them, and the Trash button moves them to the Trash, never the copy that is running. While there are any, the window says to click Later and then Restart `<name>`.
- When another build had the permission, the step says so. macOS treats a build without a signing certificate as a new app, so the permission has to be given again.
- **It still says Off** shows after the first click. It opens 3 things to check: the switch, other copies, and how to remove the app from the list and drag it back in.
- A 6th step, Key Presses, shows only when macOS allows clicks and still refuses key presses. Its button asks macOS at most once per launch too, and resets nothing.
- The last step shows the shortcut, a sentence to try, and whether a model, a speech model and Peekaboo are there.

What it remembers is in `setup.json` in the settings folder: whether setup was finished, the step to come back to, and which build had each permission and where that build was.

`setup.log` beside it gets 1 line per event, with the time, the permission and what happened: each launch with this copy's path and code hash, the other copies, each click and what it did, each change in what macOS answers, and each restart. It stays under 200 KB and holds no setting and no token.

## The 3 permissions by hand

Use these steps if the setup window doesn't help. Move the app to the folder it will stay in, and open it from there first.

1. **Screen Recording**, so it can read the screen. Open System Settings > Privacy & Security > Screen & System Audio Recording. Turn on `<name>` in the first list, under "Screen & System Audio Recording". If it isn't in the list, click the + button and pick the app.
2. **Accessibility**, so it can click and type. Open System Settings > Privacy & Security > Device Control and Data Access, which older versions of macOS call Accessibility. Turn on `<name>`, or add it with the + button.
3. **Microphone**, so it can hear a task. Press the shortcut once and click Allow when macOS asks. To change it later, open System Settings > Privacy & Security > Microphone. The app is in that list only after it has asked once.

Choose Restart `<name>` in its menu after turning on the first 2.

If a permission doesn't work after a rebuild, select `<name>` in the Screen Recording list and in the Accessibility list, remove it with the - button, and add the new build with the + button.

The first time the app has to ask macOS which app is in front, macOS may also ask to let it control System Events. Click Allow.

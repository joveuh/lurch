# Lurch's icon

The mark is 2 bars of a voice that grow into a mouse pointer: a voice moves the pointer. The bars are 5 and 9 points tall and the pointer's left edge is 13, so the pointer is the next bar.

`make_icon.swift` draws everything here. No other file holds the shapes.

| File | What it is | How it is made |
|---|---|---|
| `MenuBarIcon.pdf` | The menu bar icon: vector, black on clear, 18 by 18 points | `swift macapp/icon/make_icon.swift --menu-bar` |
| `alternates/sound-arcs-push-the-pointer.pdf` | A mark that was not chosen, same format | The same command |
| `alternates/voice-wave-runs-through-the-pointer.pdf` | A mark that was not chosen, same format | The same command |
| The app icon | 10 PNG files, from 16 to 1024 pixels | `macapp/build.sh` runs `swift macapp/icon/make_icon.swift <folder that ends in .iconset>` |

The app should load `MenuBarIcon.pdf` as a template image, so macOS colours it for a light or a dark menu bar.

## Colours in the app icon

- The background goes from `#23272F` at the top to ink, `#0E1014`, at the bottom.
- The voice bars are signal green, `#9BF25C`.
- The pointer is white, `#FFFFFF`.

## Use an alternate instead

1. In `make_icon.swift`, change `let chosen = barsGrowIntoPointer` to `let chosen = soundArcsPushPointer` or `let chosen = waveRunsThroughPointer`.
2. In the same file, replace the whole `chosenAt16Pixels` value with `let chosenAt16Pixels: Mark? = nil`.
3. Run `swift macapp/icon/make_icon.swift --menu-bar`, then `bash macapp/build.sh`.

## If you change the shapes

Keep the straight edges on whole numbers. The menu bar icon is drawn at 18 and 36 pixels, and 1 unit of the mark is 1/32 of the app icon, so whole numbers land on whole pixels and stay sharp.

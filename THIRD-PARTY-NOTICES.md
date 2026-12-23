# Other people's software

## Inside this repository and the built app

Nothing. The Python code uses only Python's standard library. The Mac app uses only Apple's own frameworks. The web pages load no library, no font and no file from the internet. The icons in the web pages and the app icon are drawn in this repository's own code. The native windows also show SF Symbols, which macOS supplies and which are not copied into this repository.

## Programs Lurch starts or talks to

You install these yourself, and each one has its own license. The licenses were read from each project's own page on 2026-12-22.

| Program | What Lurch uses it for | License |
|---|---|---|
| [Peekaboo](https://github.com/openclaw/Peekaboo) | Reads the screen, clicks and types | MIT |
| [Ollama](https://github.com/ollama/ollama) | Runs a local model | MIT |
| [oMLX](https://github.com/jundot/omlx) | Runs a local model | Apache 2.0 |
| [Handy](https://github.com/cjpais/Handy) | Turns speech into words | MIT |
| [Claude Code](https://github.com/anthropics/claude-code) | Answers with Claude | Anthropic's commercial terms |
| [mlx-whisper](https://github.com/ml-explore/mlx-examples) | Turns speech into words, if you set it up | MIT |

The models you run have licenses of their own. Read the page of a model before you use it.

Lurch also uses programs that come with macOS or with Apple's command line tools, such as `osascript`, `lsappinfo`, `sips`, `afconvert`, `say` and `swiftc`.

## Used only by some of the tests

| Package | License |
|---|---|
| [jsdom](https://github.com/jsdom/jsdom) | MIT |
| [React and React DOM](https://github.com/react/react) | MIT |
| [esbuild](https://github.com/evanw/esbuild) | MIT |

`web/react/` holds optional parts for a React page. They import `react`, and Lurch itself doesn't use them.

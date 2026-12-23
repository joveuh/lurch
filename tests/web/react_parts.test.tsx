// Renders the React parts in jsdom against a live sidecar.
// usage: node <bundled file> <base-url> <page-origin>
import { JSDOM } from 'jsdom'
import assert from 'node:assert/strict'

const base = process.argv[2]
const pageOrigin = process.argv[3]
const dom = new JSDOM('<!doctype html><div id="root"></div>', { url: pageOrigin + '/', pretendToBeVisual: true })
const g = globalThis as any
g.window = dom.window
g.document = dom.window.document
Object.defineProperty(g, 'navigator', { value: dom.window.navigator, configurable: true })
g.IS_REACT_ACT_ENVIRONMENT = false
// A browser on the owner's page sends its Origin by itself; Node has to be told.
const realFetch = globalThis.fetch
let tokenFetches = 0
g.fetch = (url: string, opts: RequestInit = {}) => {
  if (String(url).endsWith('/voice/token')) tokenFetches++
  return realFetch(url, { ...opts, headers: { ...(opts.headers as object), Origin: pageOrigin } })
}

const React = await import('react')
const { createRoot } = await import('react-dom/client')
const { VoiceClient, VoiceCards, ModelSourceSwitch, useVoice } = await import('./src/index')

const waitFor = async <T,>(what: string, fn: () => T | Promise<T>, ms = 30000): Promise<T> => {      // room for a slow Mac
  const end = Date.now() + ms
  for (;;) {
    const value = await fn()
    if (value) return value
    if (Date.now() > end) throw new Error('timed out waiting for ' + what + '\n' + document.body.innerHTML.slice(0, 1500))
    await new Promise((r) => setTimeout(r, 25))
  }
}
const $ = (sel: string) => document.querySelector(sel) as HTMLElement | null
const $$ = (sel: string) => [...document.querySelectorAll(sel)] as HTMLElement[]
const click = (node: Element) => node.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true }))
const byText = (text: string) => $$('button').find((b) => b.textContent === text)

const client = new VoiceClient(base)            // no token given: it must ask the sidecar for it
function App() {
  const { state, offline } = useVoice(client)
  if (!state) return <p id="loading">{offline ? 'offline' : 'loading'}</p>
  return (
    <>
      <VoiceCards client={client} state={state} />
      <ModelSourceSwitch client={client} state={state} />
    </>
  )
}
createRoot($('#root')!).render(<App />)

// 1. the token handshake works from a page on the allowed list, once
await waitFor('the first state', () => $('[aria-label="Model source"]'))
assert.equal(tokenFetches, 1)
assert.equal($('[aria-label="Lurch messages"]'), null)        // idle and no cards: nothing on screen

// 2. the model switch shows one grouped list and names the server that is off
await waitFor('the model list', () => $$('optgroup').length === 2)
assert.deepEqual($$('optgroup').map((g) => (g as HTMLOptGroupElement).label), ['oMLX', 'Ollama'])
assert.equal(($$('optgroup')[1].querySelector('option') as HTMLOptionElement).textContent, "Ollama isn't running")
assert.equal(($$('select')[0] as HTMLSelectElement).value, 'omlx|qwen-test')

// 3. a spoken command: one status line with Stop, then a card that waits for Go
await client.command('send the note', 'page')
const confirm = await waitFor('a confirm card', () => $('[data-kind=confirm]'))
assert.match(confirm.textContent!, /Click "Send" in Notes\?/)
assert.equal($('[role=status]')!.textContent, 'Waiting for your Go')
assert.ok(byText('Stop'))
assert.equal($$('[data-kind]').length, 1)

// 4. Go, then the answer, then X
click(byText('Go')!)
const answer = await waitFor('the answer', () => $('[data-kind=answer]'))
assert.match(answer.textContent!, /Sent the note\./)
await waitFor('Stop to go away', () => !byText('Stop'))
assert.equal($('[role=status]'), null)
click(answer.querySelector('[aria-label="Close this message"]')!)
await waitFor('the card to close', () => $$('[data-kind]').length === 0)

// 5. cancel on a confirmation blocks the step
await client.command('delete the note', 'page')
await waitFor('a confirm card', () => $('[data-kind=confirm]'))
click(byText('Cancel')!)
await waitFor('the model to say it stopped', () => $('[data-kind=answer]')?.textContent?.includes('left the note alone'))

// 6. settings save through the same client
const auto = $$('input[type=checkbox]')[0] as HTMLInputElement
assert.equal(auto.checked, true)
click(auto)
await waitFor('auto mode off', async () => (await client.state()).settings.auto_mode === false)
await waitFor('the words to follow', () => document.body.textContent!.includes('Every click and keystroke asks you first.'))
click(byText('Claude (Max plan or API key)')!)
await waitFor('the switch to Claude', async () => (await client.state()).settings.source === 'claude')
await waitFor('the model list to hide', () => $$('optgroup').length === 0)

console.log('react parts: all checks passed')
process.exit(0)

// Drives the speech picker, the shortcut field and the message about a missing permission of web/app.html in jsdom
// against a live server.
// usage: node settings_page.test.mjs <base-url> <which>      (the Python test starts the sidecar and says which part)
import { JSDOM } from 'jsdom'
import assert from 'node:assert/strict'

const [base, which, appKey] = process.argv.slice(2)
const waitFor = async (what, fn, ms = 30000) => {      // a slow Mac needs the room; a pass never waits for it
  const end = Date.now() + ms
  for (;;) {
    const value = await fn()
    if (value) return value
    if (Date.now() > end) throw new Error('timed out waiting for ' + what)
    await new Promise((r) => setTimeout(r, 25))
  }
}

// `handlers`, when given, are the desktop app's message handlers
const load = async (handlers) => {
  const dom = await JSDOM.fromURL(base + '/', {
    runScripts: 'dangerously',
    pretendToBeVisual: true,
    beforeParse(window) {
      window.fetch = (url, opts) => fetch(new URL(url, base), opts)
      if (handlers) window.webkit = { messageHandlers: handlers }
    },
  })
  const { document } = dom.window
  const $ = (sel) => document.querySelector(sel)
  const $$ = (sel) => [...document.querySelectorAll(sel)]
  const click = (node) => node.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true }))
  const settings = async () => (await fetch(base + '/voice/settings', { headers: { 'X-Lurch-Token': dom.window.eval('TOKEN') } })).json()
  await waitFor('the page to connect', () => $('#sub').textContent !== 'Connecting.')
  const open = (name) => {
    click($(`[data-section=${name}]`))
    assert.equal($('#s-' + name).hidden, false)
  }
  return { dom, document, $, $$, click, open, settings }
}

async function speech() {
  const { dom, $, $$, click, open, settings } = await load()
  open('voice')
  await waitFor('the list', () => $$('#speech-model option').length === 2)
  assert.deepEqual($$('#speech-model option').map((o) => o.textContent), ['No Handy model picked', 'Parakeet v2 (695 MB)'])
  assert.equal($('#stt-note').textContent, 'Nothing turns speech into words yet.')
  assert.equal($('#stt-install').hidden, true)
  assert.equal($('#stt-all').textContent, 'Show all 4 models')
  assert.equal($('#stt-rest').hidden, true)
  click($('#stt-all'))
  assert.equal($('#stt-rest').hidden, false)
  assert.equal($('#stt-all').textContent, 'Hide the list')
  assert.equal($('#stt-all').getAttribute('aria-expanded'), 'true')
  assert.ok($('#stt-rest').textContent.includes('download it in Handy, under Settings, then Models.'))
  assert.deepEqual($$('#stt-list th').map((th) => th.textContent), ['Model', 'Size', 'On this Mac', 'Handy recommends'])
  assert.deepEqual($$('#stt-list tbody tr').map((tr) => [...tr.children].map((td) => td.textContent)), [
    ['Parakeet v2', '695 MB', 'Installed', ''],
    ['Many', '100 MB', 'Not installed', 'Yes'],
    ['Unified English', '697 MB', 'Not installed', 'Yes'],
    ['Zeta', '100 MB', 'Not installed', ''],
  ])
  $('#speech-model').value = $$('#speech-model option')[1].value
  $('#speech-model').dispatchEvent(new dom.window.Event('change', { bubbles: true }))
  await waitFor('the choice to save', () => $('#stt-note').textContent.startsWith("Handy's Parakeet v2 model"))
  assert.ok((await settings()).speech_model.endsWith('parakeet-v2-Q8_0.gguf'))
  dom.window.close()
}

async function nothingDownloaded() {
  const { dom, $, open } = await load()
  open('voice')
  await waitFor('the install sentence', () => !$('#stt-install').hidden)
  assert.equal($('#stt-install').textContent,
    'Handy has no speech model yet, so download Unified English (697 MB) in Handy, under Settings, then Models.')
  assert.equal($('#speech-model').disabled, true)
  assert.equal($('#stt-all').textContent, 'Show all 3 models')
  dom.window.close()
}

const press = (dom, code, mods = {}) => {
  const event = new dom.window.KeyboardEvent('keydown', { code, key: code, bubbles: true, cancelable: true, ...mods })
  dom.window.document.querySelector('#shortcut-change').dispatchEvent(event)
  dom.window.document.querySelector('#shortcut-change').dispatchEvent(
    new dom.window.KeyboardEvent('keyup', { code, key: code, bubbles: true, cancelable: true }))
  return event
}

// inside the desktop app: a stand-in window.webkit.messageHandlers.voiceApp takes the messages
async function shortcutInTheApp() {
  const posted = [], asked = []
  const { dom, $, $$, click, open } = await load({
    voiceApp: { postMessage: (m) => posted.push(JSON.parse(JSON.stringify(m))) },
    lurch: { postMessage: (m) => asked.push(JSON.parse(JSON.stringify(m))) },
  })
  const took = () => posted.splice(0)
  const caps = () => $$('#shortcut-keys kbd').map((k) => k.textContent)
  const keys = () => $('#shortcut-keys').getAttribute('aria-label')
  const says = () => $('#shortcut-result').textContent
  const IDLE = 'Opens the bubble and starts listening.'
  assert.equal($('#title').textContent, 'General')         // the settings window opens on General the first time

  // the permissions: 1 button that asks the app for its setup window, and no written steps
  assert.equal($('#setup').hidden, false)
  assert.equal($('#setup').textContent, 'Set Up Permissions…')
  assert.equal($('#permission-steps').hidden, true)
  click($('#setup'))
  assert.deepEqual(asked, [{ action: 'openSetup' }])

  assert.deepEqual(caps(), ['Control', 'Option', 'Space'])
  assert.equal(keys(), 'Control + Option + Space')
  assert.equal($('#shortcut-change').hidden, false)
  assert.equal($('#shortcut-change').textContent, 'Change')
  assert.equal(says(), IDLE)
  press(dom, 'KeyK', { ctrlKey: true })                    // not waiting for keys yet: nothing is sent
  assert.deepEqual(took(), [])

  click($('#shortcut-change'))
  assert.deepEqual(took(), [{ type: 'captureShortcut', on: true }])
  assert.equal($('#shortcut-keys').textContent, 'Press the new keys')
  assert.deepEqual(caps(), [])
  assert.equal($('#shortcut-change').textContent, 'Cancel')
  press(dom, 'ControlLeft', { ctrlKey: true })
  press(dom, 'Tab', { ctrlKey: true })
  assert.ok(says().startsWith("That key can't be used."))
  press(dom, 'Space')
  assert.ok(says().startsWith('Hold Control, Option, Command or Shift'))
  assert.deepEqual(took(), [])
  press(dom, 'Escape')
  assert.deepEqual(took(), [{ type: 'captureShortcut', on: false }])
  assert.equal(says(), 'Nothing changed.')
  assert.equal(keys(), 'Control + Option + Space')

  click($('#shortcut-change'))
  const event = press(dom, 'Space', { ctrlKey: true, shiftKey: true })
  assert.equal(event.defaultPrevented, true)
  assert.equal($('#status').textContent, '')               // Space didn't start the page's own microphone
  assert.deepEqual(took(), [{ type: 'captureShortcut', on: true }, { type: 'captureShortcut', on: false },
                            { type: 'setShortcut', shortcut: 'ctrl+shift+space' }])
  assert.equal(says(), 'Checking Control + Shift + Space.')

  // refused: the reason is shown, and the old shortcut stays
  const reason = 'macOS already uses Command + Space for Spotlight. Pick other keys.'
  dom.window.voiceAppShortcutResult({ ok: false, shortcut: 'ctrl+option+space', reason })
  assert.equal(says(), reason)
  assert.ok($('#shortcut-result').classList.contains('refused'))
  assert.equal(keys(), 'Control + Option + Space')

  // accepted: the app saves it through its own route, then tells the page
  const res = await fetch(base + '/app/shortcut', { method: 'POST', body: JSON.stringify({ shortcut: 'ctrl+shift+space' }),
                                                    headers: { 'X-Lurch-App-Key': appKey } })
  dom.window.voiceAppShortcutResult(await res.json())
  assert.equal(says(), IDLE)
  assert.equal($('#shortcut-keys').closest('.row').querySelector('.saved-mark').textContent, 'Saved')
  assert.equal(keys(), 'Control + Shift + Space')
  await new Promise((r) => setTimeout(r, 200))             // the server's next state agrees
  assert.deepEqual(caps(), ['Control', 'Shift', 'Space'])

  // the modifiers are always written in 1 order
  for (const [code, mods, chord] of [['KeyK', { shiftKey: true, metaKey: true, altKey: true, ctrlKey: true }, 'ctrl+option+cmd+shift+k'],
                                     ['F12', { metaKey: true }, 'cmd+f12'], ['Digit7', { altKey: true }, 'option+7']]) {
    click($('#shortcut-change'))
    press(dom, code, mods)
    assert.deepEqual(took().at(-1), { type: 'setShortcut', shortcut: chord })
  }

  // looking away, clicking somewhere else, or opening another section ends the wait
  click($('#shortcut-change'))
  dom.window.dispatchEvent(new dom.window.Event('blur'))
  assert.deepEqual(took().map((m) => m.on), [true, false])
  click($('#shortcut-change'))
  $('#sub').dispatchEvent(new dom.window.MouseEvent('pointerdown', { bubbles: true }))
  assert.deepEqual(took().map((m) => m.on), [true, false])
  click($('#shortcut-change'))
  open('safety')
  assert.deepEqual(took().map((m) => m.on), [true, false])
  dom.window.close()
}

async function shortcutInABrowser() {
  const { dom, $, open } = await load()
  open('general')
  assert.equal($('#setup').hidden, true)                   // no app to ask: the steps are written out
  assert.equal($('#permission-steps').hidden, false)
  assert.equal($('#shortcut-keys').getAttribute('aria-label'), 'Control + Option + Space')
  assert.equal($('#shortcut-change').hidden, true)
  assert.equal($('#shortcut-result').textContent, 'The shortcut is changed in the desktop app.')
  assert.equal(dom.window.voiceAppShortcutResult, undefined)
  dom.window.close()
}

// a message about a missing permission: the server sends its words with and without the way to the menu
const permissionCard = async (dom) => {
  const state = await (await fetch(base + '/voice/state', { headers: { 'X-Lurch-Token': dom.window.eval('TOKEN') } })).json()
  const card = state.cards.find((c) => c.setup)
  assert.ok(card, 'the server holds a message about a missing permission')
  assert.ok(card.text.includes('menu') && !card.setup.includes('menu'))
  return card
}
const setupButtons = ($$) => $$('#cards .card.error .acts button').filter((b) => b.textContent === 'Set Up Permissions…')

// inside the desktop app the message has a button, so it does not send the owner to the menu
async function permissionInTheApp() {
  const asked = []
  const { dom, $, $$, click } = await load({
    voiceApp: { postMessage: () => {} },
    lurch: { postMessage: (m) => asked.push(JSON.parse(JSON.stringify(m))) },
  })
  const card = await permissionCard(dom)
  await waitFor('the message', () => $('#cards .card.error .text'))
  assert.equal($('#cards .card.error .text').textContent, card.setup)
  assert.equal($('#permissions-note').textContent, card.setup)
  assert.equal(setupButtons($$).length, 1)
  click(setupButtons($$)[0])
  assert.deepEqual(asked, [{ action: 'openSetup' }])
  dom.window.close()
}

// a browser has no button, so the message keeps the way to the menu
async function permissionInABrowser() {
  const { dom, $, $$ } = await load()
  const card = await permissionCard(dom)
  await waitFor('the message', () => $('#cards .card.error .text'))
  assert.equal($('#cards .card.error .text').textContent, card.text)
  assert.equal($('#permissions-note').textContent, card.text)
  assert.equal(setupButtons($$).length, 0)
  dom.window.close()
}

// "Ask for a Go before" on the Safety page, and the notes around it, which have to agree with the level
async function askBefore() {
  const { dom, $, open, settings } = await load()
  open('safety')
  const select = $('#ask-before'), auto = $('#auto')
  const change = (node) => node.dispatchEvent(new dom.window.Event('change', { bubbles: true }))
  const pick = async (level) => {
    select.value = level
    change(select)
    await waitFor(level + ' to be saved', async () => (await settings()).ask_before === level)
    await waitFor('the page to show it', () => select.value === level && !select.disabled)
  }
  assert.equal($('label[for=ask-before]').textContent, 'Ask for a Go before')
  assert.deepEqual([...select.options].map((o) => [o.value, o.textContent]), [
    ['sending', 'Sending, booking, paying and deleting'], ['paying', 'Booking, paying and deleting'], ['nothing', 'Nothing']])
  assert.equal(select.value, 'sending')
  assert.equal($('#ask-note').textContent, 'Every step that sends, submits, books, pays or deletes waits for your Go.')
  assert.match($('#auto-note').textContent, /stops before anything that sends, submits, books, pays or deletes/)
  assert.equal($('#confirm-note').textContent, 'Say go or no to answer a card.')
  const word = $('#go-word'), voice = $('#voice-confirm')
  assert.ok(word.checked)
  assert.match($('#word-note').textContent, /pays, deletes, runs a command or could change Lurch's own settings, the card shows a word/)
  word.checked = false
  change(word)
  await waitFor('the word to be off', async () => (await settings()).go_word === false)
  await waitFor('its note', () => $('#word-note').textContent.startsWith('Off. A plain go answers every card'))
  word.checked = true
  change(word)
  await waitFor('the word to be on again', async () => (await settings()).go_word === true)
  voice.checked = false
  change(voice)
  await waitFor('both notes', () => word.disabled && $('#confirm-note').textContent === 'Off. Every card takes a click.')
  voice.checked = true
  change(voice)
  await waitFor('spoken answers to be on again', () => !word.disabled)
  await pick('paying')
  await waitFor('its note', () => $('#ask-note').textContent
    === 'Your command is the Go for sending and submitting. Booking, paying and deleting still wait for you.')
  assert.match($('#auto-note').textContent, /stops before anything that books, pays or deletes/)
  await pick('nothing')
  await waitFor('its note', () => $('#ask-note').textContent.includes('with no card for you to stop it'))
  assert.match($('#auto-note').textContent, /does nearly every step by itself/)
  assert.doesNotMatch($('#auto-note').textContent + $('#confirm-note').textContent, /stops before/)
  auto.checked = false
  change(auto)
  await waitFor('the select to be off', () => select.disabled)
  assert.equal(select.value, 'nothing')
  assert.equal($('#ask-note').textContent, 'This counts only while Auto mode is on.')
  assert.equal($('#auto-note').textContent, 'Off. Every click and keystroke asks you first.')
  dom.window.close()
}

// a card about the settings belongs to no task, so a running one doesn't look held up by it
async function cardAboutSettings() {
  const { dom, $ } = await load()
  const bubble = (await JSDOM.fromURL(base + '/bubble', {
    runScripts: 'dangerously',
    pretendToBeVisual: true,
    beforeParse(window) { window.fetch = (url, opts) => fetch(new URL(url, base), opts) },
  })).window.document
  const label = () => bubble.querySelector('#label').textContent, foot = () => $('#foot-says').textContent
  const post = (path, body) => fetch(base + path, { method: 'POST', body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', 'X-Lurch-Token': dom.window.eval('TOKEN') } })
  const idle = () => label() === 'Control computer' && foot() === 'Needs your Go' && bubble.querySelector('.card.confirm')
  await waitFor('the card on both pages', idle)
  await post('/voice/command', { text: 'read the headline', via: 'mic' })
  await waitFor('the title in the bubble', () => label() === 'Read the headline')
  await waitFor('the task in the window', () => foot() === 'Working')
  await post('/voice/stop', {})
  await waitFor('the card to be what is left', idle)
}

const parts = { askBefore, cardAboutSettings, speech, nothingDownloaded, shortcutInTheApp, shortcutInABrowser, permissionInTheApp, permissionInABrowser }
await parts[which]()
console.log('settings page: all checks passed')
process.exit(0)

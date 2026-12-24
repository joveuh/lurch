// Drives web/bubble.html, the bubble over the screen, in jsdom against a live server with real status events.
// usage: node bubble_page.test.mjs <base-url> <file the stand-in speech-to-text reads>
import { JSDOM } from 'jsdom'
import assert from 'node:assert/strict'
import { writeFileSync } from 'node:fs'

const [base, saidFile] = process.argv.slice(2)
let dom
const waitFor = async (what, fn, ms = 30000) => {      // a slow Mac needs the room; a pass never waits for it
  const end = Date.now() + ms
  for (;;) {
    const value = await fn()
    if (value) return value
    if (Date.now() > end) throw new Error('timed out waiting for ' + what + '; label is "' + dom.window.document.querySelector('#label').textContent + '"')
    await new Promise((r) => setTimeout(r, 20))
  }
}

const sizes = []
const asked = []                  // what the page asked of the desktop app besides the window's size
const mic = { starts: 0, stops: 0, onSentence: null, onSpeaking: null }
let release
const held = new Promise((r) => { release = r })
const LATE = 300                 // ms: every "microphone off" the page sends reaches the server this late
const NEWS = 100                 // ms: and every state the page waits for reaches it this late, as on a slow Mac
const HOLD = { talking: 900, unfinished: 700 }      // ms: shorter than the page's own, so the test doesn't sit and wait
const sent = []                  // the commands the page sent, in order
let heard = 0                    // how many recordings have come back as words
const switched = []             // every "microphone on" and "off" the page sent, in order
dom = await JSDOM.fromURL(base + '/bubble', {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = async (url, opts) => {
      if (String(url).includes('/voice/state') && !window.__released) await held      // "Connecting" until the first answer
      if (String(url).includes('/voice/listening') && opts.body.includes('false')) await new Promise((r) => setTimeout(r, LATE))
      if (String(url).endsWith('/voice/command')) sent.push(JSON.parse(opts.body))
      if (String(url).endsWith('/voice/listening')) switched.push(JSON.parse(opts.body))
      const answer = await fetch(new URL(url, base), opts)
      if (String(url).endsWith('/voice/words')) heard += 1
      if (String(url).includes('since=')) await new Promise((r) => setTimeout(r, NEWS))
      return answer
    }
    window.lurchHold = HOLD
    window.webkit = { messageHandlers: { lurchSize: { postMessage: (m) => sizes.push(m) }, lurch: { postMessage: (m) => asked.push(m) } } }
    window.lurchMicFactory = async (onSentence, onSpeaking) => {
      mic.starts += 1
      mic.onSentence = onSentence
      mic.onSpeaking = onSpeaking
      return () => { mic.stops += 1 }
    }
  },
})
const { document } = dom.window
const $ = (sel) => document.querySelector(sel)
const $$ = (sel) => [...document.querySelectorAll(sel)]
const click = (node) => node.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true }))
const token = () => dom.window.eval('TOKEN')
const api = async (method, path, body) => {
  const res = await fetch(base + path, { method, headers: { 'X-Lurch-Token': token(), 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
  return res.json()
}
const label = () => $('#label').textContent
const mode = () => $('#bubble').dataset.mode
const shown = (el) => !el.hidden
const escape = () => (document.activeElement || document.body).dispatchEvent(new dom.window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
// The X that closes the whole bubble, in whatever state it is in: exactly 1 is on screen, and it is never see-through.
const closer = (state) => {
  const found = [$('#close'), $('#hide')].filter((b) => !b.closest('[hidden]'))
  assert.equal(found.length, 1, `${state}: ${found.length} close buttons are on screen`)
  assert.equal(found[0].getAttribute('aria-label'), 'Close the bubble')
  const style = dom.window.getComputedStyle(found[0])
  assert.ok(style.opacity === '' || style.opacity === '1', `${state}: the close button is see-through`)
  return found[0]
}
// What the window is told about dragging: every button is a control, and the shapes around them drag.
const checkPlaces = (state) => {
  const last = sizes.at(-1)
  const buttons = $$('button').filter((b) => !b.closest('[hidden]')).length
  const inputs = $$('input').filter((i) => !i.closest('[hidden]'))
  const typed = inputs.filter((i) => i.value).length
  assert.equal(last.controls.length, buttons + typed, `${state}: a button is missing from the list of controls`)
  assert.equal(last.fields.length, inputs.length - typed, `${state}: the empty text fields`)
  assert.equal(last.shapes.length, $$('.mark, .pill, .line, .card').filter((n) => !n.closest('[hidden]')).length, `${state}: the shapes that drag`)
  assert.ok(last.shapes.length >= 1)
}
const looksClosable = (state) => { closer(state); checkPlaces(state) }
const say = async (text) => {
  const before = heard
  writeFileSync(saidFile, text)
  mic.onSentence([new Float32Array(8000).fill(0.2)], 16000)
  await waitFor('"' + text + '" to be heard', () => heard === before + 1)
}
const pause = (ms) => new Promise((r) => setTimeout(r, ms))

// 1. connecting, until the server has answered
assert.equal(label(), 'Connecting')
assert.equal(mode(), 'connecting')
assert.equal(shown($('#pill')), true)
looksClosable('connecting')
release(); dom.window.__released = true

// 2. idle: 1 input line with a microphone, no mark, and nothing on screen until the shortcut
await waitFor('the idle line', () => mode() === 'idle')
assert.equal(shown($('#line')), true)
assert.equal($('#text').placeholder, 'Control computer')
assert.equal(shown($('#markwrap')), false)
assert.equal(shown($('#pill')), false)
assert.ok($('#mic').getAttribute('aria-label').startsWith('Listen'))
assert.equal(sizes.at(-1).visible, false)                                  // the window stays hidden
assert.equal(sizes.at(-1).keys, false)

// 2b. opening the app shows the line, ready to type in, with the microphone off; its X and Escape hide it again
for (const hide of [() => click(closer('the text line')), escape]) {
  $('#text').blur()
  dom.window.lurchOpen()
  assert.equal(sizes.at(-1).visible, true)
  assert.equal(sizes.at(-1).keys, true)
  assert.equal(document.activeElement, $('#text'))
  assert.equal(shown($('#line')), true)
  assert.equal(mic.starts, 0)
  looksClosable('the text line')
  hide()
  await waitFor('the bubble to hide', () => sizes.at(-1).visible === false)
}

// 3. the shortcut: the bubble opens and the microphone starts, and the pill says Listening
await dom.window.lurchHotkey()
await waitFor('Listening', () => label() === 'Listening' && mic.starts === 1)
assert.equal(mode(), 'listening')
assert.equal(shown($('#by')), true)
assert.equal($('#by').textContent, 'qwen-test')                             // which model answers
assert.equal(shown($('#markwrap')), true)
assert.equal(shown($('#stop')), true)
assert.equal($('#stop').getAttribute('aria-label'), 'Stop')
looksClosable('Listening')
assert.equal(sizes.at(-1).visible, true)
assert.equal(sizes.at(-1).keys, false)                                     // it never asks for the keyboard while listening
assert.ok(Number.isFinite(sizes.at(-1).width) && Number.isFinite(sizes.at(-1).height))     // jsdom has no layout: real sizes are checked on a screenshot
assert.equal((await api('GET', '/voice/state')).listening, true)
// a mouse click on something under the bubble: its window is told to step aside, and nothing else about it changes
const settled = sizes.at(-1)
assert.equal(settled.aside, false)
dom.window.eval('state.bubble_aside = true; tellWindow()')
assert.deepEqual({ ...sizes.at(-1) }, { ...settled, aside: true })
dom.window.eval('state.bubble_aside = false; tellWindow()')
assert.deepEqual(sizes.at(-1), settled)
// the 2 closes just before it were sent late, and neither may end the listening that was asked for after them
await new Promise((r) => setTimeout(r, 2 * LATE + 200))
assert.equal(label(), 'Listening', 'a close that arrived late ended the listening')
assert.equal((await api('GET', '/voice/state')).listening, true)

// 4. speaking dims the mark
mic.onSpeaking(true)
await waitFor('the mark to dim', () => $('#mark').classList.contains('dim'))
mic.onSpeaking(false)
await waitFor('the mark to wake', () => !$('#mark').classList.contains('dim'))

// 5. a task starts: Working, then the task's title once it has looked at the screen
await api('POST', '/voice/command', { text: 'find a contour pillow', via: 'mic' })
await waitFor('Working', () => label() === 'Working')
assert.equal(mode(), 'working')
looksClosable('Working')
await waitFor('the title', () => label() === 'Find a contour pillow')
assert.equal(mode(), 'titled')
looksClosable('a title')
assert.equal($('#by').textContent, 'qwen-test')
assert.ok(label().split(' ').length <= 5)

// 6. sound during the run takes nothing off the bubble: the task's name and the running step stay, with a small mark beside
const heardMark = () => !$('#ear').hasAttribute('hidden')
assert.equal(heardMark(), false)
mic.onSpeaking(true)
await waitFor('the hearing mark', () => heardMark() && $('#mark').classList.contains('dim'))
assert.equal(label(), 'Find a contour pillow')
assert.equal(mode(), 'titled')
mic.onSpeaking(false)
await waitFor('the hearing mark to go', () => !heardMark())
// under the name, the step that runs now, as the server says it
dom.window.eval('window.__state = state; take({ ...state, status: "Clicking Add to cart", cards: [] })')
assert.equal($('#step').textContent, 'Clicking Add to cart')
assert.equal(shown($('#step')), true)
assert.equal(label(), 'Find a contour pillow')
mic.onSpeaking(true)
assert.equal($('#step').textContent, 'Clicking Add to cart', 'sound replaced the step')
assert.equal(heardMark(), true)
looksClosable('a running step')
mic.onSpeaking(false)
// the desktop app is told where not to be, and that nothing waits yet
const placed = { task: 'abc', avoid: [40, 50, 60, 20], window: [0, 30, 800, 600] }
dom.window.eval(`take({ ...state, place: ${JSON.stringify(placed)} })`)
assert.deepEqual(JSON.parse(JSON.stringify(sizes.at(-1).place)), { ...placed, beside: false })
dom.window.eval('take(window.__state)')

// 7. a sentence joins the run
await say('only the ones under 40 dollars')
await waitFor('the sentence to join', async () => (await api('GET', '/voice/state')).run.heard === 1)

// 8. the step that waits for a Go shows its question with Go and No in the bubble
await waitFor('the Go question', () => label() === 'Waiting for your Go')
assert.equal(mode(), 'waiting')
assert.equal(shown($('#step')), false)                                     // nothing runs while it waits
assert.equal(sizes.at(-1).place.beside, true)                              // and it goes beside the window
const card = await waitFor('the card', () => $$('.card.confirm')[0])
assert.equal(card.querySelector('.text').textContent, 'Click "Send" in Notes?')
assert.equal(card.querySelector('.setting').textContent, 'Safety setting: "Send a message or an email".')      // under the text
assert.equal(card.querySelector('.note').textContent, 'Click, or say \u201cgo\u201d or \u201cno\u201d.')
assert.deepEqual($$('.card.confirm button[data-reply]').map((b) => b.textContent), ['Go', 'No'])
assert.equal(sizes.at(-1).visible, true)
assert.equal(sizes.at(-1).keys, false)                                     // a Go is clicked or spoken, never typed
looksClosable('a waiting Go')

// 8b. closing it there turns the microphone off, and neither stops the task nor answers its question
click(closer('a waiting Go'))
await waitFor('the bubble to hide', () => sizes.at(-1).visible === false)
await waitFor('the microphone to close', () => mic.stops === 1)
await waitFor('listening to be off', async () => !(await api('GET', '/voice/state')).listening)
const left = await api('GET', '/voice/state')
assert.equal(left.running, true)
assert.equal(left.cards.filter((c) => c.waiting).length, 1)
await new Promise((r) => setTimeout(r, 300))
assert.equal(sizes.at(-1).visible, false)                                  // the same question does not bring it back
await dom.window.lurchHotkey()                                              // the shortcut does, and listens again
await waitFor('the question again', () => sizes.at(-1).visible === true && mode() === 'waiting' && mic.starts === 2)
click($$('.card.confirm button[data-reply]')[0])

// 9. the run ends, its answer shows under the pill, and the microphone is still open
await waitFor('the answer', () => $$('.card.answer').length === 1)
assert.equal($('.card.answer .text').textContent, 'Sent it.')
assert.equal(shown($('#step')), false)
assert.equal(sizes.at(-1).place.beside, true)                              // the answer shows beside the window too
assert.equal(sizes.at(-1).place.task, '')
assert.equal(label(), 'Listening')
assert.equal(mic.stops, 1)
looksClosable('an answer')

// 9b. a card for deleting shows a word. "Go" alone doesn't count, the card says so, and the word may come after a pause
await say('Delete the note.')
const deletes = await waitFor('the delete card', () => $('.card.confirm'))
assert.equal(deletes.querySelector('.text').textContent, 'Click "Delete" in Notes?')
const word = (await api('GET', '/voice/state')).cards.find((c) => c.waiting).word
assert.match(word, /^[a-z]{5,7}$/)
assert.equal(deletes.querySelector('.note').textContent, `Say \u201cgo ${word}\u201d or \u201cno\u201d. You can click too.`)
assert.deepEqual($$('.card.confirm button[data-reply]').map((b) => b.textContent), ['Go', 'No'])
await new Promise((r) => setTimeout(r, 500))                                // a Go said before the card can be read isn't about it
await say('Go.')
await waitFor('the card to ask for the word', () => $('.card.confirm .note').textContent.startsWith('That yes didn\u2019t have the word. Say '))
assert.equal((await api('GET', '/voice/state')).run.joined, 0)              // and no model hears of it
await say('Go.')
await say(word + '.')
await waitFor('the note to be deleted', () => $$('.card.answer').some((c) => c.textContent.includes('Deleted it.')))
assert.ok(!sent.slice(-1)[0].text.includes('Delete'))
click([...$$('.card.answer')].find((c) => c.textContent.includes('Deleted it.')).querySelector('.x'))
await waitFor('its answer to close', () => $$('.card.answer').length === 1)

// 10. "thanks, you can stop" closes the microphone, and the bubble goes back to 1 input line
await say('Thanks, you can stop.')
await waitFor('the idle line', () => mode() === 'idle' && mic.stops === 2)
assert.equal(shown($('#by')), false)
assert.equal(shown($('#line')), true)
assert.equal(sizes.at(-1).keys, true)                                      // now a click on the line may take the keyboard
assert.equal((await api('GET', '/voice/state')).listening, false)

// 11. the line takes a typed task too
$('#text').value = 'say something'
$('#line').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }))
await waitFor('the typed task to start', async () => (await api('GET', '/voice/state')).run.text === 'say something')
await waitFor('it to finish', async () => !(await api('GET', '/voice/state')).running)

// 12. the stop button and the close X end the listening and hide the bubble
await dom.window.lurchHotkey()
await waitFor('Listening again', () => label() === 'Listening' && mic.starts === 3)
click($('#stop'))
await waitFor('the microphone to close', () => mic.stops === 3)
const pressed = dom.window.lurchHotkey()
dom.window.eval('take({ ...state, listening: true })')                      // a state from before the click arrives late, as on a slow Mac
await pressed
await waitFor('Listening a third time', () => label() === 'Listening' && mic.starts === mic.stops + 1)
Object.assign(mic, { starts: 4, stops: 3 })                                // that state may have opened it once more, for a moment
click(closer('Listening'))
await waitFor('the bubble to hide', () => sizes.at(-1).visible === false)
await waitFor('listening to be off', async () => !(await api('GET', '/voice/state')).listening)
await waitFor('the microphone to close again', () => mic.stops === 4)

// 12a. closed while the microphone is still starting up: it is let go the moment it is ready. An older state that says
// "listening" can arrive after the close and before the close has reached the server, and it changes nothing.
const quickMic = dom.window.lurchMicFactory
let micReady
dom.window.lurchMicFactory = async (...args) => {
  const stop = await quickMic(...args)
  await new Promise((r) => { micReady = r })
  return stop
}
await dom.window.lurchHotkey()
await waitFor('the microphone to start up', () => mic.starts === 5 && micReady)
click(closer('a microphone that is starting up'))
dom.window.eval('state.listening = true')                                  // the older state
micReady()
await new Promise((r) => setTimeout(r, 0))                                 // well before the close reaches the server
assert.equal(mic.stops, 5, 'the bubble is closed and its microphone is open')
await waitFor('the server to hear of the close', async () => !(await api('GET', '/voice/state')).listening)
assert.deepEqual([mic.starts, mic.stops], [5, 5])
dom.window.lurchMicFactory = quickMic

// the shortcut twice at once, before the server has answered the first: the bubble ends up closed and silent
await Promise.all([dom.window.lurchHotkey(), dom.window.lurchHotkey()])
assert.equal((await api('GET', '/voice/state')).listening, false)
assert.equal(sizes.at(-1).visible, false)
assert.deepEqual([mic.starts, mic.stops], [5, 5])

// 12a2. a task that was spoken is spoken to all the way: its question has no box to type in, and the microphone stays open
const latest = async () => (await api('GET', '/voice/state')).run
const ended = (command) => waitFor(command + ' to end', async () => {
  const now = await api('GET', '/voice/state')
  return now.run.text === command && !now.running
})
const clear = async () => {
  for (const c of (await api('GET', '/voice/state')).cards) await api('POST', `/voice/cards/${c.id}/dismiss`, {})
  await waitFor('no cards', () => $$('.card').length === 0)
}
await dom.window.lurchHotkey()
await waitFor('Listening for a spoken task', () => label() === 'Listening' && mic.starts === 6)
await clear()
await say('ask me something')
await waitFor('the spoken task\'s question', () => $$('.card.question').length === 1)
assert.equal($$('.card.question input, .card.question .acts').length, 0, 'a spoken task asks for typing')
assert.equal(label(), 'Listening')                                          // it says that it hears, not that it waits
assert.equal(mode(), 'listening')
assert.equal(sizes.at(-1).keys, false)                                     // and never takes the keyboard
looksClosable('a spoken question')
await say('blue')
await ended('ask me something')
await waitFor('its answer', () => $$('.card.answer').length === 1)
assert.equal($('.card.answer .text').textContent, 'You said blue.')
assert.deepEqual(sent.slice(-2).map((c) => [c.text, c.via]), [['ask me something', 'mic'], ['blue', 'mic']])
assert.ok(sent.at(-1).speech_seconds > 0)
assert.equal(label(), 'Listening')

// with the bubble closed, the question comes back with a button that opens the microphone, and still nothing to type in
await clear()
await say('ask me something')
await waitFor('the task to start', async () => (await api('GET', '/voice/state')).running)
click(closer('a spoken task'))
const speak = await waitFor('the button to answer', () => $$('.card.question .acts button')[0])
assert.equal(sizes.at(-1).visible, true)
assert.equal(label(), 'Waiting for your answer')
assert.equal(speak.textContent, 'Speak your answer')
assert.equal($$('.card.question input').length, 0)
assert.equal(sizes.at(-1).keys, false)
looksClosable('a spoken question with the microphone off')
click(speak)
await waitFor('the microphone to open again', () => label() === 'Listening' && mic.starts === 7)
assert.equal($$('.card.question .acts').length, 0)
await say('blue')
await ended('ask me something')

// 12a3. a pause in the middle of a sentence: the pieces go out as 1 command, once the sentence is whole
await clear()
let before = sent.length
await say('Please find')
await say('something and')
await pause(HOLD.unfinished / 2)
assert.equal(sent.length, before, 'half a sentence was sent')
await say('then stop talking about it')
await waitFor('the whole sentence', () => sent.length === before + 1)
assert.equal(sent.at(-1).text, 'Please find something and then stop talking about it')
await ended(sent.at(-1).text)

// the rest never comes: what was said goes out as it is, after the wait
before = sent.length
await say('All right. Open')
await pause(HOLD.unfinished / 2)
assert.equal(sent.length, before)
await waitFor('half a sentence, after the wait', () => sent.length === before + 1)
assert.equal(sent.at(-1).text, 'All right. Open')
await ended('All right. Open')

// speaking again before the words are worked out: they wait for the rest, and a knock on the desk ends that wait
before = sent.length
mic.onSpeaking(true)
await say('open Safari')
await pause(HOLD.talking / 3)
assert.equal(sent.length, before, 'words were sent while the owner was still talking')
await say('and go to the news')
mic.onSpeaking(false)
await waitFor('both parts', () => sent.length === before + 1)
assert.equal(sent.at(-1).text, 'open Safari and go to the news')
await ended('open Safari and go to the news')

// but not for ever: with noise that never ends, a whole sentence goes out all the same
before = sent.length
mic.onSpeaking(true)
await say('what time is it')
await waitFor('the sentence, over the noise', () => sent.length === before + 1)
mic.onSpeaking(false)
await ended('what time is it')

// a lone "and" is no command, and a stop doesn't wait behind words that are held
before = (await latest()).id
await say('And')
await pause(HOLD.unfinished + 300)
assert.equal((await latest()).id, before, '"And" ran as a command')
await say('go to the')
await say('stop')
await waitFor('the microphone to close on "stop"', () => mode() === 'idle' && mic.stops === 7)
assert.equal(sent.at(-1).text, 'stop')
await pause(HOLD.unfinished + 300)
assert.equal((await latest()).id, before, 'the words before the stop still ran')

// closing the bubble drops what was held
await dom.window.lurchHotkey()
await waitFor('Listening once more', () => label() === 'Listening' && mic.starts === 8)
before = sent.length
await say('open the')
click(closer('held words'))
await pause(HOLD.unfinished + 300)
assert.equal(sent.length, before, 'words were sent after the bubble was closed')
await clear()

// and so does the stop button, for words that are still being worked out when it is clicked
await dom.window.lurchHotkey()
await waitFor('Listening before the stop button', () => label() === 'Listening' && mic.starts === 9)
before = sent.length
const late = say('open Safari')
click($('#stop'))
assert.equal(mic.stops, 9, 'the microphone is still open after the stop button')
await late
await pause(300)
assert.equal(sent.length, before, 'words were sent after the stop button')
await waitFor('the stop to reach the server', async () => !(await api('GET', '/voice/state')).listening)
await clear()

// 12a4. the cutter: half a second of quiet ends a piece, the piece is handed over before "not speaking" is said, and a
// short word counts only while a task runs
const pieces = (loudFor, shortest) => {
  const log = [], rate = 48000, size = 4096
  const cut = dom.window.lurchBubble.sentenceCutter(rate, (c) => log.push(['piece', c.length]), (on) => log.push(['speaking', on]), shortest)
  const feed = (seconds, level) => { for (let at = 0; at < seconds; at += size / rate) cut(new Float32Array(size).fill(level)) }
  feed(1, 0.001); feed(loudFor, 0.2); feed(0.4, 0.001)
  const early = log.length
  feed(0.3, 0.001)
  return { early, log: log.map(([what, value]) => what === 'piece' ? what : what + ' ' + value) }
}
assert.deepEqual(pieces(1), { early: 1, log: ['speaking true', 'piece', 'speaking false'] })
assert.deepEqual(pieces(0.25).log, ['speaking true', 'speaking false'])
assert.deepEqual(pieces(0.25, () => 0.2).log, ['speaking true', 'piece', 'speaking false'])

// 12b. closed during a task: the task goes on, and the bubble comes back by itself with its question
await api('POST', '/voice/command', { text: 'ask me something', via: 'typed' })
await waitFor('Working', () => mode() === 'working' && sizes.at(-1).visible === true)
click(closer('Working'))
assert.equal(sizes.at(-1).visible, false)
await waitFor('the question to bring it back', () => sizes.at(-1).visible === true)
assert.equal(mode(), 'waiting')
assert.equal((await api('GET', '/voice/state')).listening, false)          // it comes back without the microphone
const question = await waitFor('the question', () => $$('.card.question input')[0])
assert.equal(sizes.at(-1).keys, true)                                      // so an answer can be typed
looksClosable('a question')
question.focus()
question.value = 'blue'
question.dispatchEvent(new dom.window.Event('input', { bubbles: true }))
checkPlaces('a half-typed answer')
escape()                                                                   // Escape while answering hides it too
assert.equal(sizes.at(-1).visible, false)
assert.equal((await api('GET', '/voice/state')).running, true)
dom.window.lurchOpen()
const again = await waitFor('the question again', () => $$('.card.question input')[0])
assert.equal(again.value, 'blue')                                          // what was typed is still there
again.focus()
again.dispatchEvent(new dom.window.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
await waitFor('the question to go', () => $$('.card.question').length === 0)
click(closer('Working'))                                                   // closed again before the end
await waitFor('the end of the task to bring it back', () => sizes.at(-1).visible === true && $$('.card.answer').length === 1)
assert.equal($('.card.answer .text').textContent, 'You said blue.')
assert.equal(mode(), 'idle')
looksClosable('an answer under the text line')
click(closer('an answer under the text line'))
await waitFor('the answer to be put away', async () => sizes.at(-1).visible === false && !(await api('GET', '/voice/state')).cards.length)

// 13. a microphone that is refused says so in the pill and leaves listening off
dom.window.lurchMicFactory = async () => { throw new Error('denied') }
await dom.window.lurchHotkey()
await waitFor('the refusal', () => label() === 'Microphone is off for Lurch.')
looksClosable('the microphone message')
assert.equal(shown($('#setup')), true)
assert.equal($('#setup').textContent, 'Set Up Permissions…')
click($('#setup'))
assert.deepEqual(asked.map((m) => m.action), ['openSetup'])
await waitFor('listening to be off', async () => !(await api('GET', '/voice/state')).listening)
await waitFor('the page to hear of it too', () => dom.window.eval('state.listening') === false)
// a second refusal starts the message's time on screen again: the first one's timer is called off
const cleared = []
const clearTimer = dom.window.clearTimeout.bind(dom.window)
dom.window.clearTimeout = (id) => { cleared.push(id); clearTimer(id) }
await dom.window.lurchHotkey()
await waitFor('the second refusal', () => label() === 'Microphone is off for Lurch.' && cleared.some((id) => id > 0))
assert.equal($$('.pill').length, 1)
click(closer('the microphone message'))
assert.equal(sizes.at(-1).visible, false)

// 14. a permission that is off: 2 commands in a row end in 1 message, and its button asks the app for the setup window
const errors = async () => (await api('GET', '/voice/state')).cards.filter((c) => c.kind === 'error')
const fails = async (command) => {
  const before = (await api('GET', '/voice/state')).run.id
  await api('POST', '/voice/command', { text: command, via: 'typed' })
  await waitFor(command + ' to fail', async () => {
    const now = await api('GET', '/voice/state')
    return now.run.id !== before && !now.running
  })
  return (await errors()).at(-1)
}
dom.window.lurchOpen()
const first = await fails('control computer')
assert.match(first.text, /choose "Set Up Permissions…" in Lurch's menu/)    // the server's words still say where to go
await waitFor('the message', () => $$('.card.error').length === 1)
const second = await fails('control computer')
assert.notEqual(second.id, first.id)
assert.equal((await errors()).length, 1)
await new Promise((r) => setTimeout(r, 100))
assert.equal($$('.card').length, 1)                                          // 1 message, not 2 boxes one above the other
assert.equal($('.card.error .text').textContent, "Accessibility is off for Lurch, so it can't click or type.")
assert.deepEqual($$('.card.error .acts button').map((b) => b.textContent), ['Set Up Permissions…'])
asked.length = 0
click($('.card.error .acts button'))
assert.deepEqual(asked.map((m) => m.action), ['openSetup'])
assert.equal($$('.card.error .x').length, 1)
looksClosable('a missing permission')

// a different message still gets its own box
await fails('look at the screen')
await waitFor('2 different messages', () => $$('.card.error').length === 2)
assert.deepEqual($$('.card.error .text').map((t) => t.textContent),
  ["Accessibility is off for Lurch, so it can't click or type.", "Screen Recording is off for Lurch, so it can't see your screen."])

// 15. in a plain browser there is no app to ask: no button, and the sentence that names the menu stays
const plain = await JSDOM.fromURL(base + '/bubble', {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = (url, opts) => fetch(new URL(url, base), opts)
    window.lurchMicFactory = async () => { throw new Error('denied') }
  },
})
const there = (sel) => [...plain.window.document.querySelectorAll(sel)]
await waitFor('the bubble in a browser', () => plain.window.document.querySelector('#bubble').dataset.mode === 'idle')
await fails('control computer')
await waitFor('the message there', () => there('.card.error').length === 2)
assert.match(there('.card.error .text').at(-1).textContent, /choose "Set Up Permissions…" in Lurch's menu to turn it on\.$/)
assert.equal(there('.card.error .acts button').length, 0)
await plain.window.lurchHotkey()
await waitFor('the refusal there', () => plain.window.document.querySelector('#label').textContent === 'Microphone is off. Allow it for Lurch.')
assert.equal(plain.window.document.querySelector('#setup').hidden, true)
plain.window.close()

// The X ends the conversation along with the listening, and nothing else does: "go on" after a stop needs the memory.
assert.ok(switched.some((m) => m.on === false && m.closed === true), 'the X never told the server that the bubble was closed')
assert.ok(switched.some((m) => m.on === false && m.closed === false), 'every "microphone off" ended the conversation')
assert.ok(switched.every((m) => m.on === false || m.closed === false), 'a "microphone on" ended the conversation')

console.log('bubble page: all checks passed')
dom.window.close()
process.exit(0)

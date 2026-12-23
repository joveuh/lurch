// Drives web/app.html, the app's own page, in jsdom against a live server.
// usage: node app_page.test.mjs <base-url>      (the Python test starts the sidecar and passes its address)
import { JSDOM } from 'jsdom'
import assert from 'node:assert/strict'

const base = process.argv[2]
const APP = process.argv[3]
const waitFor = async (what, fn, ms = 30000) => {      // a slow Mac needs the room; a pass never waits for it
  const end = Date.now() + ms
  for (;;) {
    const value = await fn()
    if (value) return value
    if (Date.now() > end) throw new Error('timed out waiting for ' + what)
    await new Promise((r) => setTimeout(r, 25))
  }
}

const speechPosts = [], settingsPosts = []
let refuse = null                                          // the answer the next settings post gets instead of the server's
const dom = await JSDOM.fromURL(base + '/', {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = (url, opts) => {
      if (String(url).endsWith('/voice/speech')) speechPosts.push(opts.body.byteLength)
      if (String(url).endsWith('/voice/settings')) {
        settingsPosts.push(JSON.parse(opts.body))
        const answer = refuse
        refuse = null
        if (answer) return answer()
      }
      return fetch(new URL(url, base), opts)
    }
    window.alert = (msg) => { window.__alerts = (window.__alerts || []).concat(msg) }
  },
})
const { document } = dom.window
const $ = (sel) => document.querySelector(sel)
const $$ = (sel) => [...document.querySelectorAll(sel)]
const click = (node) => node.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true }))
const change = (node) => node.dispatchEvent(new dom.window.Event('change', { bubbles: true }))
const say = (text) => {
  $('#text').value = text
  $('#form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }))
}
const NAMES = ['general', 'model', 'voice', 'safety', 'command', 'saved', 'activity']
const open = (name) => {
  click($(`[data-section=${name}]`))
  assert.deepEqual(NAMES.filter((n) => !$('#s-' + n).hidden), [name])       // 1 section at a time
}
const saysSaved = (control) => $(control).closest('.row').querySelector('.saved-mark')?.textContent === 'Saved'
const refusal = (control) => $(control).closest('.row').querySelector('[role=alert]')?.textContent
const settings = async () => {
  const res = await fetch(base + '/voice/settings', { headers: { 'X-Lurch-Token': dom.window.eval('TOKEN') } })
  return res.json()
}
const idle = () => waitFor('the run to end', async () => {
  const res = await fetch(base + '/voice/state', { headers: { 'X-Lurch-Token': dom.window.eval('TOKEN') } })
  return !(await res.json()).running && $('#stop').hidden
})

// 1. it connects and shows which model answers
await waitFor('the page to connect', () => $('#sub').textContent !== 'Connecting.')
assert.equal($('#sub').textContent, 'qwen-test answers, on this Mac')
assert.equal($('#privacy').textContent, 'Nothing leaves this Mac.')
assert.equal($$('.card').length, 0)
assert.equal($('#empty').hidden, false)
assert.equal($('#stop').hidden, true)

// 1a. the sidebar: 7 sections, 1 stop for Tab, and the arrow keys move through it
assert.deepEqual($$('[data-section]').map((t) => t.dataset.section), NAMES)
assert.deepEqual($$('[data-section]').map((t) => t.textContent), ['General', 'Model', 'Voice', 'Safety', 'Give a command', 'Saved commands', 'Activity'])
assert.equal($('#title').textContent, 'Give a command')    // a browser opens on the command box the first time
open('general')
const arrow = (key) => document.activeElement.dispatchEvent(new dom.window.KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
$('[data-section=general]').focus()
for (const [key, name] of [['ArrowDown', 'model'], ['ArrowDown', 'voice'], ['ArrowUp', 'model'], ['End', 'activity'], ['ArrowDown', 'activity'], ['Home', 'general']]) {
  arrow(key)
  assert.equal(document.activeElement.dataset.section, name)
  assert.equal($('#s-' + name).hidden, false)
  assert.equal($('#title').textContent, document.activeElement.textContent)
  assert.deepEqual($$('[data-section]').filter((t) => t.tabIndex === 0).map((t) => t.dataset.section), [name])
  assert.equal(dom.window.localStorage.getItem('settings-section'), name)
}
assert.equal($('#version').textContent, APP + ' ' + dom.window.eval('state.version'))
assert.equal($$('details').length, 0)

// 2. the model switch: one list, grouped, with the server that is off named in it
await waitFor('the model list', () => $$('#model optgroup').length === 2)
assert.deepEqual($$('#model optgroup').map((g) => g.label), ['oMLX', 'Ollama'])
assert.equal($('#model').value, 'omlx|qwen-test')
const off = $$('#model optgroup')[1].querySelector('option')
assert.equal(off.textContent, "Ollama isn't running")
assert.equal(off.disabled, true)
assert.equal($('#model-note').textContent, "Ollama isn't running")
assert.equal($('[data-source=local]').getAttribute('aria-pressed'), 'true')
assert.equal($('#f-model').hidden, false)
assert.equal($('#f-effort').hidden, true)                  // only Claude has it
await waitFor('the quick check of the model', () => $('#answers-checked').textContent === 'Ready')
assert.ok($('#answers-dot').classList.contains('ok'))

// 3. a command that ends in a Send button: status line, then one card that waits for Go
$('#text').value = 'send the note'
$('#form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }))
const confirm = await waitFor('a confirm card', () => $('.card.confirm'))
assert.equal(confirm.querySelector('.text').textContent, 'Click "Send" in Notes?')
assert.equal(confirm.querySelector('.kind').textContent, 'Needs your Go')
assert.deepEqual([...confirm.querySelectorAll('.acts button')].map((b) => b.textContent), ['Go', 'Cancel'])
assert.equal($('#status').textContent, 'Waiting for your Go')
assert.equal($('#stop').hidden, false)
assert.equal($('#send').disabled, true)
assert.equal($('#text').value, '')
assert.equal($$('.card').length, 1)                        // steps did not add cards
assert.equal($$('button.primary').length, 1)               // Go is the 1 filled button while it waits
assert.equal($('#foot-says').textContent, 'Needs your Go')      // said beside every section, with a way to it
assert.equal($('#foot-show').hidden, false)
assert.equal($('#foot-stop').hidden, false)
click($('#foot-show'))
assert.equal($('#s-command').hidden, false)
assert.equal($('#foot-stop').hidden, true)                 // the section has its own

// 4. Go lets it through; the answer replaces the confirmation
click(confirm.querySelector('.acts button'))
const answer = await waitFor('the answer card', () => $('.card.answer'))
assert.equal(answer.querySelector('.text').textContent, 'Sent the note.')
await waitFor('the run to end', () => $('#stop').hidden)
assert.equal($('#status').textContent, '')
assert.equal($$('.card').length, 1)
assert.equal($('#foot-says').textContent, '1 message')

// 5. the X closes a message
click(answer.querySelector('.x'))
await waitFor('the card to close', () => $$('.card').length === 0)
assert.equal($('#empty').hidden, false)
assert.equal($('#foot-says').textContent, 'Ready')

// 6. long answers fold behind Show more, and more than 3 messages fold into a count
for (let i = 1; i <= 5; i++) {
  $('#text').value = 'say something ' + i
  $('#form').dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }))
  await waitFor('answer ' + i, () => $('#stop').hidden && $$('.card.answer').length >= Math.min(i, 3) && $('#text').value === '')
  await waitFor('run ' + i + ' to finish', async () => (await (await fetch(base + '/voice/health')).json()).ok && $('#stop').hidden)
  await new Promise((r) => setTimeout(r, 120))
}
await waitFor('the fold link', () => $('.fold') && $('.fold').textContent === '2 more')
assert.equal($$('.card').length, 3)
const long = $$('.card').find((c) => [...c.querySelectorAll('button')].some((b) => b.textContent === 'Show more'))
assert.ok(long, 'a long answer offers Show more')
assert.ok(long.querySelector('.text').textContent.endsWith(' ...'))
click([...long.querySelectorAll('button')].find((b) => b.textContent === 'Show more'))
const reopened = $$('.card').find((c) => [...c.querySelectorAll('button')].some((b) => b.textContent === 'Show less'))
assert.ok(reopened.querySelector('.text').textContent.length > 300)
click($('.fold'))
assert.equal($$('.card').length, 5)

// 6a. a plain command runs at once and leaves nothing on the screen
assert.equal($('#quick').checked, false)
$('#quick').checked = true
change($('#quick'))
await waitFor('plain commands on', async () => (await settings()).quick_commands)
say('scroll down')
await waitFor('the box to clear', () => $('#text').value === '')
await idle()
assert.equal($$('.card').length, 5)                       // no new card

// 6b. save it by name, see it listed, run it again from the list
say('save that as scroll once')
const savedCard = await waitFor('the saved card', () => $$('.card').find((c) => c.textContent.includes('Saved as "scroll once"')))
await idle()
click(savedCard.querySelector('.x'))
await waitFor('that card to close', () => $$('.card').length === 5)
open('saved')
const row = await waitFor('the saved command in the list', () => $('#saved tbody tr'))
assert.deepEqual([...row.children].slice(0, 2).map((c) => c.textContent), ['scroll once', '1'])
assert.equal($('#saved-note').hidden, true)
click([...row.querySelectorAll('button')].find((b) => b.textContent === 'Run'))
assert.equal($('#s-command').hidden, false)                // where its status and its answer show
await new Promise((r) => setTimeout(r, 200))
await idle()

// 6c. the activity list shows what was done, newest first
open('activity')
const rows = await waitFor('the activity table', () => $$('#activity tbody tr').length >= 3 && $$('#activity tbody tr'))
assert.equal(rows[0].children[1].textContent, 'run scroll once')
assert.equal(rows[0].children[2].textContent, 'done')
assert.equal(rows[2].children[1].textContent, 'scroll down')
assert.equal($('#activity-note').hidden, true)
assert.equal($('#activity .tools').hidden, true)           // up to 12 rows need no find box

// 6c-2. above more than 12 rows: find, filter and sort, and a way back from an empty result
const many = Array.from({ length: 30 }, (_, i) => ({ time: `2026-12-21 10:${10 + i}:00`, command: `task ${i}`, seconds: i, model: 'claude:opus',
                                                    outcome: i % 10 === 0 ? 'stopped' : 'done' }))
dom.window.many = JSON.stringify(many)
dom.window.eval('activityList.show(JSON.parse(many))')
const listed = () => $$('#activity tbody tr').map((r) => r.children[1].textContent)
const filters = () => $$('#activity .tools .seg button').map((b) => b.textContent)
assert.equal($('#activity .tools').hidden, false)
assert.deepEqual(filters(), ['All 30', 'Done 27', 'Stopped 3', 'Error 0'])
click($$('#activity .tools .seg button')[2])
assert.deepEqual(listed(), ['task 0', 'task 10', 'task 20'])
$('#activity .tools select').selectedIndex = 2             // Slowest first
change($('#activity .tools select'))
assert.deepEqual(listed(), ['task 20', 'task 10', 'task 0'])
$('#activity .tools input').value = 'nothing like it'
$('#activity .tools input').dispatchEvent(new dom.window.Event('input', { bubbles: true }))
assert.equal(listed().length, 0)
click($('#activity .none button'))
assert.equal(listed().length, 30)

// 6d. deleting takes a click: the card says so, and Cancel leaves the note alone
say('delete the note')
const strict = await waitFor('the delete card', () => $('.card.confirm'))
assert.equal(strict.querySelector('.text').textContent, 'Click "Delete" in Notes?')
assert.ok(strict.textContent.includes("This one takes a click. A spoken yes doesn't count."))
click([...strict.querySelectorAll('.acts button')].find((b) => b.textContent === 'Cancel'))
const left = await waitFor('the answer', () => $$('.card').find((c) => c.textContent.includes('I left the note alone.')))
await idle()
click(left.querySelector('.x'))
await waitFor('that card to close', () => $$('.card').length === 5)

// 6e. the mic: the recording is packed as 16 kHz mono WAV, and a browser with no mic says so
const F32 = dom.window.Float32Array
const wav = dom.window.lurchVoice.encodeWav([new F32(24000).fill(0.5), new F32(24000).fill(0.5)], 48000)
const view = new DataView(wav)
assert.equal(wav.byteLength, 44 + 16000 * 2)
assert.equal(String.fromCharCode(view.getUint8(0), view.getUint8(1), view.getUint8(2), view.getUint8(3)), 'RIFF')
assert.equal(view.getUint32(24, true), 16000)
assert.equal(view.getUint16(22, true), 1)
assert.equal(view.getInt16(44 + 2000, true), Math.trunc(0.5 * 0x7fff))
assert.equal($('#mic-label').textContent, 'Talk')
$('#mic').dispatchEvent(new dom.window.Event('pointerdown', { bubbles: true, cancelable: true }))
await waitFor('the mic notice', () => $('#status').textContent === "This browser can't use the mic here.")

// 6f. with a mic: a window that loses focus mid-sentence sends nothing, and a let-go key sends the recording
const audio = { resumed: 0, stopped: 0, nodes: [] }
Object.defineProperty(dom.window.navigator, 'mediaDevices', { configurable: true, value: {
  getUserMedia: async () => ({ getTracks: () => [{ stop() { audio.stopped += 1 } }] }),
} })
dom.window.AudioContext = class {
  constructor() { this.sampleRate = 16000; this.state = 'suspended'; this.destination = {} }
  async resume() { audio.resumed += 1; this.state = 'running' }
  createMediaStreamSource() { return { connect() {}, disconnect() {} } }
  createScriptProcessor() { const node = { connect() {}, disconnect() {}, onaudioprocess: null }; audio.nodes.push(node); return node }
  close() {}
}
const hear = (seconds) => audio.nodes.at(-1).onaudioprocess({ inputBuffer: { getChannelData: () => new F32(16000 * seconds).fill(0.1) } })
$('#mic').dispatchEvent(new dom.window.Event('pointerdown', { bubbles: true, cancelable: true }))
await waitFor('the mic to open', () => $('#mic-label').textContent === 'Listening')
assert.equal(audio.resumed, 1)                             // a browser that starts the sound engine asleep is woken
hear(1)
dom.window.dispatchEvent(new dom.window.Event('blur'))
await waitFor('the mic to let go', () => $('#status').textContent === 'Stopped listening. Nothing was sent.')
assert.equal($('#mic-label').textContent, 'Talk')
assert.equal(audio.stopped, 1)
assert.deepEqual(speechPosts, [])
$('#mic').dispatchEvent(new dom.window.Event('pointerdown', { bubbles: true, cancelable: true }))
await waitFor('the mic to open again', () => $('#mic-label').textContent === 'Listening')
hear(1)
$('#mic').dispatchEvent(new dom.window.Event('pointerup', { bubbles: true }))
await waitFor('the recording to be sent', () => speechPosts.length === 1)
assert.equal(speechPosts[0], 44 + 16000 * 2)                // one second, 16 kHz, mono
await waitFor('that problem card', () => $$('.card.error').length === 1)
assert.ok($('.card.error .text').textContent.startsWith("Speech to text isn't set up yet"))
click($('.card.error .x'))
await waitFor('it to close', () => $$('.card.error').length === 0)

// 6g. what the page says about itself: practice mode, and the two marks the engine knows its own page by
assert.equal($('#practice').hidden, false)
assert.ok($('#practice').textContent.startsWith('Practice mode.'))
assert.equal(document.title, APP)
for (const name of NAMES) {                                // the marks are on the page whichever section is open
  open(name)
  for (const mark of [' controls', ' messages']) assert.equal($(`[aria-label="${APP}${mark}"]`).closest('[hidden]'), null)
}

// 7. settings: read aloud, auto mode off, voice path, and over to Claude
open('general')
assert.equal($('#aside').checked, false)                   // the test server starts with it off
$('#aside').checked = true
change($('#aside'))
await waitFor('working in the app behind to switch on', async () => (await settings()).step_aside === true)
await waitFor('the word Saved by its row', () => saysSaved('#aside'))
assert.equal($('#aside').closest('.row').querySelectorAll('.saved-mark').length, 1)
$('#aside').checked = false
change($('#aside'))
await waitFor('and off again', async () => (await settings()).step_aside === false)
assert.equal($('#notify').checked, true)
$('#notify').checked = false
change($('#notify'))
await waitFor('notifications to switch off', async () => (await settings()).notify === false)
$('#speak').value = 'needs'
change($('#speak'))
assert.equal($('#f-stt').hidden, false)
open('voice')
await waitFor('the speech sentence', () => $('#stt-note').textContent === 'Nothing turns speech into words yet.')
assert.ok($('#stt-install').textContent.startsWith("Handy isn't installed on this Mac"))
assert.ok($('#stt-install').textContent.includes('Parakeet Unified English 0.6B (697 MB)'))
assert.equal($('#speech-model').disabled, true)
assert.equal($('#stt-more').hidden, true)
assert.equal($('#auto').checked, true)
$('#auto').checked = false
change($('#auto'))
await waitFor('auto mode off', () => $('#auto-note').textContent.startsWith('Off.'))
$('#voice').value = 'handy'
change($('#voice'))
await waitFor('the Handy note', () => $('#voice-note').textContent === `Handy's hook sends each transcript here. One that starts with "${APP}" becomes a command.`)
click($('[data-source=claude]'))
await waitFor('the switch to Claude', () => $('[data-source=claude]').getAttribute('aria-pressed') === 'true')
assert.equal($('#f-model').hidden, true)
await waitFor('the header to follow', () => $('#sub').textContent === 'Claude answers')
assert.equal($('#privacy').textContent, 'Your command, the screen list and screenshots go to Anthropic.')
assert.equal($('#f-claude').hidden, false)
assert.equal($('#f-stt').hidden, false)                   // the bubble's mic uses it on the Handy path too
assert.equal($('#f-claude-model').hidden, false)
assert.equal($('#f-think').hidden, true)
assert.equal($('#answers-checked').textContent, 'Not checked yet')      // nothing has asked Claude yet: the dot stays grey
assert.equal($('#answers-dot').className, 'dot ')
assert.deepEqual($$('#claude-model option').map((o) => o.textContent), ['Let Claude Code pick', 'Opus', 'Sonnet', 'Haiku'])
assert.equal($('#claude-model').value, '')
$('#claude-model').value = 'opus'
change($('#claude-model'))
await waitFor('the model line to name Opus', () => $('#sub').textContent === 'Claude Opus answers')
assert.equal((await settings()).claude_model, 'opus')
$('#claude-auth').value = 'api_key'
change($('#claude-auth'))
await waitFor('the billing choice to save', async () => (await settings()).claude_auth === 'api_key')


// 7a. how hard Claude thinks: it is posted by its own name, and shows what the server keeps
open('model')
assert.equal($('#f-effort').hidden, false)
assert.deepEqual($$('#effort option').map((o) => o.value), ['low', 'medium', 'high', 'xhigh', 'max'])
const kept = (await settings()).claude_effort
assert.equal($('#effort').value, kept ?? 'low')         // a server from before this setting: the usual one shows
$('#effort').value = 'high'
change($('#effort'))
assert.deepEqual(settingsPosts.at(-1), { claude_effort: 'high' })
if (kept === undefined) await waitFor('the refusal', () => refusal('#effort') === `${APP} didn't accept that choice, so the old one stays.`)
else await waitFor('the effort to save', async () => saysSaved('#effort') && (await settings()).claude_effort === 'high')

// 7b. a refused value goes back to the old one, with a plain sentence beside the control
const answer400 = (problem) => () => Promise.resolve({ ok: false, json: async () => ({ settings: dom.window.eval('state.settings'), problems: [problem] }) })
refuse = answer400('claude_model must be text')            // the server's own spelling of a setting is never shown
$('#claude-model').value = 'haiku'
change($('#claude-model'))
await waitFor('the plain refusal', () => refusal('#claude-model') === `${APP} didn't accept that choice, so the old one stays.`)
assert.equal($('#claude-model').value, 'opus')
refuse = answer400("Many isn't downloaded. Download it in Handy, under Settings, then Models.")
change($('#claude-model'))
await waitFor("the server's own sentence", () => refusal('#claude-model')?.startsWith("Many isn't downloaded."))
refuse = () => Promise.reject(new TypeError('Load failed'))
change($('#claude-model'))
await waitFor('the word that nothing was saved', () => refusal('#claude-model') === `${APP} isn't answering, so nothing was saved.`)
change($('#claude-model'))
await waitFor('the next save to clear it', () => refusal('#claude-model') === undefined && saysSaved('#claude-model'))

assert.equal(dom.window.__alerts, undefined)
dom.window.close()

// 8. /overlay shows only the status line and the cards, and tells its window how big to be
const sizes = []
const over = await JSDOM.fromURL(base + '/overlay', {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = (url, opts) => fetch(new URL(url, base), opts)
    window.webkit = { messageHandlers: { lurchSize: { postMessage: (m) => sizes.push(m) } } }
  },
})
const odoc = over.window.document
await waitFor('the overlay to report its size', () => sizes.length > 0)
assert.ok(odoc.documentElement.classList.contains('overlay'))
assert.equal(sizes.at(-1).visible, true)                    // the 5 answers from step 6 are still open
assert.equal(typeof sizes.at(-1).height, 'number')
assert.equal(odoc.querySelectorAll('.card').length, 3)
assert.equal(odoc.querySelector('#command').hidden, true)   // idle: no status row
for (const x of odoc.querySelectorAll('.card .x')) x.dispatchEvent(new over.window.MouseEvent('click', { bubbles: true }))
await waitFor('more cards to close', () => odoc.querySelectorAll('.card').length === 2)
for (const x of odoc.querySelectorAll('.card .x')) x.dispatchEvent(new over.window.MouseEvent('click', { bubbles: true }))
await waitFor('the overlay to empty', () => odoc.querySelectorAll('.card').length === 0)
await waitFor('the overlay to hide', () => sizes.at(-1).visible === false)
over.window.close()
console.log('app page: all checks passed')
process.exit(0)

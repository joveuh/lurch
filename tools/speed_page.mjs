// Speaks 1 recording into the bubble's page (web/bubble.html, in jsdom) as a microphone would, at real speed,
// and reports when each thing happened. tools/speed_test.py runs this.
// usage: node speed_page.mjs <server> <node_modules holding jsdom> <48 kHz mono 16 bit WAV> <lead seconds> <timeout seconds>
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'

const [base, packages, wav, lead, limit] = process.argv.slice(2)
const { JSDOM } = createRequire(packages + '/_.js')('jsdom')
const RATE = 48000, CHUNK = 4096                     // what the real page reads from the microphone at a time
const CHUNK_MS = (CHUNK / RATE) * 1000
const now = () => performance.timeOrigin + performance.now()
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const file = readFileSync(wav)
let at = 12, sound
while (at + 8 <= file.length) {
  const name = file.toString('ascii', at, at + 4), size = file.readUInt32LE(at + 4)
  if (name === 'data') { sound = file.subarray(at + 8, at + 8 + size); break }
  at += 8 + size + (size & 1)
}
const samples = new Float32Array(Math.floor(sound.length / 2))
for (let i = 0; i < samples.length; i++) samples[i] = sound.readInt16LE(i * 2) / 32768
let lastLoud = 0                                     // the end of the last 10 ms that the page's cutter calls loud
for (let i = 0; i + 480 <= samples.length; i += 480) {
  let sum = 0
  for (let j = i; j < i + 480; j++) sum += samples[j] * samples[j]
  if (Math.sqrt(sum / 480) > 0.012) lastLoud = i + 480
}

const seen = { cuts: [], words: [], commands: [], pill: [] }
let window, cut = null, speakFrom = null, spokeAt = 0

window = (await JSDOM.fromURL(base + '/bubble', {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  beforeParse(w) {
    w.fetch = async (url, opts) => {
      const path = String(url)
      const command = path.endsWith('/voice/command') ? { at: now(), ...JSON.parse(opts.body) } : null
      if (command) seen.commands.push(command)
      const answer = await fetch(new URL(url, base), opts)
      if (path.endsWith('/voice/words')) seen.words.push({ at: now(), ...(await answer.clone().json()) })
      if (command) command.reply = await answer.clone().json()
      return answer
    }
    w.lurchMicFactory = async (onSentence, onSpeaking) => {
      cut = w.lurchBubble.sentenceCutter(RATE, (chunks) => { seen.cuts.push(now()); onSentence(chunks, RATE) }, onSpeaking,
                                         () => (w.eval('state && state.running') ? 0.2 : 0.35))
      return () => { cut = null }
    }
  },
})).window

const document = window.document
const label = () => document.querySelector('#label').textContent
new window.MutationObserver(() => seen.pill.push({ at: now(), text: label() }))
  .observe(document.querySelector('#label'), { childList: true, characterData: true, subtree: true })

const started = now()
let chunk = 0, position = 0
const feed = () => {                                 // silence, and then the recording, 1 chunk each time one is full
  const part = new Float32Array(CHUNK)
  if (speakFrom !== null) {
    if (position === 0) spokeAt = started + chunk * CHUNK_MS
    part.set(samples.subarray(position, position + CHUNK))
    position += CHUNK
  }
  chunk += 1
  if (cut) cut(part)
  setTimeout(feed, Math.max(0, started + (chunk + 1) * CHUNK_MS - now()))
}
setTimeout(feed, CHUNK_MS)

const until = async (test, ms) => {
  const end = now() + ms
  while (!(await test())) {
    if (now() > end) return false
    await sleep(20)
  }
  return true
}
await until(() => window.eval('state') !== null, 10000)
window.lurchHotkey()
if (!(await until(() => cut && label() === 'Listening', 10000))) throw new Error('the page never started listening')
await sleep(Number(lead) * 1000)
speakFrom = true
await until(() => position > 0, 5000)
const spoken = spokeAt + (lastLoud / RATE) * 1000

const token = window.eval('TOKEN')
const api = async (method, path, body) => (await fetch(base + path, {
  method, headers: { 'X-Lurch-Token': token, 'Content-Type': 'application/json' },
  body: body ? JSON.stringify(body) : undefined,
})).json()

let run = '', asked = 0, gos = 0, answer = '', state = null
const deadline = spoken + Number(limit) * 1000
while (now() < deadline) {
  const reply = seen.commands.map((c) => c.reply).find((r) => r && r.run_id && r.joined === undefined)
  run = run || (reply && reply.run_id) || ''
  if (!run && now() > spoken + 20000) break          // nothing was ever sent as a command
  if (run) {
    state = await api('GET', '/voice/state')
    const waiting = state.cards.find((c) => c.waiting)
    if (waiting && waiting.kind === 'confirm') { gos += 1; await api('POST', `/voice/cards/${waiting.id}/answer`, { reply: 'go' }) }
    else if (waiting) { asked += 1; answer = waiting.text; await api('POST', '/voice/stop', {}) }
    else if (!state.running && position >= lastLoud) break
  }
  await sleep(100)
}
if (state && state.running) await api('POST', '/voice/stop', {})
if (state) answer = answer || state.cards.map((c) => (c.kind === 'answer' || c.kind === 'error' ? c.more || c.text : '')).join(' ').trim()

const since = (t) => (t ? Math.round(t - spoken) / 1000 : null)
const last = (list) => list[list.length - 1]
const sent = seen.commands.find((c) => c.reply && c.reply.run_id === run)
const pill = seen.pill.find((p) => p.at >= spoken && p.text !== 'Listening')
await api('POST', '/voice/listening', { on: false })
process.stdout.write(JSON.stringify({
  spoken: spoken / 1000, run, asked, gos, answer: answer.slice(0, 400),
  heard: sent ? sent.text : (last(seen.words) || {}).heard || '',
  cuts: seen.cuts.length, cut: since(last(seen.cuts)), words: since((last(seen.words) || {}).at),
  sent: since(sent && sent.at), pill: since(pill && pill.at), pill_says: pill ? pill.text : null,
}) + '\n')
process.exit(0)

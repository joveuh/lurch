// Drives the listening code of web/bubble.html in jsdom: where a long talk is cut, and how long words are held.
// The server is a stand-in: it joins a piece to the words held before it, as POST /voice/words does.
// usage: node talk_page.test.mjs <path to bubble.html>
import { JSDOM } from 'jsdom'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const HOLD = { talking: 600, unfinished: 500, oldest: 5000 }
const heard = []                 // what the next recordings turn into: { text, unfinished, waits, whole, now }
const sent = []                  // the commands the page sent, with when
let ago = null, mic
const answer = (body) => Promise.resolve({ ok: true, json: () => Promise.resolve(body) })
const dom = new JSDOM(readFileSync(process.argv[2], 'utf8'), {
  url: 'http://127.0.0.1/bubble', runScripts: 'dangerously', pretendToBeVisual: true,
  beforeParse(window) {
    window.lurchHold = HOLD
    window.fetch = (url, opts = {}) => {
      if (url === '/voice/words') {
        const before = decodeURIComponent(opts.headers['X-Lurch-Before']), next = heard.shift()
        ago = Number(opts.headers['X-Lurch-Spoken-Ago'])
        const text = next.waits ? before : next.now ? next.text : [before, next.text].filter(Boolean).join(' ')
        return answer({ heard: text, unfinished: next.unfinished || false, waits: next.waits, whole: next.whole, now: next.now || false, seconds: 0.1 })
      }
      if (url === '/voice/command') { sent.push({ ...JSON.parse(opts.body), at: Date.now() }); return answer({}) }
      if (url === '/voice/listening') return answer({})
      return new Promise(() => {})             // the page waits for a state that never comes
    }
  },
})
const { window } = dom
const pause = (ms) => new Promise((r) => setTimeout(r, ms))

// ---- where a stream of sound is cut. 1 chunk is 1365 samples at 16 kHz, about 85 ms
const CHUNK = 1365, RATE = 16000, SECONDS = CHUNK / RATE
const chunk = (level) => new window.Float32Array(CHUNK).fill(level)
function cut(stream) {                         // stream: [level, seconds] pairs. Returns when each piece was given
  const pieces = []
  let at = 0
  const feed = window.lurchBubble.sentenceCutter(RATE, (chunks) => pieces.push({ at, seconds: chunks.length * SECONDS }), () => {})
  for (const [level, seconds] of stream) {
    for (let i = 0; i < Math.round(seconds / SECONDS); i++) { at += SECONDS; feed(chunk(level)) }
  }
  return pieces
}
const near = (value, wanted, slack, what) => assert.ok(Math.abs(value - wanted) <= slack, `${what}: ${value.toFixed(2)} s, not about ${wanted}`)
// the longer the piece, the shorter the quiet that ends it
for (const [talk, quiet] of [[1, 0.5], [7, 0.35], [10, 0.22]]) {
  const [piece] = cut([[0.2, talk], [0.001, 2]])
  near(piece.at - talk, quiet, 0.1, `quiet after ${talk} s of talk`)
}
assert.equal(cut([[0.2, 1], [0.001, 0.3], [0.2, 1], [0.001, 1]]).length, 1, 'a 0.3 s pause cut a short sentence')
// with no pause at all, 14 s at most, cut at the quietest chunk of the last 2.5 s, and the rest goes on
const long = cut([[0.2, 12.5], [0.05, 0.085], [0.2, 4], [0.001, 1]])
near(long[0].seconds, 12.6, 0.3, 'the first piece of a long talk')
near(long[0].at, 14, 0.2, 'when it was given')
near(long[0].seconds + long[1].seconds, long[1].at, 0.01, 'no sound is lost or said twice')

// case 2: 40 s of talk with no pause of half a second, the task in the first sentence (3 s, then 0.3 s of quiet)
const talk = []
for (let i = 0; i < 12; i++) talk.push([0.2, 3], [0.001, 0.3])
const first = cut(talk)[0]
const delay = first.at + 0.36 - 3              // 0.36 s is what speech to text takes on the owner's Mac, median
console.log(`case 2: the words of the first sentence are back ${delay.toFixed(1)} s after it ended`)
assert.ok(delay <= 8, `case 2 took ${delay.toFixed(1)} s`)

// ---- how long held words wait
window.eval('state = { running: false, listening: true, cards: [], settings: {}, seq: 1 }')
window.lurchMicFactory = async (onSentence, onSpeaking) => { mic = { onSentence, onSpeaking }; return () => {} }
await window.eval('startCapture()')
const say = async (piece, began) => {
  heard.push(piece)
  mic.onSentence([new window.Float32Array(1600).fill(0.2)], RATE, began)
  await pause(30)
}

// a whole sentence goes out HOLD.talking after it was first whole, however many pieces follow
mic.onSpeaking(true)
let began = Date.now()
await say({ text: 'Open Notes.' })
for (let i = 0; i < 5 && !sent.length; i++) { await pause(170); await say({ text: 'and then the' , unfinished: true }) }
assert.equal(sent.length, 1)
assert.ok(sent[0].text.startsWith('Open Notes.'), sent[0].text)
near((sent[0].at - began) / 1000, HOLD.talking / 1000, 0.25, 'the wait of a whole sentence')
assert.ok(sent[0].spoken_ago >= 0 && ago >= 0, 'how long ago it was said is sent')
mic.onSpeaking(false)
await pause(HOLD.unfinished + 200)
sent.length = 0

// case 16: "Open the", a pause, "reminders app" is 1 command
await say({ text: 'Open the', unfinished: true })
await pause(HOLD.unfinished / 2)
await say({ text: 'reminders app' })
assert.deepEqual(sent.map((s) => s.text), ['Open the reminders app'])
sent.length = 0

// "Open the", "hold on": the words wait as long as the owner does
await say({ text: 'Open the', unfinished: true })
await say({ text: 'hold on', waits: true, unfinished: true })
await pause(HOLD.unfinished + HOLD.talking + 300)
assert.equal(sent.length, 0, 'held words went out after "hold on"')
await say({ text: 'reminders app' })
assert.deepEqual(sent.map((s) => s.text), ['Open the reminders app'])
sent.length = 0

// words cut in mid-sentence that already hold a finished one don't wait for the next piece
mic.onSpeaking(true)
await say({ text: 'Open Notes. And the thing about', unfinished: true, whole: true }, Date.now() - 9000)
await pause(60)
assert.deepEqual(sent.map((s) => s.text), ['Open Notes. And the thing about'])
mic.onSpeaking(false)
console.log('talk page: all checks passed')
window.close()
process.exit(0)

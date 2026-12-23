// A 600-character answer in web/bubble.html: the card holds all of it, scrolls inside once it is taller than about
// 12 lines, keeps the owner's place through a redraw, and tells the desktop app that a press there is no drag.
// usage: node long_answer_page.test.mjs <base-url>      (the stand-in model answers "tell me a lot" with 600 characters)
import { JSDOM } from 'jsdom'
import assert from 'node:assert/strict'

const [base] = process.argv.slice(2)
let dom
const waitFor = async (what, fn, ms = 30000) => {
  const end = Date.now() + ms
  for (;;) {
    const value = await fn()
    if (value) return value
    if (Date.now() > end) throw new Error('timed out waiting for ' + what)
    await new Promise((r) => setTimeout(r, 20))
  }
}

const sizes = []
dom = await JSDOM.fromURL(base + '/bubble', {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = (url, opts) => fetch(new URL(url, base), opts)
    window.webkit = { messageHandlers: { lurchSize: { postMessage: (m) => sizes.push(m) }, lurch: { postMessage() {} } } }
    // jsdom lays nothing out, so a text is as tall as its lines would be: 40 characters to a line of 19 pixels
    const tall = (node) => (node.classList.contains('text') ? Math.ceil(node.textContent.length / 40) * 19 : 0)
    Object.defineProperty(window.HTMLElement.prototype, 'scrollHeight', { get() { return tall(this) } })
    Object.defineProperty(window.HTMLElement.prototype, 'clientHeight', { get() { return Math.min(tall(this), 232) } })
    const places = new WeakMap()
    Object.defineProperty(window.HTMLElement.prototype, 'scrollTop',
      { get() { return places.get(this) || 0 }, set(to) { places.set(this, to) } })
    window.HTMLElement.prototype.getBoundingClientRect = function () {
      return { left: 10, top: this.classList.contains('long') ? 20 : 30, width: 300, height: 232 }
    }
  },
})
const { document } = dom.window
const $ = (sel) => document.querySelector(sel)

await waitFor('the page to connect', () => $('#label').textContent !== 'Connecting')
await dom.window.eval('api')('POST', '/voice/command', { text: 'tell me a lot', via: 'typed' })
const text = await waitFor('the answer', () => $('.card.answer .text'))

assert.equal(text.textContent.length, 600)
assert.ok(text.textContent.endsWith('the last word.'), 'the whole answer is in the card')
assert.ok(!text.textContent.includes(' ...'), 'nothing is cut')
assert.ok(text.classList.contains('long'), 'it is taller than its box, so it scrolls')
const style = [...document.styleSheets[0].cssRules].find((r) => r.selectorText === '.card .text').style
assert.equal(style.getPropertyValue('max-height'), '16.2em')                       // 12 lines
assert.equal(style.getPropertyValue('overflow-y'), 'auto')

// a press on the scrolling text is the page's own, so its scroll bar can be dragged without moving the bubble
assert.ok(sizes.at(-1).controls.some(([, top]) => top === 20), JSON.stringify(sizes.at(-1).controls))

text.scrollTop = 76
dom.window.eval('render()')
assert.equal($('.card.answer .text').scrollTop, 76, 'a redraw keeps the place')
assert.notEqual($('.card.answer .text'), text, 'the card was drawn anew')

console.log('long answer page: all checks passed')
dom.window.close()
process.exit(0)

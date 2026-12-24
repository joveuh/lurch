// Opens web/bubble.html in jsdom against a live server and waits for the line about a note.
// usage: node noted_page.test.mjs <base-url>. It prints "ready" once the page is up, and then the line's words.
import { JSDOM } from 'jsdom'

const [base] = process.argv.slice(2)
const dom = await JSDOM.fromURL(base + '/bubble', {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  beforeParse(window) { window.fetch = (url, opts) => fetch(new URL(url, base), opts) },
})
const { document } = dom.window
const waitFor = async (what, fn) => {
  const end = Date.now() + 60000
  while (!fn()) {
    if (Date.now() > end) throw new Error('timed out waiting for ' + what)
    await new Promise((r) => setTimeout(r, 20))
  }
}
await waitFor('the page', () => document.querySelector('#bubble').dataset.mode !== 'connecting')
console.log('ready')
await waitFor('the line about the note', () => document.querySelector('.card.noted .text'))
console.log(document.querySelector('.card.noted .text').textContent)
process.exit(0)

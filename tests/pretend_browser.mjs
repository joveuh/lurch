// A pretend Brave window for the sample pages: jsdom runs their scripts, and this does what a browser and macOS do
// around them (lists the elements as Peekaboo does, takes mouse clicks, keys, the wheel, tabs, drop-down menus and the
// clipboard). Layout comes from the pages' own style boxes, since jsdom has none. It touches nothing on the screen.
// usage: node pretend_browser.mjs <folder of the sample pages> <folder that has node_modules/jsdom>
// It reads 1 command a line, as JSON, and answers each with 1 line.
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import { join, basename } from 'node:path'
import { createInterface } from 'node:readline'

const [pages, packages] = process.argv.slice(2)
const { JSDOM, VirtualConsole } = createRequire(join(packages, 'x.js'))('jsdom')

const WINDOW = { x: 0, y: 28, wide: 1496, high: 939 }        // of the screen, in points, as in the real-click test
const TOP = 143                                              // where the page starts under the tabs and the address bar
const SCREEN = { wide: 1496, high: 967 }
const TURN = 200                                             // how far 1 turn of the wheel moves a page, as in Brave
const SEARCH_HISTORY = ['espresso recipes near me', 'mail.example', 'maps.example', 'news.example']

let view = { zoom: 1, windowX: 0, cover: null }
let tabs = [], active = 0, clipboard = '', copies = 0, events = [], seq = 0
let memory = 300                                             // Brave puts a changing figure into each tab's name
let stored = new Map()                                       // what the pages keep, which all tabs share
const problems = []

const tab = () => tabs[active]
const copy = (text) => { clipboard = String(text); copies += 1 }       // macOS numbers each change, and so does this
const inBox = (p, b) => p.x >= b[0] && p.x < b[0] + b[2] && p.y >= b[1] && p.y < b[1] + b[3]

function load(url) {
  const name = basename(new URL(url).pathname)
  let html
  try {
    html = readFileSync(join(pages, name), 'utf-8')
  } catch {
    html = `<!doctype html><title>This site can't be reached</title><body>
      <h1 style="position:absolute;left:400px;top:120px;width:600px;height:32px">This site can't be reached</h1>
      <p style="position:absolute;left:400px;top:170px;width:600px;height:20px">Practice screen: there is no internet here.</p>`
  }
  // a script of its own file is put into the page, so that it runs at once
  html = html.replace(/<script src="([\w.-]+)"><\/script>/g, (_, file) => `<script>${readFileSync(join(pages, basename(file)), 'utf-8')}</script>`)
  const console_ = new VirtualConsole()
  console_.on('jsdomError', (e) => { if (!/Not implemented/.test(e.message)) problems.push(e.message + ' ' + (e.detail || '')) })
  return new JSDOM(html, { url, runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: console_, beforeParse: (w) => prepare(w) })
}

function prepare(window) {
  let y = 0
  Object.defineProperty(window, 'scrollY', { get: () => y })
  Object.defineProperty(window, 'innerHeight', { get: () => Math.round((WINDOW.y + WINDOW.high - TOP) / view.zoom) })
  Object.defineProperty(window, 'innerWidth', { get: () => Math.round(WINDOW.wide / view.zoom) })
  window.scrollTo = (_, to) => {
    const height = parseInt(window.document.body?.style.height || '0', 10)
    const next = Math.max(0, Math.min(to, height - window.innerHeight))
    if (next === y) return
    y = next
    window.dispatchEvent(new window.Event('scroll'))
  }
  Object.defineProperty(window, 'localStorage', { value: {
    getItem: (key) => stored.get(key) ?? null,
    setItem: (key, value) => { stored.set(key, String(value)) },
  } })
  window.fetch = (url, opts) => {
    if (String(url).endsWith('/event')) events.push({ seq: ++seq, at: Date.now(), ...JSON.parse(opts.body) })
    return Promise.resolve({ ok: true })
  }
  Object.defineProperty(window.navigator, 'clipboard', { value: {
    writeText: (text) => { copy(text); return Promise.resolve() },
    readText: () => Promise.resolve(clipboard),
  } })
}

// a page is told that it is left, and that it shows again: what was typed in it is gone meanwhile
const tell = (dom, type) => dom.window.dispatchEvent(new dom.window.Event(type))

function newTab(url) {
  tabs.push({ url, dom: load(url), history: [], frames: new WeakMap(), popup: null, address: null })
  active = tabs.length - 1
}

function go(url) {
  const t = tab()
  tell(t.dom, 'pagehide')
  t.history.push({ url: t.url, dom: t.dom })
  Object.assign(t, { url, dom: load(url), frames: new WeakMap(), popup: null, address: null })
}

function back() {
  const t = tab()
  const last = t.history.pop()
  if (!last) return
  tell(t.dom, 'pagehide')
  Object.assign(t, last, { frames: new WeakMap(), popup: null, address: null })
  tell(t.dom, 'pageshow')
}

function reload() {
  const t = tab()
  tell(t.dom, 'pagehide')
  Object.assign(t, { dom: load(t.url), frames: new WeakMap() })
}

function closeTab() {
  tell(tab().dom, 'pagehide')
  tabs.splice(active, 1)
  if (!tabs.length) newTab('about:blank')
  active = Math.min(active, tabs.length - 1)
}

const titleOf = (t) => t.dom.window.document.title || 'New Tab'

// ---- where things are
function hidden(node) {
  for (let n = node; n && n.nodeType === 1; n = n.parentElement) {
    if (n.hidden || n.style.display === 'none' || n.style.visibility === 'hidden') return true
  }
  return false
}

// the box of an element in its page, in page pixels: [x, y, wide, high, fixed]
function box(node) {
  let x = 0, y = 0, wide = null, high = null, fixed = false
  for (let n = node; n && n.nodeType === 1; n = n.parentElement) {
    const s = n.style
    if (s.display === 'contents') continue                      // it has no box of its own, as in a browser
    if (wide === null && s.width) wide = parseFloat(s.width)
    if (high === null && s.height && n.tagName !== 'BODY') high = parseFloat(s.height)
    if (s.left) x += parseFloat(s.left)
    if (s.top) y += parseFloat(s.top)
    if (s.position === 'fixed') { fixed = true; break }
  }
  return wide === null || high === null ? null : [x, y, wide, high, fixed]
}

// every element of a tab that shows something, in the order a browser paints them: fixed ones over the rest
function drawn(t, win = t.dom.window, offset = [0, 0], clip = null, layer = 0) {
  const out = []
  const walk = (node, over) => {
    if (hidden(node)) return
    const level = node.style.position === 'fixed' ? 1 : over
    const b = node.style.display === 'contents' ? null : box(node)
    if (b) {
      const [x, y, wide, high, fixed] = b
      const place = [x + offset[0], y + offset[1] - (fixed ? 0 : win.scrollY), wide, high]
      if (!clip || overlaps(place, clip)) out.push({ node, place, layer: layer + level })
      if (node.tagName === 'IFRAME') {
        if (!t.frames.has(node)) {
          t.frames.set(node, load(new URL(node.getAttribute('src'), t.url).href))
          const child = t.frames.get(node).window
          Object.defineProperty(child, 'parent', { value: {
            postMessage: (data) => win.dispatchEvent(new win.MessageEvent('message', { data })),
          } })
        }
        out.push(...drawn(t, t.frames.get(node).window, [place[0], place[1]], place, level))
      }
    }
    if (node.tagName !== 'SELECT') for (const child of node.children) walk(child, level)     // options are no boxes of their own
  }
  if (win.document.body) for (const child of win.document.body.children) walk(child, 0)
  return out.sort((a, b) => a.layer - b.layer)
}

const overlaps = (a, b) => a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3]
const onScreen = ([x, y, wide, high]) => [view.windowX + x * view.zoom, TOP + y * view.zoom, wide * view.zoom, high * view.zoom]

const ownText = (node) => [...node.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' ').trim()
const words = (node) => node.textContent.replace(/\s+/g, ' ').trim()

function labelOf(node) {
  const aria = node.getAttribute('aria-label')
  if (aria) return aria
  if (node.id) {
    const label = node.ownerDocument.querySelector(`label[for="${node.id}"]`)
    if (label) return words(label)
  }
  return node.title || node.placeholder || ''
}

// what Peekaboo would say of an element, or null when it would not list it
function described(node) {
  const tag = node.tagName
  const role = node.getAttribute('role')
  const item = (ax, kind, label, value = '', actionable = true) => ({ role: ax, roleDescription: kind, label, value, actionable })
  if (tag === 'BUTTON' || role === 'button') return item('AXButton', 'button', labelOf(node) || words(node))
  if (tag === 'A' && node.hasAttribute('href')) return item('AXLink', 'link', labelOf(node) || words(node))
  if (tag === 'SELECT') return item('AXPopUpButton', 'pop up button', labelOf(node), node.options[node.selectedIndex]?.text || '')
  if (tag === 'INPUT') {
    if (node.type === 'checkbox') return item('AXCheckBox', 'checkbox', labelOf(node), String(node.checked))
    if (node.type === 'search') return item('AXTextField', 'search text field', labelOf(node), node.value)
    return item('AXTextField', 'text field', labelOf(node), node.value)
  }
  if (tag === 'TEXTAREA') return item('AXTextArea', 'text entry area', labelOf(node), node.value)
  if (node.getAttribute('contenteditable') === 'true') return item('AXTextArea', 'text entry area', labelOf(node), words(node))
  if (node.getAttribute('aria-busy') === 'true') return item('AXGroup', 'group', labelOf(node), '', false)
  if (role === 'dialog') return item('AXGroup', 'dialog', labelOf(node), '', false)
  if (/^H[1-6]$/.test(tag)) return item('AXHeading', 'heading', words(node), '', false)
  if (tag !== 'OPTION' && tag !== 'IFRAME' && ownText(node)) return item('AXStaticText', 'text', '', ownText(node), false)
  return null
}

function popupItems(t) {
  const { select } = t.popup
  const found = drawn(t).find((d) => d.node === select)
  if (!found) return []
  const [x, y, wide, high] = onScreen(found.place)
  return [...select.options].map((option, i) => ({ option, i, frame: [x, y + high + i * 24, wide, 24] }))
}

const tabFrame = (i) => [view.windowX + 86 + i * 260, 28, 250, 40]
const tabName = (t) => `${titleOf(t)} - Memory usage - ${memory++} MB`

function chrome() {
  const t = tab()
  const bar = tabs.map((other, i) => ({ part: 'tab', i, role: 'AXRadioButton', roleDescription: 'tab', label: tabName(other),
    value: String(i === active), actionable: true, frame: tabFrame(i) }))
  return [...bar,
    { part: 'back', role: 'AXButton', roleDescription: 'button', label: 'Back', value: '', actionable: true, frame: [view.windowX + 10, 100, 32, 32] },
    { part: 'reload', role: 'AXButton', roleDescription: 'button', label: 'Reload', value: '', actionable: true, frame: [view.windowX + 90, 100, 32, 32] },
    { part: 'address', role: 'AXTextField', roleDescription: 'text field', label: 'Address and search bar',
      value: t.address ? t.address.value : t.url.replace(/^https?:\/\//, ''), actionable: true, frame: [view.windowX + 300, 98, 900, 36] }]
}

function snapshot() {
  const t = tab()
  const rows = [{ role: 'AXWindow', roleDescription: 'standard window', label: titleOf(t) + ' - Brave', value: '',
    actionable: false, frame: [view.windowX, WINDOW.y, WINDOW.wide, WINDOW.high] }, ...chrome(),
    { role: 'AXWebArea', roleDescription: 'HTML content', label: titleOf(t), value: '', actionable: false,
      frame: [view.windowX, TOP, WINDOW.wide, WINDOW.y + WINDOW.high - TOP] }]
  let focused = null
  const doc = t.dom.window.document
  for (const d of drawn(t)) {
    const what = described(d.node)
    if (!what) continue
    rows.push({ ...what, frame: onScreen(d.place) })
    const inner = d.node.ownerDocument
    const has = inner === doc ? doc.activeElement : inner.activeElement
    if (!t.address && has === d.node && d.node !== inner.body) focused = rows.length - 1
  }
  if (t.popup) {
    const items = popupItems(t)
    if (items.length) {
      const [x, y, wide] = items[0].frame
      rows.push({ role: 'AXMenu', roleDescription: 'menu', label: 'menu', value: '', actionable: false, frame: [x, y, wide, items.length * 24] })
      for (const it of items) rows.push({ role: 'AXMenuItem', roleDescription: 'menu item', label: it.option.text,
        value: it.i === t.popup.at ? 'highlighted' : '', actionable: true, frame: it.frame })
    }
  }
  if (t.address) focused = rows.findIndex((r) => r.part === 'address')
  const elements = rows.map((r, i) => ({ id: 'elem_' + i, role: r.role, roleDescription: r.roleDescription, label: r.label,
    value: r.value, isActionable: r.actionable, frame: [[r.frame[0], r.frame[1]], [r.frame[2], r.frame[3]]] }))
  return { elements, focused: focused === null || focused < 0 ? null : elements[focused],
    title: titleOf(t) + ' - Brave', window: [view.windowX, WINDOW.y, WINDOW.wide, WINDOW.high] }
}

// what macOS says is at a point of the screen, the innermost element first. Over a tab, Chromium answers with the
// whole tab strip and never with the tab: found in Brave on 2026-12-24
function at(p) {
  if (!tab().popup && inBox(p, [view.windowX, 28, WINDOW.wide, 40])) return [{ role: 'AXGroup', frame: [view.windowX + 86, 28, WINDOW.wide - 86, 40] }]
  return under(p)
}

// what a click at a point of the screen lands on, the innermost element first
function under(p) {
  const t = tab()
  if (t.popup) {
    const hit = popupItems(t).find((it) => inBox(p, it.frame))
    if (hit) return [{ role: 'AXMenuItem', frame: hit.frame, item: hit }, { role: 'AXMenu', frame: hit.frame }]
  }
  const top = chrome().find((c) => inBox(p, c.frame))
  if (top) return [{ role: top.role, frame: top.frame, chrome: top }]
  if (p.y < TOP) return []
  const all = drawn(t)
  const found = [...all].reverse().find((d) => inBox(p, onScreen(d.place)))
  if (!found) return [{ role: 'AXWebArea', frame: [view.windowX, TOP, WINDOW.wide, WINDOW.y + WINDOW.high - TOP] }]
  const chain = []
  for (let n = found.node; n && n.tagName !== 'BODY'; n = n.parentElement) {
    const d = all.find((x) => x.node === n)
    if (d) chain.push({ role: described(n)?.role || 'AXGroup', frame: onScreen(d.place), node: n })
  }
  return chain
}

const fire = (node, type, more = {}) => node.dispatchEvent(new (node.ownerDocument.defaultView.MouseEvent)(type, { bubbles: true, cancelable: true, ...more }))
const editable = (node) => node && (node.tagName === 'TEXTAREA' || node.getAttribute?.('contenteditable') === 'true'
  || (node.tagName === 'INPUT' && !['checkbox', 'radio'].includes(node.type)))

function choose(t, select, option) {
  select.value = option.value
  const win = select.ownerDocument.defaultView
  select.dispatchEvent(new win.Event('input', { bubbles: true }))
  select.dispatchEvent(new win.Event('change', { bubbles: true }))
  t.popup = null
}

function click(p) {
  const t = tab()
  const chain = under(p)
  if (t.popup) {
    if (chain[0]?.item) choose(t, t.popup.select, chain[0].item.option)
    else t.popup = null                                        // a click outside an open menu only closes it
    return
  }
  const top = chain[0]?.chrome
  if (top) {
    t.address = null
    if (top.part === 'tab') active = top.i
    else if (top.part === 'back') back()
    else if (top.part === 'reload') reload()
    else t.address = { value: t.url.replace(/^https?:\/\//, ''), selected: true }
    return
  }
  t.address = null
  const node = chain.find((c) => c.node)?.node
  const doc = node ? node.ownerDocument : t.dom.window.document
  const control = node?.closest('button, a, input, textarea, select, [contenteditable=true], [role=button]')
  t.whole = null
  if (control && !control.disabled) control.focus()
  else doc.activeElement?.blur?.()
  if (!node) { events.push({ seq: ++seq, type: 'click', id: 'nothing', page: 'page' }); return }
  fire(node, 'mousedown')
  fire(node, 'mouseup')
  if (node.tagName === 'SELECT') {
    fire(node, 'click')
    t.popup = { select: node, at: node.selectedIndex, typed: '' }
    return
  }
  const went = fire(node, 'click')
  const link = node.closest('a[href]')
  if (went && link && !link.getAttribute('href').startsWith('#')) {
    const url = new URL(link.getAttribute('href'), t.url).href
    if (link.target === '_blank') newTab(url)
    else go(url)
  }
}

function complete(value) {
  return value && SEARCH_HISTORY.find((s) => s.startsWith(value.toLowerCase()) && s.length > value.length)
}

// a key that writes a letter, into the address bar or the field that has the keyboard
function write(text, kind = 'insertText') {
  const t = tab()
  if (t.address) {
    const a = t.address
    const typed = (a.selected ? '' : a.value.slice(0, a.from ?? a.value.length)) + text
    const full = complete(typed)
    Object.assign(a, full ? { value: full, from: typed.length, selected: false } : { value: typed, from: typed.length, selected: false })
    return
  }
  if (t.popup) {                                              // letters pick the option that starts with them
    t.popup.typed += text.toLowerCase()
    const found = [...t.popup.select.options].findIndex((o) => o.text.toLowerCase().startsWith(t.popup.typed))
    if (found >= 0) t.popup.at = found
    return
  }
  const node = focusedNode()
  if (!node) return
  if (node.tagName === 'SELECT') {
    const found = [...node.options].find((o) => o.text.toLowerCase().startsWith(text.toLowerCase()))
    if (found) choose(t, node, found)
    return
  }
  if (!editable(node)) return
  const win = node.ownerDocument.defaultView
  if (node.getAttribute('contenteditable') === 'true') {
    node.textContent = (t.whole === node ? '' : node.textContent) + text
    t.whole = null
  }
  else {
    const from = node.selectionStart ?? node.value.length, to = node.selectionEnd ?? node.value.length
    node.value = node.value.slice(0, from) + text + node.value.slice(to)
    node.setSelectionRange(from + text.length, from + text.length)
  }
  node.dispatchEvent(new win.InputEvent('input', { bubbles: true, inputType: kind, data: text }))
}

function focusedNode() {
  const t = tab()
  let doc = t.dom.window.document, node = doc.activeElement
  while (node && node.tagName === 'IFRAME' && t.frames.get(node)) node = t.frames.get(node).window.document.activeElement
  return node && node.tagName !== 'BODY' ? node : null
}

function address(value) {
  const t = tab()
  t.address = null
  if (/^(https?:\/\/)?(127\.0\.0\.1|localhost)/.test(value)) go(value.startsWith('http') ? value : 'http://' + value)
  else if (/^\S+\.html(\?\S*)?$/.test(value)) go(value.includes('://') ? value : 'https://' + value)
  else go('http://127.0.0.1/search')
}

function press(chord) {
  const t = tab()
  const parts = chord.toLowerCase().split('+')
  const key = parts.pop()
  const [cmd, ctrl, shift] = ['cmd', 'ctrl', 'shift'].map((m) => parts.includes(m))
  const scroll = (to) => { t.dom.window.scrollTo(0, to) }
  if (cmd) {
    if (key === 'w') closeTab()
    else if (key === 't') { newTab('http://127.0.0.1/newtab'); tab().address = { value: '', selected: true } }
    else if (key === 'l') t.address = { value: t.url.replace(/^https?:\/\//, ''), selected: true }
    else if (key === 'r') reload()
    else if (key === '[' || key === 'left') back()
    else if (shift && (key === ']' || key === '[')) active = (active + (key === ']' ? 1 : tabs.length - 1)) % tabs.length
    else if (/^[1-9]$/.test(key)) active = Math.min(Number(key) - 1, tabs.length - 1)
    else if (key === 'up') scroll(0)
    else if (key === 'down') scroll(1e9)
    else if (key === 'a') { const n = focusedNode(); if (t.address) t.address.selected = true; else if (n?.select) n.select(); else if (editable(n)) t.whole = n }
    else if (key === 'c' || key === 'x') {
      const n = focusedNode()
      if (n && n.value !== undefined && n.selectionEnd > n.selectionStart) copy(n.value.slice(n.selectionStart, n.selectionEnd))
      if (key === 'x' && n?.value !== undefined) write('', 'deleteByCut')
    } else if (key === 'v') paste()
    return
  }
  if (ctrl && key === 'tab') { active = (active + (shift ? tabs.length - 1 : 1)) % tabs.length; return }
  const node = focusedNode()
  if (t.popup) {
    if (key === 'return') choose(t, t.popup.select, t.popup.select.options[t.popup.at])
    else if (key === 'escape') t.popup = null
    else if (key === 'down' || key === 'up') t.popup.at = Math.max(0, Math.min(t.popup.at + (key === 'down' ? 1 : -1), t.popup.select.options.length - 1))
    return
  }
  if (t.address) {
    if (key === 'return') address(t.address.value)
    else if (key === 'escape') t.address = null
    else if (key === 'delete') t.address.value = t.address.selected ? '' : t.address.value.slice(0, -1)
    return
  }
  const doc = node ? node.ownerDocument : t.dom.window.document
  const target = node || doc.body
  const went = target.dispatchEvent(new doc.defaultView.KeyboardEvent('keydown', { key: { return: 'Enter', escape: 'Escape', space: ' ', tab: 'Tab', delete: 'Backspace' }[key] || key, bubbles: true, cancelable: true }))
  if (!went) return
  const height = t.dom.window.innerHeight
  if (key === 'return') {
    if (node?.tagName === 'INPUT' && node.form) node.form.requestSubmit()
    else if (node && (node.tagName === 'TEXTAREA' || node.getAttribute('contenteditable') === 'true')) write('\n', 'insertLineBreak')
    else if (node?.matches('button, a')) fire(node, 'click')
  } else if (key === 'space' && node && !editable(node)) fire(node, 'click')
  else if (key === 'space' && node) write(' ')
  else if (key === 'tab') {
    const all = [...t.dom.window.document.querySelectorAll('input, textarea, select, button, a[href], [contenteditable=true]')]
    const next = all[(all.indexOf(node) + (shift ? all.length - 1 : 1)) % all.length]
    next?.focus()
  } else if (key === 'delete' && editable(node)) {
    if (node.value !== undefined) {
      const from = node.selectionStart, to = node.selectionEnd
      node.setSelectionRange(from === to ? Math.max(0, from - 1) : from, to)
    } else if (t.whole !== node) node.textContent = node.textContent.slice(0, -1)
    write('', 'deleteContentBackward')
  } else if (!editable(node)) {
    if (key === 'pagedown' || key === 'space') scroll(t.dom.window.scrollY + height * 0.9)
    else if (key === 'pageup') scroll(t.dom.window.scrollY - height * 0.9)
    else if (key === 'down') scroll(t.dom.window.scrollY + 40)
    else if (key === 'up') scroll(t.dom.window.scrollY - 40)
    else if (key === 'home') scroll(0)
    else if (key === 'end') scroll(1e9)
  }
}

function paste() {
  const t = tab()
  if (t.address) { write(clipboard); return }
  const node = focusedNode()
  const doc = node ? node.ownerDocument : t.dom.window.document
  const event = new doc.defaultView.Event('paste', { bubbles: true, cancelable: true })
  event.clipboardData = { getData: () => clipboard }
  if ((node || doc.body).dispatchEvent(event) && editable(node)) write(clipboard, 'insertFromPaste')
}

// Peekaboo left to itself writes a field's value letter by letter and reads it back: a field that fills in a
// suggestion answers with other text after the first letter, and it stops there.
function setValue(text) {
  write(text[0])
  const t = tab()
  const node = focusedNode()
  const now = t.address ? t.address.value : node?.value ?? node?.textContent
  if (text.length > 1 && now !== text[0]) return 'indeterminate'
  write(text.slice(1))
  return 'ok'
}

// the field that has the keyboard, as macOS describes it: its kind, frame, text and the cursor's place
function field() {
  const t = tab()
  const { focused } = snapshot()
  if (!focused || !['AXTextArea', 'AXTextField'].includes(focused.role)) return null
  const node = t.address ? null : focusedNode()
  const text = t.address ? t.address.value : node?.value ?? node?.textContent ?? ''
  const from = node?.selectionStart ?? text.length
  return { role: focused.role, frame: focused.frame.flat(), text, at: [from, (node?.selectionEnd ?? from) - from] }
}

const commands = {
  field,
  open: ({ url }) => { newTab(url) },
  reset: ({ url, zoom = 1, windowX = 0, cover = null, extraTabs = [] }) => {
    view = { zoom, windowX, cover }
    tabs = []; active = 0; events = []; stored = new Map(); copy('')
    for (const other of extraTabs) newTab(other)
    newTab(url)
  },
  view: (change) => { Object.assign(view, change) },
  snapshot,
  at: ({ x, y }) => at({ x, y }).map((c) => [c.role, c.frame]),
  // the same with names, as macOS gives them: a text's name is what it says
  names: ({ x, y }) => at({ x, y }).map((c) => {
    const what = c.node ? described(c.node) : null
    return { role: what?.roleDescription || c.role.replace(/^AX/, '').toLowerCase(), label: what?.label || (what?.role === 'AXStaticText' ? what.value : '')
      || c.chrome?.label || c.item?.option.text || '', frame: c.frame }
  }),
  onTop: ({ x, y }) => {
    if (view.cover && inBox({ x, y }, view.cover)) return 'other'
    return inBox({ x, y }, [view.windowX, WINDOW.y, WINDOW.wide, WINDOW.high]) && x >= 0 && x < SCREEN.wide && y < SCREEN.high ? 'brave' : null
  },
  frame: () => [view.windowX, WINDOW.y, WINDOW.wide, WINDOW.high],
  moveWindow: ({ x }) => { view.windowX = x },
  click: ({ x, y }) => { click({ x, y }) },
  type: ({ text, keys }) => {
    if (!keys) return setValue(text)
    for (const letter of text) {
      if (letter === '\n') press('return')
      else write(letter)
    }
    return 'ok'
  },
  press: ({ chord, count = 1 }) => { for (let i = 0; i < count; i++) press(chord) },
  scroll: ({ direction, amount }) => {
    const t = tab()
    if (t.popup) return
    const win = t.dom.window
    const by = (direction === 'down' ? 1 : direction === 'up' ? -1 : 0) * amount * TURN / view.zoom
    win.scrollTo(0, win.scrollY + by)
  },
  title: () => titleOf(tab()) + ' - Brave',
  tabs: () => tabs.map((t, i) => ({ title: tabName(t), shown: i === active, frame: tabFrame(i) })),
  chooseTab: ({ i }) => { tab().address = null; active = i },
  state: () => {
    const t = tab()
    const doc = t.dom.window.document
    return { url: t.url, title: titleOf(t), tabs: tabs.map(titleOf), clipboard, scrollY: t.dom.window.scrollY,
      text: doc.body ? doc.body.textContent : '', problems }
  },
  events: () => { const out = events; events = []; return out },
  clipboard: ({ text }) => { if (text !== undefined) copy(text); return { text: clipboard, number: copies } },
}

for await (const line of createInterface({ input: process.stdin })) {
  const { id, cmd, ...args } = JSON.parse(line)
  let reply
  try {
    reply = { id, result: (await commands[cmd](args)) ?? null }
  } catch (error) {
    reply = { id, error: error.stack || String(error) }
  }
  await new Promise((done) => setImmediate(done))
  process.stdout.write(JSON.stringify(reply) + '\n')
}
process.exit(0)

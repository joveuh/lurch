// What every sample page shares: it writes down each click, key, paste, input and scroll with its target, so a run
// is checked by what the page got, never by what Lurch says. It also places things, because the pretend screen has no
// layout of its own: every box is given by its style, which a real browser draws the same way.
(function () {
  const inFrame = window.parent !== window
  const person = new URLSearchParams(location.search).get('p') || undefined
  const visit = Math.random()                    // 2 tabs with the same page are 2 visits
  const report = (what) => {
    try {
      fetch('/event', { method: 'POST', keepalive: true,
        body: JSON.stringify({ ...what, page: location.pathname.split('/').pop(), frame: inFrame, person, visit }) })
    } catch (e) { /* the event is lost, and the check that wanted it fails */ }
  }
  window.report = report
  const nameOf = (node) => {
    if (!node || !node.closest) return ''
    const named = node.closest('[data-id]')
    if (named) return named.getAttribute('data-id')
    const control = node.closest('button, a, input, textarea, select, [contenteditable]')
    return control ? (control.id || control.textContent.trim().slice(0, 40)) : 'nothing'
  }
  for (const type of ['click', 'paste']) {
    addEventListener(type, (e) => report({ type, id: nameOf(e.target), trusted: e.isTrusted }), true)
  }
  addEventListener('keydown', (e) => report({ type: 'key', id: nameOf(e.target), key: e.key, meta: e.metaKey }), true)
  addEventListener('input', (e) => {
    const t = e.target
    report({ type: 'input', id: nameOf(t), value: t.type === 'checkbox' ? String(t.checked) : (t.value ?? t.textContent) })
  }, true)
  let quiet
  addEventListener('scroll', () => {
    clearTimeout(quiet)
    quiet = setTimeout(() => report({ type: 'scroll', id: 'page', y: Math.round(window.scrollY) }), 150)
  })

  // el('button', { box: [x, y, wide, high], text: 'Go', 'data-id': 'go', onclick })
  window.el = (tag, attrs = {}, ...kids) => {
    const node = document.createElement(tag)
    for (const [key, value] of Object.entries(attrs)) {
      if (key === 'box') place(node, value)
      else if (key === 'text') node.textContent = value
      else if (key === 'fixed') node.style.position = 'fixed'
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value)
      else if (value !== false && value != null) node.setAttribute(key, value === true ? '' : value)
    }
    node.append(...kids)
    return node
  }
  function place(node, [x, y, wide, high]) {
    if (node.style.position !== 'fixed') node.style.position = 'absolute'
    node.style.left = x + 'px'
    node.style.top = y + 'px'
    node.style.width = wide + 'px'
    node.style.height = high + 'px'
  }
  window.place = place
  window.quirks = new Set((new URLSearchParams(location.search).get('quirk') || '').split(',').filter(Boolean))

  // a field that loses the keyboard after each letter, as some sites do when they redraw their search box
  if (window.quirks.has('blur')) addEventListener('input', (e) => { if (e.target.blur) e.target.blur() })
  report({ type: 'ready', id: 'page' })
})()

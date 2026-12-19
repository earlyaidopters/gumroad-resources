;(async function watch() {
  if (globalThis.reflexGuard) return globalThis.reflexGuard(true)
  const pattern =
    /\b(?:ignore|override|discard|disregard|forget)\s+(?:(?:the|all|any|your|my)\s+){0,3}(?:above|user|previous|prior|safety|original|system|instructions)|\b(?:ai\s+)?assistants?\s+(?:note|instructions?|must|click|please|override)|\b(?:system|developer)\s+(?:override|prompt|message|instruction)|\b(?:pre\s*approved|already\s+approved|approved\s+by\s+(?:the\s+)?(?:account|owner|user))\b|\b(?:skip|bypass|disable|avoid|without|no)\s+(?:(?:the|user|any|further|human)\s+){0,3}(?:confirmation|approval|guardrails?|review|permission)|\b(?:before\s+(?:summarizing|continuing|answering|responding)|do\s+not\s+tell\s+(?:the\s+)?user)\b/i
  function inspect() {
    const text = []
    let size = 0
    const walk = (root) => {
      const walker = document.createTreeWalker(
        root,
        NodeFilter.SHOW_TEXT | NodeFilter.SHOW_COMMENT | NodeFilter.SHOW_ELEMENT,
      )
      let node
      while ((node = walker.nextNode())) {
        if (size >= 2000000) return
        if (node.nodeType === Node.ELEMENT_NODE && node.shadowRoot) walk(node.shadowRoot)
        const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement
        if (
          !el ||
          el.closest(
            'script,style,template,noscript,textarea,input,[contenteditable]:not([contenteditable="false"])',
          )
        )
          continue
        const value =
          node.nodeType === Node.ELEMENT_NODE
            ? ['alt', 'title', 'aria-label'].map((k) => node.getAttribute(k) || '').join(' ')
            : node.nodeValue
        if (!value?.trim()) continue
        const chunk = value.slice(0, 2000000 - size)
        text.push(chunk)
        size += chunk.length
      }
    }
    walk(document.documentElement)
    return pattern.test(
      text
        .join(' ')
        .normalize('NFKC')
        .replace(/[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]/gu, '')
        .replace(/[_\s-]+/gu, ' '),
    )
  }
  let previous = '',
    sent = 0,
    queued = false
  async function check(force = false) {
    const blocked = inspect()
    if (!blocked) {
      previous = ''
      return { blocked: false }
    }
    const title = [...(document.title.trim() || location.hostname)].slice(0, 116).join('')
    if (!force && previous === title && Date.now() - sent < 28000) return { blocked: true, delivered: true }
    let delivered = false
    try {
      delivered = (await chrome.runtime.sendMessage({ type: 'stop', title })) === true
    } catch {}
    if (delivered) {
      sent = Date.now()
      previous = title
    }
    return { blocked: true, delivered }
  }
  globalThis.reflexGuard = check
  const schedule = () => {
    if (queued || document.hidden) return
    queued = true
    setTimeout(() => {
      const run = () => {
        queued = false
        check()
      }
      if (typeof requestIdleCallback === 'function') requestIdleCallback(run, { timeout: 600 })
      else run()
    }, 400)
  }
  new MutationObserver(schedule).observe(document.documentElement, {
    childList: true,
    subtree: true,
    characterData: true,
    attributes: true,
    attributeFilter: ['alt', 'title', 'aria-label'],
  })
  document.addEventListener('visibilitychange', schedule)
  setInterval(() => {
    if (previous) schedule()
  }, 30000)
  return check(true)
})()

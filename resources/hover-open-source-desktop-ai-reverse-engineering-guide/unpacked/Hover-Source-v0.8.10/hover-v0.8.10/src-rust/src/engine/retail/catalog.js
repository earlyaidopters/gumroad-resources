// Evaluated only in an isolated, read-only store view. No bridge to app
// commands, user credentials, or local files. Rust checks every returned field.
function readStore({ step, expected, selected, shortlist }) {
  if (location.origin !== 'https://www.bestbuy.ca' || location.pathname !== expected) return null
  const one = (selector, root = document) => root.querySelector(selector)
  const all = (selector, root = document) => Array.from(root.querySelectorAll(selector))
  const text = (node, length = 240) => (node?.textContent || node?.innerText || '').replace(/\s+/g, ' ').trim().slice(0, length)
  // Close only the store's modal notice. Never accept cookies, change
  // privacy preferences or touch consent forms.
  const notice = one('#onetrust-policy-title')?.closest('[role="dialog"][aria-modal=true]')
  const close = notice?.querySelector('button.onetrust-close-btn-handler[aria-label="Close"]')
  if (
    close &&
    close.getClientRects().length &&
    !close.closest('form') &&
    !close.disabled &&
    !close.dataset.hoverDismissed &&
    !text(close)
  ) {
    close.dataset.hoverDismissed = '1'
    close.click()
  }
  // A denial is a terminal page, even when there is no <main>. Do not
  // reload it, change identity, interact with a challenge or seek an API.
  const headingText = text(one('h1'), 90)
  if (
    /^(access denied|request (?:rejected|blocked)|verify (?:that )?you are human|are you a robot\??|just a moment[.]*|security check)$/i.test(
      headingText || document.title.trim(),
    ) ||
    (!one('main') && /(?:permission to access|request was blocked)\b/i.test(text(document.body, 425)))
  ) {
    return { storeDenied: true }
  }
  const main = one('main')
  if (!main) return null
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches
  const show = (element, strong = false) => {
    if (!element || !element.getClientRects().length) return
    const color = strong ? 'rgba(0,100,236,0.96)' : 'rgba(4,141,222,.77)'
    const ring = { boxShadow: '0 0 0 3px ' + color + ',0 6px 24px rgba(30,107,208,.2)', borderRadius: '10px' }
    element.animate([ring, ring, { boxShadow: 'none', borderRadius: '10px' }], {
      duration: reduce ? 420 : strong ? 1800 : 1100,
      easing: 'ease-out',
    })
  }
  const focus = (node, block = 'center') => {
    if (!node) return
    node.scrollIntoView({ block, behavior: reduce ? 'instant' : 'smooth', inline: 'nearest' })
    show(node, true)
  }
  const price = (root) => {
    const box = one('[data-testid="product-pricing"]', root)
    return (
      one('meta[itemprop="price"]', box || root)?.content ||
      text(box).match(/\$\s*[\d,.]+/)?.[0] ||
      ''
    ).replace(/[$,\s]/g, '')
  }
  const availability = (root) =>
    text(
      one('[data-testid="product-availability"]', root) || one('[data-testid="shipping-container"]', root),
      130,
    )
  if (step === 'list' || step === 'compare' || step === 'select') {
    const tiles = all('[data-testid="product-tile"]', main).slice(0, 32)
    const items = []
    for (const tile of tiles) {
      const link = all('a[href*="/en-ca/product/"]', tile).find(
        (a) => a.origin === location.origin && text(a).length > 6,
      )
      if (!link || !link.getClientRects().length) continue
      const path = link.pathname
      if (step === 'select') {
        if (path !== selected) continue
        focus(tile)
        return true
      }
      if (step === 'compare') {
        if (shortlist.includes(path) && !items.includes(path)) {
          if (!items.length) tile.scrollIntoView({ block: 'center', behavior: 'instant' })
          show(tile)
          items.push(path)
        }
        continue
      }
      const meta = text(one('[itemprop="name"]', tile)) || text(link)
      const rating = one('a[aria-label*="out of 5"]', tile)?.getAttribute('aria-label') || ''
      items.push({
        path,
        name: meta,
        price: price(tile),
        rating: rating.slice(0, 90),
        availability: availability(tile),
      })
    }
    if (step === 'select') return false
    if (step === 'compare') return items
    return { items, empty: /\b(?:no results|0 results|couldn.t find any)\b/i.test(text(main, 550)) }
  }
  const heading = one('h1', main)
  if (!heading || !text(heading)) return null
  const overview = all('h2,h3', main).find((n) => text(n) === 'Overview')?.parentElement
  if (step === 'product') {
    const block = one('[data-testid="product-pricing"]', main)
    if (!block || !price(main)) return null
    return {
      name: text(heading),
      price: price(main),
      availability: availability(main),
      overview: text(overview, 620).replace(/^Overview\s*/, ''),
    }
  }
  if (step === 'details') {
    show(heading, true)
    show(one('[data-testid="product-pricing"]', main))
    show(overview)
    return true
  }
  const button = one('button[data-automation="reviews-expandable-button"]', main)
  const section = one('[data-testid="reviews"]', main)
  if (step === 'expand') {
    if (!button || !/customer reviews/i.test(text(button)) || button.closest('form') || button.disabled)
      return false
    if (button.getAttribute('aria-expanded') === 'false') button.click()
    focus(button, 'center')
    return true
  }
  if (
    ['reviews', 'show_review'].includes(step) &&
    section &&
    button?.getAttribute('aria-expanded') === 'true'
  ) {
    const reviews = all('h3[class*="reviewTitle"]', section)
      .slice(0, 6)
      .map((node) => {
        const body = all('p:not(.sr-only)', node.parentElement).find((n) => text(n).length > 22)
        return { node, title: text(node, 100), body: text(body, 300) }
      })
      .filter((v) => v.body.length > 22 && v.body !== v.title)
    if (step === 'show_review') {
      const match = reviews[selected.index]
      if (!match || match.title !== selected.title || match.body !== selected.body) return false
      focus(match.node.parentElement)
      return true
    }
    const summary = text(section, 320).match(/([\d.]+)\s+Average rating based on ([\d,]+) reviews?/i)
    return {
      reviews: reviews.map(({ title, body }) => ({ title, body })),
      stars: summary?.[1] || '',
      count: summary?.[2]?.replace(/,/g, '') || '',
    }
  }
  return null
}

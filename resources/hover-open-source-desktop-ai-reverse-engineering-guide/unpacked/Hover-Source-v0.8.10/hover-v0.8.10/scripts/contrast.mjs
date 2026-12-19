import { PNG } from 'pngjs'
const luminance = ([r, g, b]) =>
  [r, g, b]
    .map((x) => x / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((s, v, i) => s + [0.2126, 0.7152, 0.0722][i] * v, 0)
const contrast = (a, b) => {
  const x = luminance(a),
    y = luminance(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}
// Axe cannot resolve every gradient or canvas. Inspect real background samples
// under visible text in this disposable page. Report the lower quartile along
// the centre line. This catches regressions. Full conformance requires a human review.
export async function sampleContrast(page) {
  const nodes = await page.evaluate(() => {
    const result = []
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
    function add(e, s, rects, style, placeholder = false) {
      if (
        !s.trim() ||
        !e ||
        !e.getClientRects().length ||
        style.visibility === 'hidden' ||
        e.closest(
          '[hidden],button:disabled,select:disabled,:disabled,svg,option,script,style,template,noscript,[aria-disabled="true"]',
        )
      )
        return
      let opacity = Number(style.opacity)
      for (let p = e.parentElement; p; p = p.parentElement) opacity *= Number(getComputedStyle(p).opacity)
      if (opacity < 0.1) return
      const f = style.color.match(/[\d.]+/g)?.map(Number)
      if (!f || f.length < 3) return
      opacity *= f[3] ?? 1
      const size = parseFloat(style.fontSize)
      const large = size >= 24 || (size >= 18.66 && parseInt(style.fontWeight) >= 700)
      for (let r of rects) {
        if (
          r.width < 3 ||
          r.height < 7 ||
          r.bottom < 1 ||
          r.top > innerHeight ||
          r.right < 1 ||
          r.left > innerWidth
        )
          continue
        let x1 = Math.max(0, r.left),
          x2 = Math.min(innerWidth, r.right),
          y1 = Math.max(0, r.top),
          y2 = Math.min(innerHeight, r.bottom)
        for (let p = e; p; p = p.parentElement)
          if (/hidden|auto|scroll|clip/.test(getComputedStyle(p).overflow)) {
            const b = p.getBoundingClientRect()
            x1 = Math.max(b.left, x1)
            x2 = Math.min(b.right, x2)
            y1 = Math.max(b.top, y1)
            y2 = Math.min(b.bottom, y2)
          }
        if (x2 - x1 < 4 || y2 - y1 < 5) continue
        const y = Math.floor((y1 + y2) / 2),
          coords = []
        for (let x = Math.floor(x1 + 1); x < x2 - 1; x += Math.max(2, Math.ceil((x2 - x1) / 18))) {
          const under = document.elementFromPoint(x, y)
          if (
            under &&
            (under === e || e.contains(under) || (under.contains(e) && style.pointerEvents === 'none'))
          )
            coords.push([x, y])
        }
        if (!coords.length) continue
        const selector = [
          e.parentElement?.className,
          e.tagName + (e.id ? '#' + e.id : e.className ? '.' + e.className : ''),
        ].join(' ')
        result.push({ selector, text: s.trim().slice(0, 56), f, size, opacity, large, coords, placeholder })
      }
    }
    let cur
    while ((cur = walker.nextNode())) {
      if (!cur.nodeValue.trim() || cur.parentElement.closest('textarea')) continue
      let el = cur.parentElement,
        r = document.createRange()
      r.selectNodeContents(cur)
      add(el, cur.nodeValue, r.getClientRects(), getComputedStyle(el))
    }
    for (const e of document.querySelectorAll('input,select,textarea')) {
      const placeholder = !e.value && !!e.placeholder
      add(
        e,
        e.value || e.placeholder || '',
        e.getClientRects(),
        getComputedStyle(e, placeholder ? '::placeholder' : null),
        placeholder,
      )
    }
    return result
  })
  const hide = await page.addStyleTag({
    content:
      '* { -webkit-text-fill-color:transparent!important; text-shadow:none!important; caret-color:transparent!important;} ::placeholder{-webkit-text-fill-color:transparent!important;text-shadow:none!important;}',
  })
  let pixels
  try {
    pixels = PNG.sync.read(await page.screenshot({ omitBackground: true, animations: 'disabled' }))
  } finally {
    await hide.evaluate((e) => e.remove())
  }
  const { data, width } = pixels
  let n = 0,
    hidden = 0,
    issues = []
  for (const { coords, f, large, opacity, ...info } of nodes) {
    let ratios = []
    for (const [x, y] of coords) {
      const i = (y * width + x) * 4
      if (data[i + 3] < 210) continue
      let bg = Array.from(data.subarray(i, i + 3))
      let fg = bg.map((v, i) => Math.round(v * (1 - opacity) + f[i] * opacity))
      ratios.push({ r: contrast(fg, bg), bg })
    }
    if (!ratios.length) {
      hidden++
      continue
    }
    n++
    ratios.sort((a, b) => a.r - b.r)
    let min = ratios[Math.floor((ratios.length - 1) * 0.25)]
    if (min.r < (large ? 3 : 4.5)) issues.push({ ...info, opacity, ratio: +min.r.toFixed(2), bg: min.bg, f })
  }
  return { sampled: n, transparent: hidden, issues }
}

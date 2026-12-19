// Compact, static line illustrations generated once when assembling the app.
// A hidden view costs no paint loop, layout observer or network request.
const draw = (n, fn) => Array.from({ length: n }, (_, i) => fn(i, n === 1 ? 0 : i / (n - 1))).join('')
const q = (n) => Number(n.toFixed(2))
function glint(x, y, size = 1) {
  return `<path transform="translate(${x} ${y}) scale(${size})" stroke="none" fill="#a1c8ec" d="M0 -6Q.6 -.8 5 0Q.6 .8 0 6Q-.6 .8 -5 0Q-.6 -.8 0 -6"/>`
}
function frame(body, ink = '#a1c8ec', edge = '#396caa') {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 124" width="240" height="124">
<defs>
<linearGradient id="metal" gradientUnits="userSpaceOnUse" x1="64" x2="174" y1="15" y2="101">
<stop stop-color="${edge}"/><stop offset=".42" stop-color="${ink}"/><stop offset="1" stop-color="${edge}"/>
</linearGradient>
<linearGradient id="shade" x1="0" y1="0" x2=".75" y2="1">
<stop stop-color="${ink}" stop-opacity=".18"/><stop offset="1" stop-color="${edge}" stop-opacity=".02"/>
</linearGradient>
<radialGradient id="glow"><stop stop-color="${ink}" stop-opacity=".10"/><stop offset=".6" stop-color="${edge}" stop-opacity=".055"/><stop offset="1" stop-color="${edge}" stop-opacity="0"/></radialGradient>
</defs>
<ellipse cx="120" cy="63" rx="116" ry="60" fill="url(#glow)"/>
<g fill="none" stroke="url(#metal)" stroke-width=".95" stroke-linejoin="round" stroke-linecap="round">
${draw(39, (i) => `<circle cx="${26 + ((i * 29) % 192)}" cy="${13 + ((i * i * 17) % 97)}" r="${i % 11 === 0 ? 1.05 : 0.55}" stroke="none" fill="${ink}" opacity="${q(0.23 + (i % 5) * 0.09)}"/>`)}
${body}</g></svg>`
}
const sphere = frame(
  `
<g transform="rotate(-21 120 62)">
<circle cx="120" cy="62" r="43" fill="url(#shade)" stroke-width="1.5"/>
${draw(9, (_, a) => `<ellipse cx="120" cy="62" rx="${q(43 * Math.sin(0.11 + a * 1.28))}" ry="43" opacity=".66" stroke-width=".75"/>`)}
${draw(13, (_, a) => {
  const y = q((a - 0.5) * 80),
    x = q(Math.sqrt(43 * 43 - y * y))
  return `<path d="M${120 - x} ${62 + y} Q120 ${q(62 + y + 14 * (x / 43) ** 2)} ${120 + x} ${62 + y}" opacity=".69" stroke-width=".7"/>`
})}
<path d="M78 53C10 42 40 88 132 84S221 46 162 54" stroke-width="1.25"/>
<path d="M74 58C14 55 61 96 145 85S207 55 169 57" opacity=".45" stroke-width=".65"/>
<circle cx="181" cy="77" r="3.8" fill="#a1c8ec" stroke="#a1c8ec" stroke-width=".6"/>
</g>${glint(63, 44, 1.1) + glint(164, 19, 0.68) + glint(136, 54, 0.68)}`,
  '#a1c8ec',
  '#396caa',
)
const notes = frame(`
${draw(
  3,
  (i) => `<g transform="translate(0 ${(2 - i) * 15})">
<path d="M66 43 120 17 174 43 174 54 120 80 66 54Z" fill="#193862"/>
${draw(4, (k) => `<path d="M67 ${44 + 2.6 * k} 120 ${70 + 2.6 * k} 173 ${44 + 2.6 * k}" stroke-width=".7" opacity=".75"/>`)}
<path d="M66 43 120 17 174 43 120 69Z" fill="#193862"/>
<path d="M66 43 120 17 174 43 120 69Z" fill="url(#shade)" stroke-width="1.3"/>
</g>`,
)}
<path d="M102 35l33 16m-40-13 33 16m-40-13 24 12" opacity=".88"/>
<path d="M129 21l-16 8 4.5 .75 .5 2.5L135 24Z" fill="#a1c8ec"/>
${glint(71, 20, 0.8) + glint(180, 73, 1.25)}`)
const plane = frame(
  `
<path d="M25 91C57 33 105 66 88 82C72 98 60 79 93 64L116 53" stroke-dasharray="3 4" opacity=".8"/>
<path d="m83 49 100-27-43 75-18-24-21 13 4-23Z" fill="url(#shade)" stroke-width="1.45"/>
<path d="M105 63 183 22 117 69 140 97M117 69 101 86" stroke-width="1.3"/>
${draw(7, (i) => `<path d="M${106 + i * 1.6} ${65 + i * 0.55}l${q(-3 + i * 0.22)} ${q(16 - i * 1.5)}" opacity=".75" stroke-width=".7"/>`)}
<path d="m121 88-13 11m8-4-6 5" opacity=".55"/>
${glint(77, 30, 0.85) + glint(171, 83, 0.65)}`,
  '#a1c8ec',
  '#396caa',
)
const hills = frame(`
<circle cx="137" cy="46" r="23" fill="url(#shade)"/>
${draw(14, (i, t) => {
  const y = q(13 + t * 19),
    x = q(Math.sqrt(23 ** 2 - (y - 18) ** 2))
  return `<path d="M${137 - x} ${y + 28}h${2 * x}" stroke-width=".8" opacity="${q(0.25 + 0.65 * t)}"/>`
})}
<path d="M38 80 90 37 140 81M107 49l11-11 29 32 22-13 33 28" stroke-width="1.3"/>
${draw(12, (i, t) => `<path d="M${38 + q(t * 26)} ${80 + i * 1.25}L${90 - i} ${37 + 4 * i}L${140 - i} ${81 + i}" opacity="${q(0.76 - t * 0.56)}" stroke-width=".72"/>`)}
${draw(8, (i, t) => `<path d="M${104 + i * 3} ${88 + i * 1.7}l${q(65 - t * 19)} ${q(-31 + 23 * t)} 33 ${q(28 - 21 * t)}" opacity=".68" stroke-width=".65"/>`)}
<path d="M34 86h65m-45 6h56m9 8h48" opacity=".7"/>
${glint(58, 45, 0.7) + glint(186, 35, 1.2)}`)
function timbre(mode) {
  const muted = mode === 'text'
  const polar = mode === 'fish' || mode === 'duplex'
  const curve = draw(37, (i, a) => {
    const x = 33 + 174 * a,
      y = 62
    const h = muted
      ? 1
      : 3 +
        Math.pow(Math.sin(a * Math.PI), 1.4) *
          (12 + 28 * Math.abs(Math.cos(a * (mode === 'fish' ? 10 : 14) + 0.9)))
    return `<path d="M${q(x)} ${q(y - h)}v${q(2 * h)}" opacity="${q(0.3 + 0.65 * Math.sin(a * Math.PI))}" stroke-width="1.55"/>`
  })
  const loops = draw(
    30,
    (i, a) =>
      `<ellipse cx="120" cy="62" rx="${q(46 - a * 12)}" ry="${q(43 - a * 30)}" transform="rotate(${q(i * 5.7)} 120 62)" opacity="${q(0.34 + 0.4 * Math.cos(a * 3) ** 2)}" stroke-width=".76"/>`,
  )
  return frame(
    `${polar ? loops : curve}${polar ? '<path d="M35 62h23l3-4 3 9 3-5h12m82 0h10l3-5 3 9 3-4h25" opacity=".75"/>' : ''}${glint(62, 28, 0.9) + glint(182, 84, 0.63)}`,
    ...(mode === 'fish'
      ? ['#a1c8ec', '#396caa']
      : mode === 'duplex'
        ? ['#a1c8ec', '#396caa']
        : mode === 'gemini4'
          ? ['#a1c8ec', '#396caa']
          : []),
  )
}
export const illustrations = {
  sphere,
  notes,
  plane,
  hills,
  ...Object.fromEntries(
    ['fish', 'gemini', 'gemini4', 'duplex', 'text'].map((k) => ['instrument-' + k, timbre(k)]),
  ),
}

import { notices } from './notices.mjs'
import { illustrations } from './illustrations.mjs'
import { build, transform } from 'esbuild'
import { mkdir, copyFile, readFile, writeFile, readdir, unlink } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
process.chdir(fileURLToPath(new URL('..', import.meta.url)))
const isolated = process.argv[2] === '--stage'
if (process.argv.length !== (isolated ? 4 : 2))
  throw new Error('Use build.mjs [--stage <empty parent directory>]')
const dist = isolated ? resolve(process.argv[3], 'dist') : resolve('dist')
// Each installer owns a fresh destination. Never prune chunks while another target is compiling.
await mkdir(dist, { recursive: !isolated })
const icons =
  'waveform arrow-up-left phone-disconnect crosshair cursor-click cursor clipboard check-circle check caret-down caret-right arrow-up arrow-right arrow-square-out sliders-horizontal dots-six-vertical x stop-circle stop pause play power microphone microphone-slash notebook brain plugs-connected plugs globe-hemisphere-west globe magnifying-glass stack stack-simple database download-simple upload-simple text-t image-square image calendar-blank envelope-simple shield-check shield-warning warning-circle lock-key lock eye list plus minus copy trash lightning fingerprint folder-open monitor arrow-clockwise arrow-counter-clockwise circle circle-dashed circle-half squares-four terminal briefcase link map-pin question code timer pulse chat-circle-text chats-circle speaker-high wrench user keyboard compass arrow-left files bell'
    .toLowerCase()
    .split(' ')
const collection = {}
for (const name of icons) {
  try {
    collection[name] = await readFile(
      resolve('node_modules/@phosphor-icons/core/assets/regular', name + '.svg'),
      'utf8',
    )
  } catch {
    if (!['simple-notebook', 'broadcast'].includes(name)) throw new Error('Unknown icon ' + name)
  }
}
// Fail the build when the interface references an icon the sprite lacks.
// A missing symbol renders as an empty box and is easy to ship unnoticed.
{
  const { readdir } = await import('node:fs/promises')
  const used = new Set()
  for (const file of await readdir('public')) {
    if (!/\.(js|html)$/.test(file)) continue
    const text = await readFile(resolve('public', file), 'utf8')
    for (const m of text.matchAll(/\bicon\(\s*['"]([a-z][a-z0-9-]*)['"]/g)) used.add(m[1])
    for (const m of text.matchAll(/#i-([a-z][a-z0-9-]*)/g)) used.add(m[1])
    for (const m of text.matchAll(/\bicon:\s*['"]([a-z][a-z0-9-]*)['"]/g)) used.add(m[1])
  }
  const missing = [...used].filter((name) => !(name in collection)).sort()
  if (missing.length) throw new Error('Icons used by the interface but missing from the sprite: ' + missing.join(', '))
}
const svg = await readFile('scripts/brand.svg', 'utf8')
const entries = Object.entries(collection)
  .map(
    ([name, s]) =>
      '<symbol id="i-' +
      name +
      '" viewBox="0 0 256 256">' +
      s.slice(s.indexOf('>') + 1, s.lastIndexOf('</svg>')) +
      '</symbol>',
  )
  .join('')
const html = (await readFile('public/index.html', 'utf8')).replace(
  '<body>',
  '<body><svg class="symbols" aria-hidden="true" width="0" height="0">' + entries + '</svg>',
)
await writeFile(join(dist, 'index.html'), html)
await writeFile(join(dist, 'brand.svg'), svg)
await copyFile('public/firecrawl.png', join(dist, 'firecrawl.png'))
for (const [name, source] of Object.entries(illustrations)) {
  if (/NaN|undefined|Infinity/.test(source)) throw Error('Invalid artwork in ' + name)
  await writeFile(join(dist, name + '.svg'), source)
}
for (const folder of ['geist', 'geist-mono'])
  await copyFile(
    'node_modules/@fontsource-variable/' + folder + '/files/' + folder + '-latin-wght-normal.woff2',
    join(dist, folder + '.woff2'),
  )
for (const face of ['normal', 'italic'])
  await copyFile(
    'node_modules/@fontsource-variable/newsreader/files/newsreader-latin-standard-' + face + '.woff2',
    join(dist, 'display-' + face + '.woff2'),
  )
const cssOut = await transform(await readFile('public/app.css', 'utf8'), {
  loader: 'css',
  minify: true,
  target: ['safari17', 'chrome120'],
})
await writeFile(join(dist, 'app.css'), cssOut.code)
for (const name of ['input-worklet.js', 'studio-input.js']) {
  const jsOut = await transform(await readFile('public/' + name, 'utf8'), {
    loader: 'js',
    minify: true,
    legalComments: 'none',
    charset: 'ascii',
    target: ['safari17', 'chrome120'],
  })
  await writeFile(join(dist, name), jsOut.code)
}
const bundle = await build({
  metafile: true,
  plugins: [notices()],
  entryPoints: { app: 'public/app.js' },
  outdir: dist,
  bundle: true,
  minify: true,
  splitting: true,
  legalComments: 'none',
  charset: 'ascii',
  target: ['safari17', 'chrome120'],
  platform: 'browser',
  format: 'esm',
  chunkNames: 'part-[hash]',
})
if (!isolated) {
  const files = new Set(Object.keys(bundle.metafile.outputs).map((file) => resolve(file)))
  for (const name of await readdir(dist)) {
    const file = join(dist, name)
    if (/^part-[A-Z0-9]+\.js$/.test(name) && !files.has(file)) {
      await unlink(file).catch((error) => {
        if (error.code !== 'ENOENT') throw error
      })
    }
  }
}
console.log('Built local desktop assets')

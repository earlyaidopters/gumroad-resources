// Load the license text from the versions actually shipped in the webview.
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'

const packages = [
  '@fishaudio/agent-client',
  '@fishaudio/agent-protocol',
  'livekit-client',
  '@tauri-apps/api',
  'diff',
  'dompurify',
  'markdown-it',
  'entities',
  'linkify-it',
  'mdurl',
  'punycode.js',
  'uc.micro',
  '@phosphor-icons/core',
  '@fontsource-variable/geist',
  '@fontsource-variable/geist-mono',
  '@fontsource-variable/newsreader',
]

export function notices() {
  return {
    name: 'interface-notices',
    setup(builder) {
      builder.onResolve({ filter: /^ui:licenses$/ }, () => ({ namespace: 'licenses', path: 'ui' }))
      builder.onLoad({ filter: /.*/, namespace: 'licenses' }, async () => {
        const files = await Promise.all(
          packages.map(async (name) => {
            const dir = resolve('node_modules', name)
            const meta = JSON.parse(await readFile(resolve(dir, 'package.json'), 'utf8'))
            const file = { '@tauri-apps/api': 'LICENSE-MIT', 'punycode.js': 'LICENSE-MIT.txt', 'uc.micro': 'LICENSE.txt' }[name] || 'LICENSE'
            let terms = (await readFile(resolve(dir, file), 'utf8')).replaceAll('\r\n', '\n').trim()
            if (name.startsWith('@fontsource-variable/')) {
              // Both faces have the same owner. Retain the attribution once and
              // the complete OFL without the font index's project links.
              const [index, ...license] = terms.split('\n')
              const owners = [...new Set(index.match(/Copyright \d{4} The [a-z ]+ Project Authors/gi))]
              if (owners.length !== 1 || !terms.includes('SIL Open Font License'))
                throw Error('Check font attribution for ' + name)
              terms = [owners[0], ...license].join('\n')
            }
            return { name, version: meta.version, terms }
          }),
        )
        return { contents: JSON.stringify({ files }), loader: 'json' }
      })
    },
  }
}

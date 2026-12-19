import { zipSync, unzipSync } from 'fflate'
import { readFile, mkdir, writeFile } from 'node:fs/promises'
import assert from 'node:assert/strict'
const names = ['manifest.json', 'popup.html', 'popup.css', 'popup.js', 'watch.js', 'worker.js']
const files = {}
for (const name of names) files[name] = new Uint8Array(await readFile('browser-guard/' + name))
assert.equal(JSON.parse(new TextDecoder().decode(files['manifest.json'])).manifest_version, 3)
const archive = zipSync(files, { level: 9, mtime: new Date('2024-01-01T12:00:00Z') })
await mkdir('release', { recursive: true })
const path = 'release/Hover-Browser-Guard.zip'
await writeFile(path, archive)
const extracted = unzipSync(new Uint8Array(await readFile(path)))
assert.deepEqual({ ...extracted }, files)
console.log('Browser guard archive verified')

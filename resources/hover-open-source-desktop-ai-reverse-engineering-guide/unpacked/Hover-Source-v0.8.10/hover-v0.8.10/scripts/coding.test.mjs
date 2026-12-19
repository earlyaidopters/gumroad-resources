import test from 'node:test'
import assert from 'node:assert/strict'
import { applyPatch } from 'diff'
import { makePatch, sourceName } from '../public/coding.js'
import { safe } from '../public/layout.js'
test('Patch output round-trips through a unified diff and preserves newlines', () => {
  const original = 'function compute() {\n  return 0\n}\n'
  const changed = original.replace('0', '10')
  const patch = makePatch('calc.js', original, changed)
  assert.match(patch, /--- a\/calc.js/)
  assert.match(patch, /\+\+\+ b\/calc.js/)
  assert.equal(applyPatch(original, patch), changed)
})
test('Patch file names cannot point outside a workspace or at a credential file', () => {
  for (const name of [
    '../flow.js',
    '/app.js',
    'folder\\app.js',
    '.env',
    'prod.env',
    'access.key',
    'test.pem',
    'data\nfake',
    'credentials.json',
    'app.secret.yml',
  ])
    assert.throws(() => sourceName(name))
  assert.equal(sourceName('server.test.rs'), 'server.test.rs')
})
test('Treat external table content as plain text', () => {
  assert.equal(safe('<img src="x">&'), '&lt;img src=&quot;x&quot;&gt;&amp;')
  assert(!safe('a\u2013b\u2014c').match(/[\u2013\u2014]/))
})

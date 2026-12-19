import { test } from 'node:test'
import assert from 'node:assert/strict'
import { promisify } from 'node:util'
import { execFile } from 'node:child_process'
import { mkdtemp, readdir, readFile, rm } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { createHash } from 'node:crypto'

const run = promisify(execFile)
test('Parallel installers generate identical assets and cannot overwrite another stage', async (t) => {
  const stages = await Promise.all(
    ['mac', 'windows'].map((x) => mkdtemp(join(tmpdir(), 'bundle-' + x + '-'))),
  )
  t.after(() => Promise.all(stages.map((dir) => rm(dir, { recursive: true, force: true }))))
  const build = (dir) => run(process.execPath, [resolve('scripts/build.mjs'), '--stage', dir])
  const hashes = async (dir) => {
    const base = join(dir, 'dist')
    const names = (await readdir(base)).sort()
    assert(names.includes('index.html') && names.includes('app.js') && names.includes('input-worklet.js'))
    assert(names.some((name) => /^part-[A-Z0-9]+\.js$/.test(name)))
    return Promise.all(
      names.map(async (name) => [
        name,
        createHash('sha256')
          .update(await readFile(join(base, name)))
          .digest('hex'),
      ]),
    )
  }
  await Promise.all(stages.map(build))
  const [first, second] = await Promise.all(stages.map(hashes))
  assert.deepEqual(first, second)
  await assert.rejects(build(stages[0]), /EEXIST/)
  assert.deepEqual(await hashes(stages[0]), first)
})

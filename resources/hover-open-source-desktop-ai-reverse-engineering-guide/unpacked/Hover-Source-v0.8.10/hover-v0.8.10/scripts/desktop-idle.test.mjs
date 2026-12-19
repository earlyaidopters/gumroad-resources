import assert from 'node:assert/strict'
import test from 'node:test'
import { requireIdle, stopOnTakeover } from './desktop-idle.mjs'

test('An active desktop, an unavailable reading and renewed input prevent native launch', async () => {
  for (const times of [[0, 9.9], [5, 0], [0, NaN], [NaN], [-1], [Infinity]]) {
    let waits = 0
    await assert.rejects(
      requireIdle(
        () => times.shift(),
        async (ms) => {
          assert(ms >= 250)
          waits++
        },
      ),
    )
    assert(waits <= 1)
  }
})
test('A quiet desktop needs no wait and a just-launched command gets one quiet interval', async () => {
  await requireIdle(
    () => 30,
    () => assert.fail('Already quiet'),
  )
  const observations = [2, 10.25]
  const waits = []
  await requireIdle(
    () => observations.shift(),
    async (ms) => waits.push(ms),
  )
  assert.deepEqual(waits, [8250])
})
test('A pause ends a waiting native test without another request or implicit resume', () => {
  let t = 0
  let calls = 0
  const check = stopOnTakeover(
    () => ++calls === 2,
    () => t,
  )
  check()
  t = 650
  check()
  t = 1000
  check()
  assert.equal(calls, 1)
  t = 1350
  assert.throws(check, /without resuming/)
  assert.equal(calls, 2)
})

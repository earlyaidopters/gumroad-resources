import assert from 'node:assert/strict'
import test from 'node:test'
import { createCases, validate, rank, scoreTrial, score, paired, protocol } from './reaction.mjs'

const cases = createCases(6)
const seq = cases.find((c) => c.screens.length === 4)
function trace(c, latency = 100) {
  const at = 1000
  let t = at
  const events = c.screens.flatMap(({ index }, step) => {
    const reveal = { event: 'reveal', step, trial: c.id, at: step ? (t += 2) : at - 500 }
    const hit = { event: 'hit', step, trial: c.id, index, at: (t += latency), pointer: true }
    return [reveal, hit]
  })
  return { id: c.id, at, end: t + 50, events, interrupted: false }
}
test('Layouts balance every position with fresh, unambiguous targets', () => {
  for (const number of [6, 12, 48]) {
    for (const size of [2, 4, 8]) {
      const cards = createCases(number, size)
      assert.equal(cards.length, number * 2)
      for (const n of [1, size]) {
        const group = cards.filter((c) => c.screens.length === n)
        for (let i = 0; i < n; i++) {
          const distribution = Array(6).fill(0)
          for (const c of group) distribution[c.screens[i].index]++
          assert.deepEqual(distribution, Array(6).fill(number / 6))
        }
      }
    }
  }
  const bad = structuredClone(seq)
  bad.screens[0].controls[(bad.screens[0].index + 1) % 6] = bad.screens[1].controls[bad.screens[1].index]
  assert.throws(() => validate([bad]))
  assert.throws(() => validate([seq, seq]))
  assert.throws(() => validate([{ ...seq, goal: 'Click something else.' }]))
  assert.throws(() => createCases(5, 2))
  assert.throws(() => createCases(6, 9))
})
test('First input, newly revealed controls and task time use their own endpoints', () => {
  const r = scoreTrial(seq, trace(seq))
  assert(r.ok)
  assert.equal(r.first, 100)
  assert.deepEqual(r.next, [100, 100, 100])
  assert.equal(r.finish, 406)
  assert.equal(rank([6, 3, 2, 1, 5, 4], 0.5), 3)
  assert.equal(
    rank(
      Array.from({ length: 20 }, (_, i) => i + 1),
      0.95,
    ),
    19,
  )
  assert.equal(rank([], 0.5), null)
})
test('Retain early and wrong actions, background clicks, timeouts, stops and takeover', () => {
  for (const [key, mutate] of Object.entries({
    early: (t) => (t.events[1].at = t.at - 1),
    misses: (t) => (t.events[3].index = (t.events[3].index + 1) % 6),
    outside: (t) => t.events.splice(3, 0, { event: 'outside', at: t.events[2].at, trial: t.id }),
    timedOut: (t) => {
      t.events.length = 1
      t.end = t.at + protocol.cutoff
    },
    stopped: (t) => (t.events.length = 3),
    interrupted: (t) => (t.interrupted = true),
  })) {
    const t = trace(seq)
    mutate(t)
    const r = scoreTrial(seq, t)
    assert(r[key], key)
    assert(!r.ok)
    assert.equal(r.first, null)
    assert.deepEqual(r.next, [])
    assert.equal(r.finish, null)
  }
  const late = trace(seq, protocol.cutoff / 4)
  assert(scoreTrial(seq, late).timedOut)
})
test('Drop neither a failed trial nor a missing layout silently', () => {
  const traces = cases.map((c) => trace(c))
  assert.throws(() => score(cases, traces.slice(1)))
  for (const mutate of [
    (t) => (t.events[1].at = t.end + 2),
    (t) => (t.events[0].trial = 'unrelated'),
    (t) => (t.events[1].index = 6),
    (t) => t.events[2].step++,
    (t) => t.events.splice(1, 1),
    (t) => (t.events[0].at = t.at + 1),
    (t) => delete t.end,
  ]) {
    const t = trace(seq)
    mutate(t)
    assert.throws(() => scoreTrial(seq, t))
  }
})
test('Compare only identical prompts completed by both clients, including ties and empty pairs', () => {
  const a = cases.map((c) => trace(c)),
    b = cases.map((c) => trace(c, 250))
  a[0].interrupted = true
  b[1].events.length = 1
  b[1].end = b[1].at + protocol.cutoff
  b[2] = trace(cases[2])
  const left = score(cases, a),
    right = score(cases, b)
  const match = paired(left.rows, right.rows)
  assert.equal(left.summary.prompts, 12)
  assert.equal(left.summary.expected, 30)
  assert.equal(left.summary.interrupted, 1)
  assert.equal(right.summary.timedOut, 1)
  assert.equal(right.summary.complete, 11)
  assert.equal(match.total, 12)
  assert.equal(match.matched, 10)
  assert.equal(match.first.wins, 9)
  assert.equal(match.first.ties, 1)
  assert.equal(match.first.ratio, 2.5)
  assert.equal(match.left.next.n, match.right.next.n)
  assert.throws(() => paired(left.rows, right.rows.slice().reverse()))
  const all = score(
    cases,
    a.map((t) => ({ ...t, interrupted: true })),
  )
  assert.equal(paired(left.rows, all.rows).first.ratio, null)
})

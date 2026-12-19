// The answer key and the clients live outside the board. Its only inputs are
// the six visible labels for each screen. Every button advances one screen.
import assert from 'node:assert/strict'
import { createHash, randomInt } from 'node:crypto'
import { readFileSync } from 'node:fs'

export const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')
export const labels = [
  'Preview',
  'Show details',
  'Refresh',
  'Filter',
  'Zoom in',
  'Zoom out',
  'Expand',
  'Collapse',
  'Next page',
  'Previous page',
  'Open notes',
  'Sort by date',
]
const positions = [0, 1, 2, 3, 4, 5]
export const protocol = {
  version: 1,
  start: 'Submit event in the composer, after text entry',
  first: 'First correct activation at the target',
  next: 'New layout committed to next correct activation',
  finish: 'Submit to final correct activation',
  cutoff: 12000,
  percentile: 'Nearest rank including the first task',
  failures: 'Keep a count for every prompt. Pair timings only for complete correct prompts.',
}
export const fingerprint = () =>
  Object.fromEntries(
    ['reaction.mjs', 'action-board.m'].map((file) => [
      file,
      digest(readFileSync(new URL(file, import.meta.url))),
    ]),
  )
function shuffle(values) {
  const out = values.slice()
  for (let n = out.length - 1; n > 0; --n) {
    const i = randomInt(n + 1)
    ;[out[i], out[n]] = [out[n], out[i]]
  }
  return out
}
export function createCases(number = 12, length = 4) {
  assert(Number.isInteger(number) && number > 0 && number <= 48 && number % 6 === 0)
  assert(Number.isInteger(length) && length >= 2 && length <= 8)
  const cases = []
  for (const size of [1, length]) {
    const targets = Array.from({ length: size }, () =>
      Array.from({ length: Math.ceil(number / labels.length) }, () => shuffle(labels)).flat(),
    )
    for (let block = 0; block < number / 6; block++) {
      const slots = [shuffle(positions)]
      for (let s = 1; s < size; s++) {
        let order
        do order = shuffle(positions)
        while (order.some((v, i) => v === slots[s - 1][i]))
        slots.push(order)
      }
      for (let row = 0; row < 6; row++) {
        const chosen = []
        const screens = []
        for (let j = 0; j < size; j++) {
          const target = targets[j][row + 6 * block]
          const label = chosen.includes(target)
            ? shuffle(labels.filter((x) => !chosen.includes(x)))[0]
            : target
          chosen.push(label)
        }
        for (let j = 0; j < size; j++) {
          // The next requested control is absent until the board changes.
          const fillers = shuffle(
            labels.filter((x) => ![chosen[j], chosen[j - 1], chosen[j + 1]].includes(x)),
          ).slice(0, 5)
          const index = slots[j][row]
          fillers.splice(index, 0, chosen[j])
          screens.push({ controls: fillers, index })
        }
        const goal = 'Click ' + chosen.join(', then click ') + '.'
        cases.push({ goal, screens })
      }
    }
  }
  const result = shuffle(cases).map((c, i) => ({ ...c, id: 'R' + String(i + 1).padStart(2, '0') }))
  validate(result)
  return result
}
export function validate(cases) {
  assert(cases.length >= 1 && new Set(cases.map((c) => c.id)).size === cases.length)
  for (const { id, goal, screens } of cases) {
    assert(/^R\d+$/.test(id))
    assert(screens.length >= 1 && screens.length <= 8)
    const order = screens.map(({ controls, index }) => {
      assert(positions.includes(index) && controls.length === 6 && new Set(controls).size === 6)
      assert(controls.every((label) => labels.includes(label)))
      return controls[index]
    })
    assert.equal(new Set(order).size, order.length)
    assert.equal(goal, 'Click ' + order.join(', then click ') + '.')
    for (let j = 1; j < screens.length; j++) {
      const a = screens[j - 1],
        b = screens[j]
      assert.notEqual(a.index, b.index)
      assert(!a.controls.includes(order[j]) && !b.controls.includes(order[j - 1]))
    }
  }
}
export function rank(values, p) {
  if (!values.length) return null
  assert(p > 0 && p <= 1 && values.every((v) => Number.isFinite(v) && v >= 0))
  return values.slice().sort((x, y) => x - y)[Math.ceil(p * values.length) - 1]
}
export const stats = (xs) => ({ n: xs.length, median: rank(xs, 0.5), p95: rank(xs, 0.95) })
export const round = (x) => Math.round(x * 1000) / 1000

// All timestamps use the same monotonic uptime clock on the same host.
export function scoreTrial(test, t) {
  assert.equal(test.id, t.id)
  assert(Number.isFinite(t.at) && t.at >= 0)
  const events = t.events
  assert(events.length > 0 && events[0].event === 'reveal')
  let expecting = 'reveal'
  for (const e of events) {
    assert.equal(e.trial, t.id)
    if (e.event === 'outside') continue
    assert.equal(e.event, expecting)
    expecting = expecting === 'reveal' ? 'hit' : 'reveal'
  }
  assert(
    events.every(
      (x, i) =>
        ['hit', 'outside', 'reveal'].includes(x.event) &&
        Number.isFinite(x.at) &&
        x.at >= 0 &&
        (!i || x.at >= events[i - 1].at),
    ),
  )
  const hits = events.filter((x) => x.event === 'hit'),
    frames = events.filter((x) => x.event === 'reveal')
  assert(frames.length > 0 && frames[0].at <= t.at)
  assert(hits.length <= test.screens.length && frames.length <= test.screens.length)
  for (const [i, f] of frames.entries()) {
    assert.equal(f.step, i)
    if (i > 0) assert(f.at >= hits[i - 1].at)
  }
  assert([true, false].includes(t.interrupted))
  const times = []
  let right = 0,
    early = false
  for (const [i, h] of hits.entries()) {
    assert(h.step === i && positions.includes(h.index) && frames[i] && typeof h.pointer === 'boolean')
    const dt = h.at - (i ? frames[i].at : t.at)
    if (dt < 0) early = true
    if (test.screens[i].index === h.index) right++
    times.push(round(dt))
  }
  const misses = hits.length - right
  const outside = events.filter((x) => x.event === 'outside' && x.at >= t.at).length
  const duration = hits.length ? round(hits.at(-1).at - t.at) : null
  assert(Number.isFinite(t.end) && t.end >= Math.max(t.at, events.at(-1).at))
  const incomplete = hits.length < test.screens.length
  const timedOut =
    hits.at(-1)?.at - t.at > protocol.cutoff ||
    (incomplete && !t.interrupted && t.end - t.at >= protocol.cutoff)
  const stopped = incomplete && !t.interrupted && !timedOut
  const ok = !t.interrupted && !timedOut && !early && !outside && !misses && right === test.screens.length
  return {
    id: t.id,
    ok,
    expected: test.screens.length,
    hits: hits.length,
    right,
    misses,
    outside,
    early,
    timedOut,
    stopped,
    interrupted: t.interrupted,
    pointer: hits.filter((h) => h.pointer).length,
    first: ok ? times[0] : null,
    next: ok ? times.slice(1) : [],
    finish: ok ? duration : null,
  }
}
export function score(cases, trials) {
  validate(cases)
  assert.equal(trials.length, cases.length)
  const rows = cases.map((c, i) => scoreTrial(c, trials[i]))
  return { rows, summary: summarize(rows) }
}
export function summarize(rows) {
  const complete = rows.filter((r) => r.ok)
  const totals = Object.fromEntries(
    ['expected', 'hits', 'right', 'misses', 'outside', 'pointer'].map((k) => [
      k,
      rows.reduce((n, r) => n + r[k], 0),
    ]),
  )
  return {
    prompts: rows.length,
    complete: complete.length,
    ...Object.fromEntries(
      ['timedOut', 'stopped', 'early', 'interrupted'].map((key) => [key, rows.filter((r) => r[key]).length]),
    ),
    ...totals,
    first: stats(complete.map((r) => r.first)),
    next: stats(complete.flatMap((r) => r.next)),
    single: stats(complete.filter((r) => r.expected === 1).map((r) => r.finish)),
    sequence: stats(complete.filter((r) => r.expected > 1).map((r) => r.finish)),
    finish: stats(complete.map((r) => r.finish)),
  }
}
export function paired(a, b) {
  assert.equal(a.length, b.length)
  const pairs = a
    .map((r, i) => {
      assert.equal(r.id, b[i].id)
      assert.equal(r.expected, b[i].expected)
      return [r, b[i]]
    })
    .filter(([x, y]) => x.ok && y.ok)
  const left = summarize(pairs.map((p) => p[0])),
    right = summarize(pairs.map((p) => p[1]))
  const compare = (k) => {
    let wins = 0,
      losses = 0,
      ties = 0
    for (const [l, r] of pairs) {
      const xs = [l[k]].flat(),
        ys = [r[k]].flat()
      assert.equal(xs.length, ys.length)
      for (let i = 0; i < xs.length; i++) {
        if (xs[i] === ys[i]) ties++
        else if (xs[i] < ys[i]) wins++
        else losses++
      }
    }
    return { wins, losses, ties, ratio: left[k].median > 0 ? round(right[k].median / left[k].median) : null }
  }
  return {
    total: a.length,
    matched: pairs.length,
    left,
    right,
    first: compare('first'),
    next: compare('next'),
    finish: compare('finish'),
  }
}

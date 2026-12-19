import test from 'node:test'
import { Player } from '../public/playout.js'
import { voiceLine, reviseSpeech, finishSpeech } from '../public/voice-receipts.js'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { Conversation, LiveInput, pcm, echoSafe, TRANSIENT_MS, WARM_MS, LEAD, FADE } from '../public/audio.js'

test('A spoken workflow receipt keeps the playback handoff until the last sample', () => {
  const modes = []
  const audio = []
  let finish
  const call = new Conversation(() => {}, (mode) => modes.push(mode))
  call.open = true
  call.id = 'active'
  call.player = {
    push: (data) => audio.push(data),
    afterPlayback: (callback) => { finish = callback },
  }
  const receipt = { type: 'workflow_receipt', id: 'active', data: 'AAABAA==', text: 'Workflow saved.' }
  call.receive({ ...receipt, id: 'ended' })
  call.receive(receipt)
  const originalFinish = finish
  call.receive({ type: 'turn', id: 'active' })
  call.receive({ type: 'audio', data: 'late provider audio', id: 'active' })
  call.receive(receipt)
  assert.equal(finish, originalFinish)
  assert.deepEqual(audio, [receipt.data])
  assert.deepEqual(modes, ['Speaking'])
  finish()
  assert.equal(call.workflowReceipt, null)
  assert.deepEqual(modes, ['Speaking', 'Listening'])
})

test('A missing Fish audio clip does not change to the system voice', (t) => {
  const synthesis = Object.getOwnPropertyDescriptor(globalThis, 'speechSynthesis')
  const utterance = Object.getOwnPropertyDescriptor(globalThis, 'SpeechSynthesisUtterance')
  t.after(() => {
    if (synthesis) Object.defineProperty(globalThis, 'speechSynthesis', synthesis)
    else delete globalThis.speechSynthesis
    if (utterance) Object.defineProperty(globalThis, 'SpeechSynthesisUtterance', utterance)
    else delete globalThis.SpeechSynthesisUtterance
  })
  Object.defineProperty(globalThis, 'speechSynthesis', {
    configurable: true, value: { speak: () => assert.fail('The system voice must stay silent') },
  })
  Object.defineProperty(globalThis, 'SpeechSynthesisUtterance', { configurable: true, value: class {} })
  const modes = []
  const call = new Conversation(() => {}, (mode) => modes.push(mode))
  call.open = true
  call.id = 'active'
  call.player = { push: () => assert.fail('No Fish audio was returned') }
  call.receive({ id: 'active', type: 'task_receipt', text: 'Your image is ready in Studio.' })
  assert(!call.workflowReceipt)
  assert.deepEqual(modes, ['Listening'])
})

test('A complete Firecrawl summary can play beyond the live stream buffer limit', () => {
  const call = new Conversation(() => {}, () => {})
  call.open = true
  call.id = 'active'
  const samples = 24000 * 7
  const nodes = []
  const ctx = {
    currentTime: 0,
    createBuffer(_channels, length, rate) {
      return { copyToChannel() {}, duration: length / rate }
    },
    createBufferSource() {
      const node = { connect() {}, disconnect() {}, start() {}, stop() {} }
      nodes.push(node)
      return node
    },
  }
  call.player = new Player(ctx, true)
  const data = Buffer.from(new Int16Array(samples).fill(4000).buffer).toString('base64')
  call.receive({ type: 'task_receipt', id: 'active', data, text: 'Firecrawl found two projects.' })
  assert.equal(nodes.length, 1)
  assert.equal(nodes[0].buffer.duration, 7)
  assert(call.workflowReceipt)
  nodes[0].onended()
  assert.equal(call.workflowReceipt, null)
})

test('Transcript text, failed calls and previews cannot impersonate a confirmed write', () => {
  const stored = { type: 'tool', name: 'save_memory', ok: true, receipt: 'saved' }
  const text = voiceLine({ ...stored, type: 'text', text: 'Saved to Memory', role: 'tool', tone: 'success' })
  assert.equal(text.role, 'agent')
  assert(!text.tone && !text.glyph)
  assert.equal(voiceLine({ ...stored, ok: 'false' }).tone, 'stopped')
  assert.equal(voiceLine({ ...stored, ok: false }).text, 'Save to Memory stopped')
  assert.equal(voiceLine({ ...stored, type: 'tool_cancelled' }).text, 'Save to Memory cancelled')
  assert.equal(voiceLine({ ...stored, name: 'run_desktop_task', receipt: 'preview' }).tone, 'note')
  assert.equal(voiceLine({ ...stored, name: '__proto__' }).tone, 'note')
  assert.equal(voiceLine({ ...stored, receipt: 'constructor' }).tone, 'note')
  assert.equal(voiceLine({ ...stored, receipt: 'returned' }).tone, 'note')
  assert.equal(voiceLine(stored).text, 'Saved to Memory')
  assert.equal(voiceLine(stored).tone, 'success')
})

test('A cut-in marks only the pending reply and its scheduled transcript cannot appear as a restart', () => {
  const pending = { role: 'agent', session: 'a', segment: 's', text: 'Step one', final: false }
  assert.equal(finishSpeech(pending, 'interrupt'), true)
  assert.equal(pending.interrupted, true)
  assert.equal(reviseSpeech([pending], { ...pending, text: 'Step one, step two' }, 'a'), true)
  assert.equal(pending.text, 'Step one')
  for (const current of [
    { role: 'user', text: '…', segment: 'speaker' },
    { role: 'agent', segment: 'done', final: true },
    { role: 'tool', final: true },
  ]) {
    assert.equal(finishSpeech(current, 'interrupt'), false)
    assert(!current.interrupted)
  }
})

test('Live keeps a short in-order lead-in during negotiation and discards it on cancel', () => {
  const sent = []
  const stream = new LiveInput((packet) => sent.push(packet))
  for (let i = 0; i < 70; i++) stream.frame(i)
  assert.equal(sent.length, 0)
  stream.connect()
  stream.frame(70)
  assert.deepEqual(
    sent,
    Array.from({ length: 65 }, (_, i) => i + 6),
  )
  stream.clear()
  stream.frame(71)
  stream.clear()
  stream.connect()
  assert.equal(sent.at(-1), 70)
})

function capture(rate) {
  const packets = []
  let Processor
  class Worklet {
    constructor() {
      this.port = {
        postMessage(data) {
          packets.push(structuredClone(data, { transfer: [data.buffer] }))
        },
      }
    }
  }
  runInNewContext(readFileSync(new URL('../public/input-worklet.js', import.meta.url), 'utf8'), {
    sampleRate: rate,
    AudioWorkletProcessor: Worklet,
    registerProcessor: (name, impl) => {
      assert.equal(name, 'desktop-input')
      Processor = impl
    },
  })
  const processor = new Processor()
  const feed = (value) => {
    const input = new Float32Array(rate).fill(value)
    for (let at = 0; at < input.length; at += 128) assert(processor.process([[input.subarray(at, at + 128)]]))
  }
  return { processor, packets, feed }
}

for (const rate of [16000, 44100, 48000, 96000]) {
  test('One second of ' + rate + ' Hz input yields 50 whole 20 ms packets', () => {
    const { processor, packets, feed } = capture(rate)
    assert(processor.process([]))
    feed(1.3)
    assert.equal(packets.length, 50)
    assert(packets.every((v) => v.length === 320 && v.every((n) => n === 32767)))
    feed(-1.4)
    assert.equal(packets.length, 100)
    assert(packets.slice(50).every((v) => v.every((n) => n === -32768)))
  })
}
test('Speaker guard, microphone transient and warm-up windows', () => {
  assert.equal(echoSafe(TRANSIENT_MS - 1, false), false)
  assert.equal(echoSafe(TRANSIENT_MS, false), true)
  assert.equal(echoSafe(2000, true), false)
  assert.equal(WARM_MS, TRANSIENT_MS + 45 * 20)
  assert.equal(LEAD, 0.055)
  assert.equal(FADE, 0.006)
})
test('Only the first 144 output samples fade in', () => {
  const raw = new Int16Array(320).fill(16384)
  const front = pcm(raw)
  assert.equal(front[0], 0)
  assert.equal(front[72], 0.25)
  assert.equal(front[144], 0.5)
  assert.equal(pcm(raw, false)[0], 0.5)
})
test('Closing a live call releases tracks once and discards events for a stale session', async () => {
  const events = [],
    ops = []
  const voice = new Conversation(
    async (op) => ops.push(op),
    (message) => events.push(message),
  )
  voice.open = true
  voice.id = 'here'
  voice.ready = true
  voice.receive({ id: 'old', type: 'ended' })
  assert(voice.open)
  let closed = 0,
    stopped = 0
  voice.media = {
    getTracks: () => [
      {
        stop() {
          stopped++
        },
      },
    ],
  }
  voice.fish = {
    async end() {
      closed++
    },
  }
  await Promise.all([voice.end(), voice.end()])
  assert.deepEqual(ops, ['voice_close'])
  assert.equal(stopped, 1)
  assert.equal(closed, 1)
  assert(!voice.open && !voice.ready)
  voice.receive({ type: 'text', role: 'user', final: true, text: 'ignored' })
  assert.equal(events.length, 1)
})
test('Microphone echo protection defaults on and only an explicit direct feed disables it', async () => {
  for (const option of [undefined, false, 'true', true]) {
    let requested
    const voice = new Conversation(
      async () => assert.fail(),
      () => {},
      async (constraints) => {
        requested = constraints.audio
        throw Error('Intentional capture failure')
      },
    )
    await assert.rejects(
      voice.start({ voice: 'fish', direct_mic: option, mic: 'scarlett' }),
      /Intentional capture failure/,
    )
    assert.deepEqual(requested.echoCancellation, option === true ? { exact: false } : true)
    assert.deepEqual(requested.deviceId, { exact: 'scarlett' })
  }
})
test('Mute stays local during microphone calibration', async () => {
  const voice = new Conversation(
    () => {},
    () => {},
  )
  voice.open = true
  let requests = 0
  voice.fish = {
    async setMicMuted() {
      requests++
    },
  }
  await voice.toggleMute()
  assert.equal(requests, 0)
  voice.ready = true
  await voice.toggleMute()
  assert.equal(voice.muted, true)
  await voice.toggleMute()
  assert.equal(voice.muted, false)
  assert.equal(requests, 2)
})
function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}
function fakeMicrophone(t, get) {
  const old = Object.getOwnPropertyDescriptor(globalThis, 'navigator')
  Object.defineProperty(globalThis, 'navigator', {
    configurable: true,
    value: { mediaDevices: { getUserMedia: get } },
  })
  t.after(() => {
    if (old) Object.defineProperty(globalThis, 'navigator', old)
    else delete globalThis.navigator
  })
}
function trackFixture() {
  const track = {
    stops: 0,
    stop() {
      this.stops++
    },
  }
  return { track, getTracks: () => [track] }
}
test('End while waiting for microphone permission never starts a provider', async (t) => {
  const mic = deferred(),
    media = trackFixture(),
    messages = []
  fakeMicrophone(t, () => mic.promise)
  const voice = new Conversation(
    async (op) => messages.push(op),
    () => {},
  )
  const opening = voice.start({ voice: 'fish' })
  await voice.end()
  mic.resolve(media)
  await opening
  assert.equal(media.track.stops, 1)
  assert.deepEqual(messages, [])
  assert(!voice.open)
})
test('Late voice handshakes and late close calls cannot close a fresh provider', async (t) => {
  const old = deferred(),
    now = deferred(),
    ready = deferred(),
    fresh = deferred()
  const media = [trackFixture(), trackFixture()]
  let count = 0
  fakeMicrophone(t, async () => media[count++])
  const closed = []
  let first, second
  const voice = new Conversation(
    async (op, payload) => {
      if (op === 'voice_close') {
        closed.push(payload.id)
        return
      }
      assert.equal(op, 'voice_open')
      if (!first) {
        first = payload.id
        ready.resolve()
        return old.promise
      }
      second = payload.id
      fresh.resolve()
      return now.promise
    },
    () => {},
  )
  const previous = voice.start({ voice: 'fish' })
  await ready.promise
  await voice.end()
  const current = voice.start({ voice: 'fish' })
  await fresh.promise
  old.resolve({ id: first })
  await previous
  assert.notEqual(first, second)
  assert.equal(voice.id, second)
  assert(voice.open)
  assert.deepEqual(closed, [first, first])
  voice.receive({ type: 'ended', id: first })
  assert(voice.open)
  await voice.end()
  now.resolve({ id: second })
  await current
  assert.deepEqual(closed, [first, first, second, second])
  assert.equal(media[0].track.stops, 1)
  assert.equal(media[1].track.stops, 1)
})
test('A failed mute shuts down input and a delayed mute cannot change a new call', async () => {
  const calls = [],
    events = []
  const voice = new Conversation(
    async (op, data) => calls.push([op, data]),
    (v) => events.push(v),
  )
  const fail = deferred()
  voice.fish = { setMicMuted: () => fail.promise, async end() {} }
  voice.id = 'one'
  voice.open = voice.ready = true
  const media = (voice.media = trackFixture())
  const muted = voice.toggleMute()
  fail.reject(Error('microphone unavailable'))
  await assert.rejects(muted)
  assert(!voice.open && !voice.muted && !voice.changingMute)
  assert.equal(media.track.stops, 1)
  assert.deepEqual(calls, [['voice_close', { id: 'one' }]])
  const late = deferred()
  let toggles = 0
  voice.fish = {
    setMicMuted: () => {
      toggles++
      return late.promise
    },
    async end() {},
  }
  voice.id = 'two'
  voice.open = voice.ready = true
  const request = voice.toggleMute()
  await voice.toggleMute()
  assert.equal(toggles, 1)
  await voice.end()
  voice.id = 'three'
  voice.open = voice.ready = true
  late.resolve()
  await request
  assert(!voice.muted && voice.ready)
  assert(!events.includes('Muted'))
  await voice.end()
})
test('A stalled join releases the device, warns the caller and closes a late session', async (t) => {
  const joined = deferred(),
    opening = deferred(),
    events = [],
    closed = []
  const media = trackFixture()
  const voice = new Conversation(
    async (op, data) => {
      if (op === 'voice_close') return closed.push(data.id)
      assert.equal(op, 'voice_open')
      opening.resolve(data.id)
      return joined.promise
    },
    (status) => events.push(status),
    async () => media,
  )
  const timers = []
  const clock = t.mock.method(globalThis, 'setTimeout', (callback, delay) => {
    timers.push({ callback, delay })
    return 0
  })
  const task = voice.start({ voice: 'fish' })
  const id = await opening.promise
  clock.mock.restore()
  const watchdog = timers.find((x) => x.delay === 32000)
  assert(watchdog)
  watchdog.callback()
  assert.equal(media.track.stops, 1)
  assert(!voice.open && events.includes('Voice setup timed out'))
  joined.resolve({ id })
  await task
  assert.deepEqual(closed, [id, id])
})
test('Fish cuts the selected microphone before waiting for remote mute or hangup', async () => {
  const muted = deferred(),
    ended = deferred(),
    track = {
      enabled: true,
      stop() {
        this.stopped = true
      },
    }
  const voice = new Conversation(
    async () => {},
    () => {},
  )
  voice.open = voice.ready = true
  voice.media = { getAudioTracks: () => [track], getTracks: () => [track] }
  voice.fish = { setMicMuted: () => muted.promise, end: () => ended.promise }
  const change = voice.toggleMute()
  assert.equal(track.enabled, false)
  const hanging = voice.end()
  assert(track.stopped)
  muted.resolve()
  ended.resolve()
  await Promise.all([change, hanging])
  assert.equal(track.enabled, false)
  assert(!voice.open)
})

test('Fish live captions replace a segment, preserve receipts, and never revise a previous call', () => {
  const msg = (text, final = false) => voiceLine({ type: 'text', segmentId: 'u1', role: 'user', text, final })
  const lines = [
    { ...msg('Get me a'), session: 'a' },
    { role: 'tool', text: 'Checked' },
  ]
  assert.equal(reviseSpeech(lines, msg('Get me a travel router', true), 'a'), true)
  assert.equal(reviseSpeech(lines, msg('Get me', false), 'a'), true)
  assert.equal(reviseSpeech(lines, msg('Never overwrite', true), 'b'), false)
  assert.equal(reviseSpeech(lines, voiceLine({ type: 'text', role: 'user', text: 'next' }), 'a'), false)
  assert.deepEqual(
    lines.map((x) => x.text),
    ['Get me a travel router', 'Checked'],
  )
  const late = [
    { ...msg('…', true), session: 'a' },
    { role: 'agent', text: 'I would take the ferry.' },
  ]
  assert(reviseSpeech(late, msg('Train or ferry?', true), 'a'))
  assert(reviseSpeech(late, msg('Duplicate', true), 'a'))
  assert.deepEqual(
    late.map((v) => v.text),
    ['Train or ferry?', 'I would take the ferry.'],
  )
  const receipt = { type: 'tool', name: 'research_with_firecrawl', ok: true, receipt: 'research' }
  assert.equal(voiceLine(receipt).firecrawl, true)
  assert.equal(voiceLine({ ...receipt, name: 'save_memory' }).firecrawl, false)
  const search = voiceLine({ ...receipt, name: 'run_desktop_task', receipt: 'indexed' })
  assert.equal(search.firecrawl, true)
  assert.equal(search.tone, 'note')
  assert.match(search.text, /Reviews unconfirmed/)
  assert.equal(voiceLine({ ...receipt, name: 'run_desktop_task', receipt: 'blocked' }).firecrawl, false)
})

function studioSource(native = true, guard = false) {
  let Processor
  runInNewContext(readFileSync(new URL('../public/studio-input.js', import.meta.url), 'utf8'), {
    sampleRate: 48000,
    AudioWorkletProcessor: class {
      port = {}
    },
    registerProcessor(name, cls) {
      assert.equal(name, 'studio-input')
      Processor = cls
    },
  })
  return new Processor({ processorOptions: { native, guard } })
}
test('Direct audio bounds latency, discards muted input and handles a disconnected device', () => {
  const proc = studioSource(),
    out = new Float32Array(128)
  proc.port.onmessage({ data: new Int16Array(64000).fill(30000) })
  assert.equal(proc.end - proc.begin, proc.buffer.length)
  assert(proc.buffer.length <= 48000 / 2)
  proc.process([], [[out]])
  assert(out.every((x) => x > 0.9 && x <= 1))
  proc.port.onmessage({ data: null })
  proc.process([], [[out]])
  assert(out.every((x) => x === 0))
  assert(proc.buffer.every((x) => x === 0))
})
test('Studio input raises quiet speech, preserves transients and leaves room tone alone', () => {
  const proc = studioSource(false),
    input = new Float32Array(128),
    out = new Float32Array(128)
  const pass = (amp) => proc.process([[input.fill(amp)]], [[out]])
  for (let i = 0; i < 40; i++) pass(0.001)
  assert(out.every((x) => x < 0.0011))
  for (let i = 0; i < 40; i++) pass(0.03)
  assert(out.every((x) => x > 0.49 && x < 0.55))
  pass(-0.9)
  assert(out.every((x) => x > -0.91 && x < -0.89))
})
test('A cancelled studio call releases both the input device and outgoing track', async () => {
  const closed = []
  const voice = new Conversation(
    async () => {},
    () => {},
  )
  voice.open = true
  const media = (name) => ({ getTracks: () => [{ stop: () => closed.push(name) }] })
  voice.media = media('out')
  voice.direct = { raw: media('in'), context: { close: async () => closed.push('context') } }
  await Promise.all([voice.end(), voice.end()])
  assert.deepEqual(closed, ['in', 'context', 'out'])
})

test('Only this call’s reply is an echo reference and a near-end speaker can still interrupt', () => {
  const proc = studioSource(false, true)
  let seed = 76
  const noise = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 2 ** 32 - 0.5
  const speech = Float32Array.from({ length: 48000 }, noise)
  // A delayed, attenuated and noisy copy of the same speech comes back
  // through the speakers. An independent voice enters mid-answer.
  const out = new Float32Array(128),
    window = new Float32Array(128)
  let bleed = 0,
    human = 0
  for (let j = 0; j < 370; j++) {
    const i = j * 128
    for (let k = 0; k < 128; k++)
      window[k] = (speech[i + k - 4800] || 0) * 0.24 + (j > 200 ? 0.45 : 0.012) * noise()
    proc.process([[window], [speech.subarray(i, i + 128)]], [[out]])
    if (j > 80 && j <= 200) bleed += out.reduce((sum, x) => sum + x * x, 0)
    if (j > 230) human += out.reduce((sum, x) => sum + x * x, 0)
  }
  assert(bleed < 0.02)
  assert(human > 100)
  proc.port.onmessage({ data: null })
  assert(proc.guard.input.every((v) => v === 0))
  assert(proc.guard.reply.every((v) => v === 0))
})

test('Direct input asks macOS before opening a billable call and respects Stop while pending', async () => {
  for (const stop of [true, false]) {
    const requests = []
    let reply
    const voice = new Conversation(
      (type) => {
        requests.push(type)
        return new Promise((resolve) => {
          reply = resolve
        })
      },
      () => {},
      () => assert.fail('Direct input should not ask the browser for a second microphone'),
    )
    const opening = voice.start({ voice: 'fish_realtime', direct_mic: true, mic: '' }, true)
    assert.deepEqual(requests, ['direct_permission'])
    if (stop) await voice.end()
    reply(stop)
    if (stop) await opening
    else await assert.rejects(opening, /Allow Microphone/)
    assert.equal(voice.open, false)
    assert.deepEqual(requests, ['direct_permission'])
  }
})

test('Direct microphone reads are explicitly unmuted even on the first call and stop at hangup', async (t) => {
  const restore = [globalThis.AudioContext, globalThis.AudioWorkletNode]
  t.after(() => {
    ;[globalThis.AudioContext, globalThis.AudioWorkletNode] = restore
  })
  globalThis.AudioContext = class {
    sampleRate = 44100
    audioWorklet = { addModule: async () => {} }
    async resume() {}
    async close() {}
    createMediaStreamDestination() {
      return { stream: { getTracks: () => [] } }
    }
  }
  globalThis.AudioWorkletNode = class {
    port = { postMessage() {} }
    connect() {}
  }
  const requests = []
  const voice = new Conversation(
    async (action, data) => {
      if (action === 'direct_start') return { rate: 44100 }
      if (action === 'direct_pull') requests.push(data)
      return null
    },
    () => {},
  )
  voice.open = true
  voice.id = 'mic'
  await voice.studioSource(null, voice.epoch)
  await voice.end()
  await new Promise((resolve) => setTimeout(resolve, 35))
  assert.deepEqual(requests, [{ id: 'mic', muted: false }])
})

test('Listening waits for the last audible packet and a cancelled reply cannot re-arm it', () => {
  const nodes = [],
    statuses = []
  const ctx = {
    currentTime: 0,
    createBuffer(channels, n, rate) {
      return { duration: n / rate, copyToChannel() {} }
    },
    createBufferSource() {
      const node = { connect() {}, disconnect() {}, start() {}, stop() {} }
      nodes.push(node)
      return node
    },
  }
  const voice = new Conversation(
    async () => {},
    (value) => statuses.push(value),
  )
  voice.open = voice.ready = true
  voice.player = new Player(ctx, false)
  const packet = { type: 'audio', data: btoa('abcd') }
  voice.receive(packet)
  voice.receive(packet)
  voice.receive({ type: 'turn' })
  nodes[0].onended()
  assert.deepEqual(statuses, ['Speaking', 'Speaking'])
  nodes[1].onended()
  assert.equal(statuses.at(-1), 'Listening')
  voice.receive(packet)
  voice.receive({ type: 'turn' })
  voice.receive({ type: 'interrupt' })
  assert.equal(nodes[2].onended, null)
  assert.equal(statuses.at(-1), 'Listening')
  voice.receive(packet)
  voice.receive({ type: 'turn' })
  voice.muted = true
  nodes[3].onended()
  assert.equal(statuses.at(-1), 'Speaking')
})

test('Fish speaker references follow subscriptions, including a second audio track and reconnects', async (t) => {
  const old = globalThis.MediaStream
  t.after(() => {
    globalThis.MediaStream = old
  })
  globalThis.MediaStream = class {
    constructor([track]) {
      this.track = track
    }
  }
  const handlers = new Map(),
    attached = new Set()
  const track = (id) => ({ kind: 'audio', mediaStreamTrack: id })
  const speech = track('words'),
    other = track('other')
  const room = {
    on: (name, fn) => handlers.set(name, fn),
    off: (name, fn) => {
      assert.equal(handlers.get(name), fn)
      handlers.delete(name)
    },
    remoteParticipants: new Map([['agent', { audioTrackPublications: new Map([['a', { track: speech }]]) }]]),
  }
  const call = new Conversation(
    async () => {},
    () => {},
  )
  call.open = true
  const leveler = {}
  call.direct = {
    leveler,
    context: {
      createMediaStreamSource: (stream) => ({
        connect(to, out, input) {
          assert.equal(to, leveler)
          assert.deepEqual([out, input], [0, 1])
          assert(!attached.has(stream.track))
          attached.add(stream.track)
        },
        disconnect() {
          assert(attached.delete(stream.track))
        },
      }),
      async close() {},
    },
  }
  call.monitorReply(room, call.epoch)
  const subscribe = handlers.get('trackSubscribed')
  subscribe(speech)
  subscribe(other)
  subscribe({ ...track('screen'), source: 'screen_share_audio' })
  assert.deepEqual([...attached], ['words', 'other'])
  handlers.get('trackUnsubscribed')(other)
  assert.deepEqual([...attached], ['words'])
  subscribe(track('again'))
  await call.end()
  subscribe(other)
  assert(!attached.size && !handlers.size)
})

test('Store refusals end the live lookup before any challenge, polling or page interaction', () => {
  const script = readFileSync(new URL('../src-rust/src/engine/retail/catalog.js', import.meta.url), 'utf8')
  const inspect = (title, heading, body = '') => {
    const document = {
      title,
      body: { innerText: body },
      querySelector: (s) => (s === 'h1' ? { innerText: heading } : null),
    }
    const read = runInNewContext('(' + script + ')', {
      location: { origin: 'https://www.bestbuy.ca', pathname: '/en-ca/search' },
      document,
    })
    return read({ step: 'list', expected: '/en-ca/search' })
  }
  assert.equal(inspect('Access Denied', 'Access Denied').storeDenied, true)
  assert.equal(inspect('', 'Verify you are human').storeDenied, true)
  assert.equal(inspect('', '', 'You do not have permission to access this page.').storeDenied, true)
  assert.equal(inspect('Best Buy', 'Loading products'), null)
})

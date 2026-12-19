import assert from 'node:assert/strict'
import test from 'node:test'
import { Captions, DuplexPeer } from '../public/duplex.js'
import { Conversation } from '../public/audio.js'

test('Overlapping live speakers retain separate captions, never interim text', () => {
  const queue = new Captions()
  const push = (id, kind, more = {}) =>
    queue.read({ transcript_id: id, event_type: 'output.transcript.' + kind, ...more })
  push('1', 'start', { source: 'user' })
  push('1', 'delta', { text: 'Discard', transcription_type: 'interim' })
  push('2', 'start', { source: 'model' })
  push('2', 'delta', { text: 'Starting ' })
  push('1', 'delta', { text: 'Wait' })
  push('2', 'delta', { text: 'now' })
  assert.deepEqual(push('1', 'stop'), { type: 'text', role: 'user', text: 'Wait', final: true })
  assert.deepEqual(push('2', 'stop'), { type: 'text', role: 'agent', text: 'Starting now', final: true })
  assert.equal(push('2', 'stop'), undefined)
  for (let i = 0; i < 100; i++) {
    push(String(i), 'start', { source: 'model' })
    push(String(i), 'delta', { text: 'X'.repeat(6000) })
  }
  assert.equal(queue.streams.size, 24)
  assert.equal(push('0', 'stop').text.length, 4000)
})
test('Duplex stream start and local speech leave the reply indicator quiet on both transports', () => {
  for (const network of ['webrtc', 'socket']) {
    const track = { enabled: true }
    const modes = []
    const peer = new DuplexPeer({
      media: { getAudioTracks: () => [track] },
      receive: (e) => modes.push(e.mode),
    })
    let rms = 0,
      playing = true
    if (network === 'webrtc') peer.leg = { output: { level: () => rms } }
    else
      peer.direct = {
        player: {
          get energy() {
            return rms
          },
          active: () => playing,
        },
        setMuted() {},
      }
    peer.input = { level: () => 0.9 }
    peer.setMuted(false)
    peer.content({ event_type: 'output.audio.start' })
    assert.equal(peer.sampleLevels(2000), 0.9)
    rms = 0.004
    peer.sampleLevels(4100)
    assert.deepEqual(modes, [])
    rms = 0.15
    peer.sampleLevels(4200)
    rms = 0.012
    peer.sampleLevels(4390)
    peer.content({ event_type: 'output.audio.stop' })
    rms = 0
    peer.sampleLevels(4610)
    assert.deepEqual(modes, ['speaking'])
    peer.sampleLevels(4660)
    peer.sampleLevels(5000)
    rms = 0.33
    playing = false
    if (network === 'socket') peer.sampleLevels(5100)
    assert.deepEqual(modes, ['speaking', 'listening'])
    playing = true
    peer.setMuted(true)
    assert.equal(peer.sampleLevels(5200), 0.33)
    assert.deepEqual(modes, ['speaking', 'listening'])
    peer.setMuted(false)
    peer.sampleLevels(5300)
    assert.equal(modes.at(-1), 'speaking')
    peer.setMuted(true)
    rms = 0
    peer.setMuted(false)
    peer.sampleLevels(5350)
    assert.deepEqual(modes, ['speaking', 'listening', 'speaking'])
    peer.reconnecting = true
    rms = 0.35
    assert.equal(peer.sampleLevels(5900), 0)
    peer.reconnecting = false
    peer.ending = true
    assert.equal(peer.sampleLevels(5990), 0)
    assert.equal(modes.length, 3)
  }
})

function rig(t, send = async () => ({ sdp: 'answer' })) {
  const received = [],
    pcs = []
  class Channel {
    label = 'events'
    readyState = 'open'
    output = []
    send(raw) {
      const event = JSON.parse(raw)
      this.output.push(event)
      if (event.event_type === 'interaction.complete') this.incoming({ event_type: 'interaction.completed' })
    }
    incoming(event) {
      this.onmessage({ data: new TextEncoder().encode(JSON.stringify(event)).buffer })
    }
    close() {
      this.readyState = 'closed'
      this.onclose?.()
    }
  }
  class PC {
    constructor() {
      pcs.push(this)
    }
    close() {
      this.closed = true
    }
    addTrack(track) {
      assert(!track.enabled)
    }
    createDataChannel() {
      return (this.local = new Channel())
    }
    async createOffer() {
      return { sdp: 'offer' }
    }
    async setLocalDescription(v) {
      this.localDescription = v
      this.onicecandidate?.({ candidate: { candidate: 'private' } })
    }
    async setRemoteDescription(v) {
      assert.equal(v.sdp, 'answer')
      this.remote = new Channel()
      this.ondatachannel({ channel: this.remote })
      this.remote.incoming({ event_type: 'interaction.connected' })
    }
  }
  const previous = globalThis.RTCPeerConnection
  globalThis.RTCPeerConnection = PC
  t.after(() => {
    if (previous) globalThis.RTCPeerConnection = previous
    else delete globalThis.RTCPeerConnection
  })
  const mic = { enabled: true }
  const peer = new DuplexPeer({
    id: 'test',
    media: { getAudioTracks: () => [mic] },
    send,
    receive: (e) => received.push(e),
  })
  t.after(() => peer.end())
  return { peer, pcs, mic, received }
}
test('Duplex replies on inbound events channel, honors mute and never issues a text/audio command over data', async (t) => {
  const operations = []
  const { peer, pcs, mic } = rig(t, async (op, data) => {
    operations.push(op)
    if (op === 'voice_tool') {
      assert.equal(data.name, 'save_memory')
      return { saved: true }
    }
    return { sdp: 'answer' }
  })
  await peer.attach()
  const { local, remote } = pcs[0]
  const save = { call_id: 'a', arguments: { fact: 'sea' }, name: 'save_memory' }
  await peer.invoke(save)
  assert.equal(remote.output[0].is_error, true)
  assert(!mic.enabled)
  peer.setMuted(false)
  await peer.invoke({ ...save, call_id: 'b' })
  await peer.invoke({ ...save, name: 'approve', call_id: 'blocked' })
  assert(mic.enabled)
  assert.equal(remote.output[1].result.saved, true)
  assert.equal(remote.output[2].is_error, true)
  assert.deepEqual(operations, ['voice_offer', 'voice_tool'])
  await peer.end()
  assert(!mic.enabled && pcs[0].closed && peer.acknowledged)
  assert.deepEqual(local.output, [])
  assert.deepEqual(
    remote.output.map((v) => v.event_type),
    ['function_result', 'function_result', 'function_result', 'interaction.complete'],
  )
})
test('A drain is scoped to the old leg, reuses one local session and preserves mute', async (t) => {
  const { peer, pcs, mic, received } = rig(t)
  await peer.attach()
  const { remote } = pcs[0]
  remote.incoming({ event_type: 'interaction.requires_reconnection' })
  remote.close()
  await new Promise((r) => setImmediate(r))
  assert.equal(pcs.length, 2)
  assert(pcs[0].closed && !pcs[1].closed && !mic.enabled)
  remote.incoming({ event_type: 'interaction.completed' })
  assert.deepEqual(
    received.map((e) => e.mode),
    ['reconnecting', 'listening'],
  )
  await peer.end()
  assert(pcs.every((pc) => pc.closed))
})
test('Hangup during signaling discards a late answer and never starts the mic', async (t) => {
  const pending = Promise.withResolvers()
  const { peer, pcs, mic } = rig(t, () => pending.promise)
  const start = peer.attach()
  await new Promise((r) => setImmediate(r))
  await peer.end()
  pending.resolve({ sdp: 'answer' })
  await start
  assert(pcs[0].closed && !mic.enabled)
  assert.equal(pcs[0].remote, undefined)
})
test('Stop preempts pending tools and stale results cannot replay after cancellation', async (t) => {
  const pending = Promise.withResolvers()
  const { peer, pcs } = rig(t, async (op, obj) =>
    op === 'voice_offer'
      ? { sdp: 'answer' }
      : obj.name === 'pause_or_stop_agent'
        ? { stopped: true }
        : pending.promise,
  )
  await peer.attach()
  peer.setMuted(false)
  const task = peer.invoke({ name: 'run_desktop_task', call_id: 'run' })
  await peer.invoke({ name: 'pause_or_stop_agent', call_id: 'stop' })
  pending.resolve({ done: true })
  await task
  await peer.invoke({ name: 'run_desktop_task', call_id: 'next' })
  assert.deepEqual(
    pcs[0].remote.output.map((v) => v.call_id),
    ['stop', 'next'],
  )
})
test('Mute survives speaker and turn events in the unified voice controls', async () => {
  const states = []
  const c = new Conversation(
    async () => ({}),
    (s) => states.push(s),
  )
  c.open = c.ready = true
  const track = {
    enabled: true,
    stop() {
      this.stopped = true
    },
  }
  c.media = { getTracks: () => [track], getAudioTracks: () => [track] }
  await c.toggleMute()
  c.receive({ type: 'mode', mode: 'speaking' })
  c.receive({ type: 'turn' })
  assert(!track.enabled && c.muted)
  assert.deepEqual(states, ['Muted'])
  await c.toggleMute()
  assert(track.enabled)
  await c.end()
  assert(track.stopped)
})
test('Restricted ICE never signals a speculative offer or leaks gathered addresses', async () => {
  const { offerWithRoute } = await import('../public/duplex-audio.js')
  const pc = {
    createOffer: async () => ({ sdp: 'base' }),
    async setLocalDescription(v) {
      this.localDescription = v
    },
  }
  assert.equal(await offerWithRoute(pc, 4), null)
  assert.equal(pc.onicecandidate, null)
  pc.setLocalDescription = async () => {
    pc.localDescription = { sdp: 'base\r\na=candidate:private' }
    pc.onicecandidate({ candidate: { candidate: 'private' } })
  }
  assert.equal(await offerWithRoute(pc, 25), 'base')
})
test('Duplex never starts a second transport while stopping or resuming a call', async (t) => {
  const { peer, pcs, mic } = rig(t, async () => assert.fail('Unexpected signal'))
  const PC = globalThis.RTCPeerConnection
  PC.prototype.setLocalDescription = async function (v) {
    this.localDescription = v
    this.onicecandidate({ candidate: null })
  }
  peer.reconnecting = true
  await assert.rejects(peer.attach(), /WebRTC unavailable/)
  assert.equal(pcs.length, 1)
  assert(pcs[0].closed && !mic.enabled)
  await peer.end()
  await peer.fallback()
  assert.equal(peer.direct, undefined)
})
test('Mute, direct stream handover and stale frames keep the microphone closed until ready', async (t) => {
  const { peer, mic, received } = rig(t)
  const mutes = []
  peer.direct = { setMuted: (value) => mutes.push(value), end() {} }
  peer.setMuted(false)
  assert(mic.enabled)
  peer.bridge({ event_type: 'interaction.requires_reconnection' })
  assert(!mic.enabled)
  peer.setMuted(true)
  peer.bridge({ event_type: 'interaction.connected' })
  assert(!mic.enabled)
  assert.deepEqual(mutes, [false, true, true, true])
  assert.deepEqual(
    received.map((r) => r.mode),
    ['reconnecting', 'listening'],
  )
  await peer.end()
  peer.bridge({ event_type: 'interaction.connected' })
  assert.equal(received.length, 2)
})
test('Streaming audio schedules a shallow lead, drops surplus silence and clears on stop', async () => {
  const { Player, bytes64 } = await import('../public/playout.js')
  let count = 0
  const ctx = {
    currentTime: 0,
    createBuffer(_c, n, hz) {
      return { copyToChannel() {}, duration: n / hz }
    },
    createBufferSource() {
      return {
        connect() {},
        disconnect() {},
        start() {
          count++
        },
        stop() {},
      }
    },
  }
  const player = new Player(ctx, true)
  const silence = bytes64(new Int16Array(960)),
    speech = bytes64(new Int16Array(960).fill(9000))
  for (let i = 0; i < 120; i++) player.push(silence)
  assert(player.until <= 0.25 && player.samples === 0)
  assert(count > 0 && count < 7)
  for (let i = 0; i < 20; i++) player.push(speech)
  assert(player.samples > 0 && player.until <= 0.25)
  const stale = [...player.playing]
  player.stop()
  assert(stale.every((n) => !n.onended))
  assert.equal(player.samples, 0)
  assert.equal(player.until, 0)
  assert.equal(player.playing.size, 0)
})

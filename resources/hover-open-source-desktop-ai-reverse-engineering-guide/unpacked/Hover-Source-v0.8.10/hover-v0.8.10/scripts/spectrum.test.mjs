import test from 'node:test'
import assert from 'node:assert/strict'
import { speechAnalyser, SPEECH_BANDS } from '../public/speech-spectrum.js'
import { soundField, sampleBandPower } from '../public/soundfield.js'

// A minimal audio graph that records what is connected to what.
function fakeContext({ signal = 0 } = {}) {
  const context = {
    sampleRate: 48000,
    destination: { name: 'destination' },
    gains: [],
    createGain() {
      const node = { gain: { value: 1 }, to: [], connect(next) { this.to.push(next) } }
      context.gains.push(node)
      return node
    },
    createAnalyser() {
      return {
        fftSize: 2048,
        get frequencyBinCount() { return this.fftSize / 2 },
        to: [],
        connect(next) { this.to.push(next) },
        disconnect() { this.to.length = 0 },
        getByteFrequencyData(bins) { bins.fill(signal ? 180 : 0) },
        getFloatTimeDomainData(buffer) { buffer.fill(signal) },
      }
    },
  }
  return context
}

test('Every analyser drains into one silent sink so a webview keeps pulling audio through it', () => {
  const context = fakeContext()
  const first = speechAnalyser(context)
  const second = speechAnalyser(context)
  assert.equal(context.gains.length, 1, 'one shared sink per audio context')
  const sink = context.gains[0]
  assert.equal(sink.gain.value, 0, 'the sink is silent')
  assert.deepEqual(sink.to, [context.destination])
  assert.deepEqual(first.node.to, [sink])
  assert.deepEqual(second.node.to, [sink])
  first.disconnect()
  first.disconnect()
  assert.deepEqual(first.node.to, [])
})

test('Silence reads as zero and a signal reads as energy in every speech band', () => {
  const quiet = speechAnalyser(fakeContext())
  assert.equal(quiet.level(), 0)
  assert.equal(quiet.read().length, SPEECH_BANDS)
  assert.ok(quiet.read().every((band) => band === 0))
  const loud = speechAnalyser(fakeContext({ signal: 0.05 }))
  assert.ok(loud.level() > 0.3 && loud.level() <= 1)
  assert.ok(loud.read().every((band) => band === 180))
})

test('A meter bar rests when the call is idle, muted or silent, and moves only with its own signal', () => {
  const bands = new Uint8Array(SPEECH_BANDS).fill(200)
  const silent = new Uint8Array(SPEECH_BANDS)
  for (const distance of [0, 0.5, 1]) {
    assert.equal(sampleBandPower(bands, 1, distance, false, false), 0, 'inactive')
    assert.equal(sampleBandPower(bands, 1, distance, true, true), 0, 'muted')
    assert.equal(sampleBandPower(silent, 0, distance, false, true), 0, 'silent')
    assert.ok(sampleBandPower(bands, 0, distance, false, true) > 0.5, 'speaking')
  }
  // Noise below the floor does not move the bars.
  assert.equal(sampleBandPower(new Uint8Array(SPEECH_BANDS).fill(10), 0, 0, false, true), 0)
  // With no spectrum the plain level drives the bars, and a tiny level does not.
  assert.ok(sampleBandPower(null, 0.6, 0, false, true) > 0)
  assert.equal(sampleBandPower(null, 0.01, 0, false, true), 0)
})

test('The renderer draws only while a channel is changing and idles when it is at rest', () => {
  const frames = []
  const calls = new Proxy({}, { get: () => () => ({ addColorStop() {} }) })
  globalThis.matchMedia = () => ({ matches: false, addEventListener() {} })
  globalThis.requestAnimationFrame = (frame) => frames.push(frame)
  globalThis.cancelAnimationFrame = () => {}
  globalThis.document = { hidden: false, addEventListener() {} }
  globalThis.ResizeObserver = class { observe() {} disconnect() {} }
  globalThis.devicePixelRatio = 1
  globalThis.window = globalThis
  const canvas = {
    clientWidth: 400, clientHeight: 120, width: 400, height: 120,
    getContext: () => calls, style: {}, addEventListener() {},
  }
  let state = { active: true, muted: false, level: 0.8, bands: new Uint8Array(SPEECH_BANDS).fill(220) }
  const redraw = soundField(canvas, 'input', () => state)
  const run = (limit) => {
    let ran = 0
    while (frames.length && ran < limit) {
      frames.shift()()
      ran++
    }
    return ran
  }
  redraw()
  const rising = run(400)
  assert.ok(rising > 1 && rising < 400, 'animates toward the signal, then waits for new data')
  assert.equal(frames.length, 0)
  state = { active: true, muted: false, level: 0, bands: new Uint8Array(SPEECH_BANDS) }
  redraw()
  const settling = run(400)
  assert.ok(settling > 1 && settling < 400, 'falls back to rest and stops asking for frames')
  assert.equal(frames.length, 0, 'no frame loop runs while the channel is silent')
})

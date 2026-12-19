import { speechAnalyser } from './speech-spectrum.js'

export const LEAD = 0.055
export const FADE = 0.006
export function pcm(samples, first = true) {
  const floats = new Float32Array(samples.length)
  for (let i = 0; i < samples.length; i++)
    floats[i] = (samples[i] / 32768) * (first ? Math.min(1, i / (24000 * FADE)) : 1)
  return floats
}
export function bytes64(a) {
  const bytes = new Uint8Array(a.buffer, a.byteOffset, a.byteLength)
  let str = ''
  for (let i = 0; i < bytes.length; i++) str += String.fromCharCode(bytes[i])
  return btoa(str)
}
export class Player {
  constructor(ctx, streaming = false, reference = null) {
    this.reference = reference
    this.streaming = streaming
    this.buffered = []
    this.samples = 0
    this.energy = 0
    this.played = 0
    this.ctx = ctx
    this.analyser = ctx.createAnalyser ? speechAnalyser(ctx, 7) : null
    this.meter = this.analyser?.node || null
    this.readSpectrum = this.analyser?.read || null
    this.playing = new Set()
    this.until = 0
  }
  push(data, completeClip = false) {
    const raw = atob(data)
    const len = raw.length
    if (len < 2 || len % 2) return
    const u = new Uint8Array(len)
    for (let i = 0; i < len; i++) u[i] = raw.charCodeAt(i)
    this.whenQuiet = null
    const input = new Int16Array(u.buffer)
    if (!this.streaming || completeClip) return this.play(input)
    // The Duplex server can send ahead in bursts. Trim surplus digital
    // silence, preserve speech, and keep WebAudio's scheduled lead shallow.
    for (let offset = 0; offset < input.length; offset += 960) {
      const block = input.subarray(offset, offset + 960)
      if (this.samples / 24000 + this.until - this.ctx.currentTime > 0.2 && block.every((n) => n === 0))
        continue
      if (this.samples + block.length > 24000 * 5) throw Error('Audio playback stalled')
      this.samples += block.length
      this.buffered.push(block)
    }
    this.drain()
  }
  drain() {
    while (this.buffered.length && this.until - this.ctx.currentTime < 0.2) {
      const part = this.buffered.shift()
      this.samples -= part.length
      this.play(part)
    }
  }
  play(input) {
    const now = this.ctx.currentTime
    const first = now > this.until || !this.until
    const samples = pcm(input, first)
    const buf = this.ctx.createBuffer(1, samples.length, 24000)
    buf.copyToChannel(samples, 0)
    const node = this.ctx.createBufferSource()
    node.buffer = buf
    node.connect(this.ctx.destination)
    if (this.meter) node.connect(this.meter)
    if (this.reference) node.connect(this.reference, 0, 1)
    this.playing.add(node)
    const start = first ? now + LEAD : Math.max(this.until, now)
    node.onended = () => {
      this.playing.delete(node)
      node.disconnect()
      if (this.streaming) {
        let sum = 0
        for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i]
        this.energy = Math.min(1, Math.sqrt(sum / samples.length) * 6)
        this.played++
        this.drain()
      }
      if (!this.playing.size && !this.buffered.length) {
        const done = this.whenQuiet
        this.whenQuiet = null
        done?.()
      }
    }
    node.start(start)
    this.until = start + buf.duration
  }
  sampleSpectrum() {
    return this.playing.size > 0 ? this.readSpectrum?.() : undefined
  }
  sampleLevel() {
    if (!this.analyser || !this.playing.size) return 0
    return this.analyser.level()
  }
  afterPlayback(done) {
    if (!this.playing.size && !this.buffered.length) done()
    else this.whenQuiet = done
  }
  active() {
    return this.until > 0 && this.ctx.currentTime < this.until + 0.19
  }
  stop() {
    this.whenQuiet = null
    for (const n of this.playing) {
      n.onended = null
      n.stop()
      n.disconnect()
    }
    this.buffered.length = 0
    this.samples = this.energy = 0
    this.playing.clear()
    this.until = 0
  }
}

// When monitor speakers leak into an otherwise direct USB feed, a model
// can hear itself as a new caller. Compare against *this call's* downlink,
// never system audio. A near-end interruption has a different waveform.
// Bound the search to half a second of mono sound, about 4k samples/sec.
// No allocations, IPC, network or saved recordings on the render thread.
class SpeakerGuard {
  constructor() {
    this.stride = Math.max(1, Math.round(sampleRate / 4000))
    this.size = this.stride * 160
    this.input = new Float32Array(this.size)
    this.mic = new Float32Array(160)
    this.reply = new Float32Array(2160)
    this.confidence = new Float32Array(2001)
    this.reset()
  }
  reset() {
    this.input.fill(0)
    this.mic.fill(0)
    this.reply.fill(0)
    this.prevMic = this.prevRef = 0
    this.confidence.fill(0)
    this.frames = this.playback = this.tail = 0
    this.index = this.offset = this.local = this.remote = this.hold = 0
    this.lag = -1
    this.echoPeak = this.echoPower = 0
  }
  sample(value, playback) {
    const out = this.input[this.index]
    this.input[this.index++] = value
    this.local += value
    this.remote += playback
    if (this.index % this.stride === 0) {
      // Reduce matches between unrelated voices with similar pitch.
      this.mic[this.offset] = (this.local - 0.95 * this.prevMic) / this.stride
      this.reply[2000 + this.offset++] = (this.remote - 0.95 * this.prevRef) / this.stride
      if (Math.abs(playback) > 0.0001) this.playback = 15
      this.prevMic = this.local
      this.prevRef = this.remote
      this.local = this.remote = 0
    }
    if (this.index === this.size) {
      if (this.matches()) this.input.fill(0)
      this.reply.copyWithin(0, this.mic.length)
      this.index = this.offset = 0
    }
    return out
  }
  matches() {
    const x = this.mic,
      y = this.reply
    let energy = 0,
      power = 0,
      peak = 0
    for (let i = 0; i < 160; i++) {
      energy += x[i] * x[i]
      peak = Math.max(peak, Math.abs(x[i]))
      power += y[i] * y[i]
    }
    if (!this.playback) return false
    if (--this.playback === 0) {
      this.frames = this.hold = this.tail = 0
      this.confidence.fill(0)
      return false
    }
    this.hold = Math.max(0, this.hold - 1)
    if (energy < 0.000015) return false
    // A single vowel can line up at many lags. Look for a consistent
    // acoustic delay over successive 40 ms blocks before muting speech.
    this.frames = Math.min(10, this.frames + 1)
    let strongest = 0,
      winner = -1
    const locked = this.hold > 0 && this.lag >= 0 && this.frames % 8 !== 0
    const lo = locked ? Math.max(0, this.lag - 24) : 0
    const hi = locked ? Math.min(2000, this.lag + 24) : 2000
    if (lo > 0) {
      power = 0
      for (let i = 0; i < 160; i++) {
        const v = y[lo + i]
        power += v * v
      }
    }
    const invEnergy = 1 / Math.sqrt(energy)
    for (let j = lo; j <= hi; j++) {
      if (j > lo) power += y[j + 159] * y[j + 159] - y[j - 1] * y[j - 1]
      let score = 0
      if (power > 0.00001) {
        let xy = 0
        for (let i = 0; i < 160; i++) {
          xy += x[i] * y[i + j]
        }
        score = (xy * invEnergy) / Math.sqrt(power)
      }
      const value = (this.confidence[j] = this.confidence[j] * 0.9 + score)
      const mag = value < 0 ? -value : value
      if (mag > strongest) {
        strongest = mag
        winner = j
      }
    }
    if (
      strongest > Math.min(2.1, 0.26 + 0.275 * this.frames) &&
      (!this.hold || Math.abs(winner - this.lag) < 10 || strongest > 2.6)
    ) {
      this.lag = winner
      this.hold = 25
    }
    if (!this.hold || this.lag < 0) return false
    let yy = 0,
      xy = 0
    for (let i = 0; i < 160; i++) {
      const v = y[this.lag + i]
      yy += v * v
      xy += v * x[i]
    }
    const ratio = energy / (yy + 1e-6)
    const corr = Math.abs(xy) / Math.sqrt(energy * yy + 1e-10)
    if (yy > 0.003 && corr > 0.46 && (!this.echoPower || ratio < 3 * this.echoPower)) {
      this.echoPower = this.echoPower ? this.echoPower * 0.9 + 0.1 * ratio : ratio
    }
    // At a word boundary the room can still contain the previous syllable.
    // Keep a short decaying reference. Loud or unrelated speech passes.
    this.tail = Math.max(yy, this.tail * 0.5)
    const relative = energy / (this.tail + 1e-6)
    if (this.echoPower && relative > 2.85 * this.echoPower && corr < 0.65) return false
    const likelyEcho = relative < this.echoPower * 2.42
    if (this.tail > 0.00001 && (corr > 0.32 || likelyEcho)) {
      this.echoPeak = Math.max(peak, this.echoPeak * 0.95)
      return true
    }
    return peak < 0.3 * this.echoPeak && this.hold > 18 && yy > 0.00001
  }
}

// A quiet USB interface may deliver speech well below a WebRTC sender's
// voice detection threshold. Trim the first channel in the *call* only.
// Never touch device gain. Hold across syllables and limit loud transients.
class StudioInput extends AudioWorkletProcessor {
  constructor(options) {
    super()
    if (options?.processorOptions?.guard) this.guard = new SpeakerGuard()
    this.port.onmessage = ({ data }) => {
      if (!data) this.guard?.reset()
    }
    if (options?.processorOptions?.native) {
      this.buffer = new Float32Array(Math.ceil(sampleRate * 0.45))
      // Native capture arrives in blocks. One small reserve absorbs timer
      // jitter without accumulating silence or shifting the measured delay.
      this.reserve = Math.round(sampleRate * 0.032)
      this.begin = 0
      this.end = 0
      this.port.onmessage = ({ data }) => {
        if (!data) {
          this.begin = 0
          this.end = 0
          this.buffer.fill(0)
          this.guard?.reset()
          return
        }
        if (!this.end) this.end = this.reserve
        for (const item of data) this.buffer[this.end++ % this.buffer.length] = item / 32768
        this.begin = Math.max(this.begin, this.end - this.buffer.length)
      }
    }
    this.peak = 0
    this.gain = 1
    this.release = Math.exp(-1 / (sampleRate * 0.32))
    this.rise = 1 - Math.exp(-1 / (sampleRate * 0.012))
  }
  process(inputs, outputs) {
    const channel = inputs[0]?.[0]
    const playback = inputs[1]?.[0]
    const out = outputs[0]?.[0]
    if ((!channel && !this.buffer) || !out) return true
    for (let i = 0; i < out.length; i++) {
      const raw = this.buffer
        ? this.begin < this.end
          ? this.buffer[this.begin++ % this.buffer.length]
          : 0
        : channel[i]
      const sample = this.guard ? this.guard.sample(raw, playback?.[i] || 0) : raw
      this.peak = Math.max(Math.abs(sample), this.peak * this.release)
      // No gain riding on room tone or a correctly set line level.
      // A soft speaker on a quiet interface can peak near -30 dB.
      // Preserve the ends of words without clipping the next loud onset.
      const target = this.peak < 0.004 ? 1 : Math.max(1, Math.min(18, 0.62 / this.peak))
      this.gain = target < this.gain ? target : this.gain + (target - this.gain) * this.rise
      out[i] = Math.max(-1, Math.min(1, sample * this.gain))
    }
    return true
  }
}
registerProcessor('studio-input', StudioInput)

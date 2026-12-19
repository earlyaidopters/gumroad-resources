class Capture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.frame = new Int16Array(320)
    this.at = 0
    this.phase = 0
    this.sum = 0
    this.samples = 0
  }
  process(inputs) {
    const channel = inputs[0]?.[0]
    if (!channel) return true
    for (const sample of channel) {
      this.sum += sample
      this.samples++
      this.phase += 16000
      if (this.phase < sampleRate) continue
      this.phase -= sampleRate
      const v = Math.max(-1, Math.min(1, this.sum / this.samples))
      this.samples = this.sum = 0
      this.frame[this.at++] = Math.round(v * (v < 0 ? 32768 : 32767))
      if (this.at === 320) {
        this.port.postMessage(this.frame, [this.frame.buffer])
        this.at = 0
        this.frame = new Int16Array(320)
      }
    }
    return true
  }
}
registerProcessor('desktop-input', Capture)

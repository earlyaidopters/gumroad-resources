// A compact, logarithmic human-voice spectrum (85 Hz - 3400 Hz) and instant
// time-domain RMS reader shared across all voice visualizers.
export const SPEECH_BANDS = 20

const silentSinks = new WeakMap()

// macOS WKWebView does not reliably pull a MediaStreamAudioSourceNode through
// an AnalyserNode unless the node connects downstream to context.destination.
// Route every analyser into one shared zero-gain sink so live FFT and RMS
// stay active on every audio quantum with zero audible output.
function attachSilentSink(context, node) {
  if (!context?.createGain || !context.destination) return
  let sink = silentSinks.get(context)
  if (!sink) {
    sink = context.createGain()
    sink.gain.value = 0
    sink.connect(context.destination)
    silentSinks.set(context, sink)
  }
  node.connect(sink)
}

export function speechSpectrum(analyser, sampleRate) {
  const bins = new Uint8Array(analyser.frequencyBinCount)
  const bands = new Uint8Array(SPEECH_BANDS)
  const binHz = sampleRate / analyser.fftSize
  const edges = Array.from({ length: SPEECH_BANDS + 1 }, (_, i) =>
    Math.min(bins.length - 1, Math.max(1, Math.round((85 * (3400 / 85) ** (i / SPEECH_BANDS)) / binHz))),
  )
  return () => {
    analyser.getByteFrequencyData(bins)
    for (let i = 0; i < bands.length; i++) {
      let peak = 0
      const start = edges[i]
      const end = Math.max(start + 1, edges[i + 1])
      for (let j = start; j < end; j++) {
        if (bins[j] > peak) peak = bins[j]
      }
      bands[i] = peak
    }
    return bands
  }
}

export function speechAnalyser(context, rmsGain = 10) {
  const node = context.createAnalyser()
  node.fftSize = 1024
  node.minDecibels = -84
  node.maxDecibels = -22
  node.smoothingTimeConstant = 0.54
  attachSilentSink(context, node)
  const timeBuf = new Float32Array(node.fftSize)
  const read = speechSpectrum(node, context.sampleRate)
  const level = () => {
    if (!node.getFloatTimeDomainData) return 0
    node.getFloatTimeDomainData(timeBuf)
    let sum = 0
    for (let i = 0; i < timeBuf.length; i++) sum += timeBuf[i] * timeBuf[i]
    return Math.min(1, Math.sqrt(sum / timeBuf.length) * rmsGain)
  }
  return {
    node,
    read,
    level,
    disconnect() {
      try {
        node.disconnect()
      } catch {
        /* already disconnected */
      }
    },
  }
}

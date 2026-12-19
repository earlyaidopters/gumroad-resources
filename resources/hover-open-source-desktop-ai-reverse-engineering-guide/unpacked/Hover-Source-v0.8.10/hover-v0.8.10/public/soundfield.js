import { SPEECH_BANDS } from './speech-spectrum.js'

// Neon Jarvis-inspired luminous acoustic filament instrument for Hover's dual
// Voice channels (Mic Input in electric cyan, Hover Output in electric violet),
// plus the ambient Session home ribbon and compact floating pill bars.
const TAU = Math.PI * 2
const FILAMENTS = 33 // Odd count centers bar 16 directly on canvas width / 2.
const mix = (a, b, t) => a + (b - a) * t

const CHANNEL_PALETTES = {
  input: {
    top: [186, 230, 253],
    mid: [56, 189, 248],
    bot: [2, 132, 199],
    glow: [56, 189, 248],
    rest: [125, 211, 252],
  },
  output: {
    top: [237, 233, 254],
    mid: [167, 139, 250],
    bot: [124, 58, 237],
    glow: [167, 139, 250],
    rest: [196, 181, 253],
  },
}

const azure = [
  [0, '#598ee000'], [0.09, '#598ee032'], [0.19, '#598ee0bb'], [0.31, '#77caed'],
  [0.38, '#77caed'], [0.48, '#598ee0'], [0.56, '#598ee08c'], [0.67, '#77caed'],
  [0.75, '#366bb4'], [0.86, '#598ee0ac'], [0.96, '#598ee029'], [1, '#598ee000'],
]
const pearl = [
  [0, '#598ee000'], [0.12, '#598ee034'], [0.27, '#366bb48a'], [0.38, '#77caed'],
  [0.49, '#598ee0c2'], [0.58, '#598ee03e'], [0.69, '#366bb4db'], [0.78, '#77caed'],
  [0.89, '#366bb478'], [1, '#598ee000'],
]

const cacheMap = new WeakMap()

function rgb(c, a = 1) {
  return a >= 0.999
    ? `rgb(${c[0]},${c[1]},${c[2]})`
    : `rgba(${c[0]},${c[1]},${c[2]},${a.toFixed(3)})`
}

function getCache(canvas, g, w, h, d, style) {
  let c = cacheMap.get(canvas)
  if (c && c.w === w && c.h === h && c.d === d && c.style === style) return c
  const glow = g.createRadialGradient(0.54, 0.48, 0, 0.54, 0.48, 0.47)
  glow.addColorStop(0, '#6cbff831')
  glow.addColorStop(0.5, '#78b9ee18')
  glow.addColorStop(1, '#89b2ec00')
  const frontGrad = g.createLinearGradient(0, 0, w, 0)
  for (const [position, color] of azure) frontGrad.addColorStop(position, color)
  const backGrad = g.createLinearGradient(0, 0, w, 0)
  for (const [position, color] of pearl) backGrad.addColorStop(position, color)
  let dustLayer = null
  if (typeof document !== 'undefined') {
    dustLayer = document.createElement('canvas')
    dustLayer.width = Math.round(w * d)
    dustLayer.height = Math.round(h * d)
    const dg = dustLayer.getContext('2d')
    if (dg) {
      dg.setTransform(d, 0, 0, d, 0, 0)
      let seed = 871
      const random = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296)
      dg.fillStyle = '#5c9bd4'
      for (let i = 0; i < 610; i++) {
        const x = random()
        const alpha = Math.sin(x * Math.PI) ** 2
        const y = 0.46 + (random() + random() + random() - 1.5) * 0.34
        const size = 0.5 + Math.pow(random(), 6) * 1.25
        dg.globalAlpha = alpha * mix(0.18, 0.96, random())
        dg.beginPath()
        dg.arc(x * w, y * h, size / 2, 0, TAU)
        dg.fill()
      }
    }
  }
  c = { w, h, d, style, glow, frontGrad, backGrad, dustLayer }
  cacheMap.set(canvas, c)
  return c
}

function ribbon(g, w, h, time, amplitude, behind, gradient) {
  g.strokeStyle = gradient
  const count = behind ? 49 : 68
  const breath = Math.sin(time)
  const pitch = Math.cos(time * 0.71)
  const ampScale = 1 + amplitude * 0.13
  const driftScale = 0.022 + amplitude * 0.052
  const y = (v) => h * (0.49 + v * ampScale)
  for (let i = 0; i <= count; i++) {
    const phase = i / count
    const t = phase * 0.55 + (1 - Math.cos(Math.PI * phase)) * 0.225
    const z = Math.sin(phase * Math.PI)
    const curl = Math.sin(phase * TAU + time * 0.37) * 0.032
    const drift = Math.sin(time * 1.5 + phase * 3.4) * driftScale
    const high = i === 0 || i === count
    g.globalAlpha = 0.94 * (high ? 0.78 : (behind ? 0.21 : 0.38) + 0.115 * Math.cos(i * 1.618))
    g.lineWidth = high ? 0.9 : 0.56
    g.beginPath()
    if (!behind) {
      const peak = 0.41 - 0.17 * t + curl * 0.38 + 0.026 * breath
      const crest = -0.285 + 0.285 * t - 0.1 * z + drift
      const low = 0.73 + 0.105 * t + curl * 0.4
      const tail = 0.175 - 0.36 * t + 0.07 * z - drift
      g.moveTo(0, y(0.092 + 0.05 * t))
      g.bezierCurveTo(0.16 * w, y(0.115 - 0.02 * t + drift), w * (peak - 0.115), y(crest), w * peak, y(crest))
      g.bezierCurveTo(w * (peak + 0.12), y(crest), w * (low - 0.17), y(tail + curl), w * low, y(tail))
      g.bezierCurveTo(w * (low + 0.06), y(tail), w * 0.94, y(-0.13 + 0.21 * t + drift), w, y(-0.14 + 0.22 * t))
    } else {
      const bend = 0.24 + 0.18 * t + 0.03 * pitch
      const highY = 0.17 - 0.11 * t + 0.08 * z - drift
      const apex = 0.695 + 0.06 * t + curl
      const crest = -0.32 + 0.38 * t - 0.06 * z + drift
      g.moveTo(0, y(-0.14 + 0.09 * t))
      g.bezierCurveTo(w * 0.2, y(-0.1 + 0.08 * t), w * (bend - 0.11), y(highY), w * bend, y(highY))
      g.bezierCurveTo(w * (bend + 0.123), y(highY), w * (apex - 0.1), y(crest), w * apex, y(crest))
      g.bezierCurveTo(w * (apex + 0.119), y(crest), w * 0.909, y(0.13 + drift), w, y(0.155 - 0.148 * t))
    }
    g.stroke()
  }
}

function paintCompactBars(g, w, h, powers, speaking) {
  const pal = speaking ? CHANNEL_PALETTES.output : CHANNEL_PALETTES.input
  const count = 9
  const mid = (count - 1) / 2
  const cy = h / 2
  const step = w / count
  const barW = Math.min(2.6, step * 0.45)
  const grad = g.createLinearGradient(0, 0, 0, h)
  grad.addColorStop(0.1, rgb(pal.top))
  grad.addColorStop(0.5, rgb(pal.mid))
  grad.addColorStop(0.9, rgb(pal.bot))
  for (let i = 0; i < count; i++) {
    const distance = Math.abs(i - mid) / mid
    const idx = Math.round(distance * (powers.length - 1))
    const p = powers[idx] || 0
    const bh = Math.max(3, 3 + p * (h * 0.86 - 3) * (1 - distance * 0.18))
    const x = w / 2 + (i - mid) * step - barW / 2
    g.fillStyle = grad
    g.globalAlpha = 0.32 + p * 0.68
    g.beginPath()
    g.roundRect(x, cy - bh / 2, barW, bh, barW / 2)
    g.fill()
  }
}

// Neon Jarvis-grade Luminous Acoustic Filament Instrument:
// 1. Soft elliptical radial optical bloom (scales with live audio energy)
// 2. Subtle obsidian-glass mirror floor sheen
// 3. Fading luminous horizon axis line
// 4. 33 precision rounded glass-tube filaments with hot white inner core
// 5. Mastering-grade peak-hold floating micro-caps
function paintFilaments(g, w, h, heights, peaks, restHeights, powers, style, active, reducedMotion) {
  const pal = style === 'output' ? CHANNEL_PALETTES.output : CHANNEL_PALETTES.input
  const cy = h / 2
  const count = heights.length
  const mid = (count - 1) / 2
  const span = w * 0.86
  const step = span / count
  const barW = Math.max(3.6, Math.min(6.0, step * 0.38))
  const maxH = h * 0.84

  let energy = 0
  for (let i = 0; i < powers.length; i++) if (powers[i] > energy) energy = powers[i]

  // 1. Soft elliptical radial optical bloom (alpha kept <= 0.24 for crisp clarity)
  if (energy > 0.01 || active) {
    const haloAlpha = 0.055 + energy * 0.185
    const haloR = Math.min(cy - 4, 72 + energy * 34)
    g.save()
    g.translate(w / 2, cy)
    g.scale(2.4, 1)
    const halo = g.createRadialGradient(0, 0, 4, 0, 0, Math.max(10, haloR))
    halo.addColorStop(0, rgb(pal.glow, haloAlpha))
    halo.addColorStop(0.55, rgb(pal.glow, haloAlpha * 0.34))
    halo.addColorStop(1, rgb(pal.glow, 0))
    g.fillStyle = halo
    g.beginPath()
    g.arc(0, 0, Math.max(10, haloR), 0, TAU)
    g.fill()
    g.restore()
  }

  // 2. Subtle obsidian-glass mirror floor reflection sheen
  const floorAlpha = (active ? 0.07 : 0.035) + energy * 0.11
  g.save()
  g.translate(w / 2, h - 10)
  g.scale(3.6, 0.28)
  const floorGrad = g.createRadialGradient(0, 0, 3, 0, 0, 68)
  floorGrad.addColorStop(0, rgb(pal.glow, floorAlpha))
  floorGrad.addColorStop(0.55, rgb(pal.glow, floorAlpha * 0.3))
  floorGrad.addColorStop(1, rgb(pal.glow, 0))
  g.fillStyle = floorGrad
  g.beginPath()
  g.arc(0, 0, 68, 0, TAU)
  g.fill()
  g.restore()

  // 3. Crisp fading luminous horizon axis line
  const axisMargin = Math.max(18, w * 0.05)
  const axisGrad = g.createLinearGradient(axisMargin, cy, w - axisMargin, cy)
  axisGrad.addColorStop(0, rgb(pal.glow, 0))
  axisGrad.addColorStop(0.5, rgb(pal.glow, (active ? 0.24 : 0.15) + energy * 0.34))
  axisGrad.addColorStop(1, rgb(pal.glow, 0))
  g.strokeStyle = axisGrad
  g.lineWidth = 1.1
  g.beginPath()
  g.moveTo(axisMargin, cy)
  g.lineTo(w - axisMargin, cy)
  g.stroke()

  // 4. Precision luminous glass-tube filaments + hot white core + peak-hold caps
  for (let i = 0; i < count; i++) {
    const distance = Math.abs(i - mid) / mid
    const bh = Math.max(restHeights[i], heights[i])
    const lift = Math.max(0, bh - restHeights[i])
    const intensity = Math.min(1, lift / Math.max(18, maxH * 0.45))
    const cx = w / 2 + (i - mid) * step
    const x = cx - barW / 2
    const y = cy - bh / 2

    if (lift < 1.2) {
      // Quiet resting filament dot along the horizon axis (Neon Jarvis idle look)
      const restAlpha = (active ? 0.42 : 0.32) - distance * 0.16
      g.fillStyle = rgb(pal.rest, Math.max(0.14, restAlpha))
      g.beginPath()
      g.roundRect(x, y, barW, bh, barW / 2)
      g.fill()
      continue
    }

    const tubeGrad = g.createLinearGradient(x, y, x, y + bh)
    tubeGrad.addColorStop(0, rgb(pal.top))
    tubeGrad.addColorStop(0.5, rgb(pal.mid))
    tubeGrad.addColorStop(1, rgb(pal.bot))

    g.save()
    g.fillStyle = tubeGrad
    g.shadowColor = rgb(pal.glow, 0.36 + intensity * 0.56)
    g.shadowBlur = 7 + intensity * 16
    g.beginPath()
    g.roundRect(x, y, barW, bh, barW / 2)
    g.fill()

    // Hot white inner glass-tube filament core
    if (bh > 18) {
      g.shadowBlur = 0
      const coreW = Math.max(1.4, barW * 0.34)
      const coreH = Math.max(5, bh - 10)
      const coreAlpha = 0.42 + intensity * 0.48
      g.fillStyle = `rgba(255,255,255,${coreAlpha.toFixed(3)})`
      g.beginPath()
      g.roundRect(cx - coreW / 2, cy - coreH / 2, coreW, coreH, coreW / 2)
      g.fill()
    }

    // Symmetric peak-hold floating micro-caps
    const pk = peaks[i]
    if (!reducedMotion && pk > restHeights[i] + 10) {
      const capAlpha = Math.min(0.92, 0.36 + (pk / maxH) * 0.56)
      const capYTop = cy - pk / 2 - 5.2
      const capYBot = cy + pk / 2 + 2.8
      const capW = Math.max(2.6, barW - 0.8)
      g.fillStyle = `rgba(245,250,255,${capAlpha.toFixed(3)})`
      g.shadowColor = rgb(pal.glow, capAlpha * 0.85)
      g.shadowBlur = 6
      g.beginPath()
      g.roundRect(cx - capW / 2, capYTop, capW, 2.3, 1.15)
      g.roundRect(cx - capW / 2, capYBot, capW, 2.3, 1.15)
      g.fill()
    }
    g.restore()
  }
}

function sizeCanvas(canvas, measuredW, measuredH) {
  const w = measuredW || canvas.clientWidth
  const h = measuredH || canvas.clientHeight
  if (!w || !h) return null
  const d = Math.min(2, Math.max(1, window.devicePixelRatio || 1))
  const width = Math.round(w * d)
  const height = Math.round(h * d)
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width
    canvas.height = height
  }
  const g = canvas.getContext('2d')
  g.setTransform(d, 0, 0, d, 0, 0)
  g.clearRect(0, 0, w, h)
  return { g, w, h, d }
}

function paintRibbon(canvas, style, phase, energy, measuredW, measuredH) {
  const surface = sizeCanvas(canvas, measuredW, measuredH)
  if (!surface) return
  const { g, w, h, d } = surface
  g.save()
  const cached = getCache(canvas, g, w, h, d, style)
  g.globalCompositeOperation = 'source-over'
  g.scale(w, h)
  g.fillStyle = cached.glow
  g.fillRect(0, 0, 1, 1)
  g.scale(1 / w, 1 / h)
  if (cached.dustLayer) {
    g.globalAlpha = 0.84 + 0.16 * Math.sin(phase)
    g.drawImage(cached.dustLayer, 0, 0, w, h)
  }
  ribbon(g, w, h, phase, energy, true, cached.backGrad)
  ribbon(g, w, h, phase, energy, false, cached.frontGrad)
  g.restore()
}

export function sampleBandPower(bands, level, distance, muted, active) {
  if (!active || muted) return 0
  if (bands && bands.length) {
    const pos = distance * (bands.length - 1)
    const lo = Math.floor(pos)
    const hi = Math.min(bands.length - 1, lo + 1)
    const frac = pos - lo
    const raw = (bands[lo] || 0) * (1 - frac) + (bands[hi] || 0) * frac
    const norm = Math.max(0, (raw - 14) / 241)
    return norm > 0 ? Math.pow(norm, 0.82) : 0
  }
  if (level && level > 0.02) {
    return Math.min(1, level * (0.38 + 0.62 * Math.pow(1 - distance, 0.75)))
  }
  return 0
}

export function soundField(canvas, style, read) {
  const motion = matchMedia('(prefers-reduced-motion: reduce)')
  const compact = style === 'bars'
  const isChannel = style === 'input' || style === 'output'
  const count = compact ? 9 : FILAMENTS
  const mid = (count - 1) / 2
  const restHeights = Float32Array.from({ length: count }, (_, i) => {
    const distance = Math.abs(i - mid) / mid
    return 4.5 + (1 - distance) * 4.5
  })
  const heights = Float32Array.from(restHeights)
  const peaks = Float32Array.from(restHeights)
  const peakHold = new Float32Array(count)
  const peakVel = new Float32Array(count)
  const powers = new Float32Array(count)
  let queued = 0,
    cw = canvas.clientWidth,
    ch = canvas.clientHeight

  const schedule = () => {
    if (!queued) queued = requestAnimationFrame(frame)
  }

  function resetState() {
    for (let i = 0; i < count; i++) {
      heights[i] = restHeights[i]
      peaks[i] = restHeights[i]
      peakHold[i] = 0
      peakVel[i] = 0
      powers[i] = 0
    }
  }

  function frame() {
    queued = 0
    if (document.hidden || !cw || !ch) {
      resetState()
      return
    }
    const { active, text, muted, bands, level } = read()
    const reduced = motion.matches

    if (isChannel || active || compact) {
      const maxH = ch * 0.84
      let moving = false

      for (let i = 0; i < count; i++) {
        const distance = Math.abs(i - mid) / mid
        const p = sampleBandPower(bands, level, distance, muted, active)
        powers[i] = p
        const envelope = 0.72 + 0.28 * Math.pow(1 - distance, 0.65)
        const targetH = restHeights[i] + p * (maxH - restHeights[i]) * envelope

        if (reduced || muted) {
          heights[i] = targetH
          peaks[i] = targetH
          peakHold[i] = 0
          peakVel[i] = 0
        } else {
          // Neon Jarvis snappy attack (0.54) and smooth musical release (0.21)
          const coeff = targetH > heights[i] ? 0.54 : 0.21
          const next = heights[i] + (targetH - heights[i]) * coeff
          heights[i] = Math.abs(next - restHeights[i]) < 0.35 && targetH <= restHeights[i]
            ? restHeights[i]
            : next

          // Mastering-grade peak-hold physics
          if (heights[i] >= peaks[i]) {
            peaks[i] = heights[i]
            peakHold[i] = heights[i] > restHeights[i] + 4 ? 12 : 0
            peakVel[i] = 0
          } else if (peakHold[i] > 0) {
            peakHold[i] -= 1
            moving = true
          } else {
            peakVel[i] += 0.09
            peaks[i] = Math.max(heights[i], peaks[i] - peakVel[i])
          }

          if (Math.abs(heights[i] - targetH) > 0.35 || peaks[i] - heights[i] > 0.4) {
            moving = true
          }
        }
      }

      const surface = sizeCanvas(canvas, cw, ch)
      if (surface) {
        if (compact) {
          paintCompactBars(surface.g, surface.w, surface.h, powers, text === 'Speaking')
        } else {
          const filamentStyle = style === 'ribbon' ? (text === 'Speaking' ? 'output' : 'input') : style
          paintFilaments(
            surface.g,
            surface.w,
            surface.h,
            heights,
            peaks,
            restHeights,
            powers,
            filamentStyle,
            !!active,
            reduced,
          )
        }
      }
      if (!reduced && moving) schedule()
      return
    }

    resetState()
    paintRibbon(canvas, style, 0, 0, cw, ch)
  }

  new ResizeObserver((entries) => {
    const box = entries[0]?.contentRect
    cw = box ? Math.round(box.width) : canvas.clientWidth
    ch = box ? Math.round(box.height) : canvas.clientHeight
    schedule()
  }).observe(canvas)
  motion.addEventListener('change', schedule)
  document.addEventListener('visibilitychange', schedule)
  schedule()
  return schedule
}

// Test-only script injected before the shipping widget loads. The native
// example denies all media capture and passes a fixed synthetic track.
;(() => {
  if (window !== window.top) return
  const stats = {
    secure: window.isSecureContext,
    worklet: !!window.AudioWorkletNode,
    getUserMedia: typeof navigator.mediaDevices?.getUserMedia === 'function',
  }
  let context, mic, sourcePromise
  let sentSpeech = false
  let remoteRms = 0
  let turn = 'first',
    speechEnd = 0,
    lastSound = 0
  // Exercise a real call without recording microphone or room audio.
  let scripted = false,
    reviewAudio = false,
    reply,
    recorder,
    replyLength = 0
  async function rehearse(input) {
    const epoch = performance.now()
    stats.okSteps = true
    stats.replies = 0
    for (let index = 0; index < 18; index++) {
      const step = await request('fixture_line', { index })
      if (!step) break
      if (!active()) {
        stats.okSteps = false
        break
      }
      const before = await request('fixture_stats')
      const previous = before.outcomes.length
      turn = 'turn' + index
      const t0 = performance.now()
      input.speak(step.input)
      const replyOffset = replyLength / 16 + speechEnd - t0
      let completed = 0
      const answered = (state) =>
        state.messageCount > (before.messageCount || 0) &&
        (!step.hear.length || step.hear.some((w) => state.lastReply?.toLowerCase().includes(w.toLowerCase())))
      const ok = await until(
        async () => {
          if (!active()) return true
          const now = performance.now()
          if (!lastSound || lastSound < speechEnd) return false
          if (step.interrupt) return now >= speechEnd + stats[turn + 'VoiceMs'] + step.interrupt
          if (step.expect && !completed) {
            const { outcomes } = await request('fixture_stats')
            if (outcomes.length === previous) return false
            if (outcomes[previous] !== step.expect && now - lastSound > 1350) return true
            completed = now
          }
          if (now - lastSound < 620 || status() === 'Speaking' || status() === 'Thinking') return false
          if (completed && (lastSound < completed - 900 || now - completed < 2700 || now - lastSound < 1300))
            return false
          return answered(await request('fixture_stats'))
        },
        Math.max(0, speechEnd - performance.now()) + (step.expect ? 42500 : 22500),
      )
      const after = await request('fixture_stats')
      const spoken = lastSound >= speechEnd && !!lastSound
      const met = step.expect
        ? after.outcomes.length === previous + 1 && after.outcomes.at(previous) === step.expect
        : after.outcomes.length === previous
      if (spoken) stats.replies++
      const matched = step.interrupt ? true : answered(after)
      if (!ok || !met || !spoken || !matched) stats.okSteps = false
      await request('fixture_progress', {
        index: index + 1,
        elapsedMs: Math.round(performance.now() - epoch),
        firstReplyMs: stats[turn + 'VoiceMs'],
        endOfLineMs: Math.round(replyOffset),
        endOfTurnMs: Math.round(replyLength / 16),
        heard: spoken,
        matched,
        timedOut: !ok,
        expected: step.expect,
        met,
        cutIn: step.interrupt > 0,
        actual: after.outcomes.slice(previous),
      })
    }
    stats.activeMs = Math.round(performance.now() - epoch)
  }
  async function keepReplies() {
    if (!reply || !replyLength) return
    const bytes = new Uint8Array(reply.buffer, 0, replyLength * 2)
    let encoded = ''
    for (let i = 0; i < bytes.length; i += 24000)
      encoded += btoa(String.fromCharCode(...bytes.subarray(i, i + 24000)))
    await request('fixture_audio', { audio: encoded })
  }

  const markAudio = () => {
    if (!speechEnd || performance.now() < speechEnd) return
    lastSound = performance.now()
    stats[turn + 'VoiceMs'] ??= Math.round(lastSound - speechEnd)
    if (turn === 'second') stats.secondPlayed = true
  }
  const modelCaptions = new Set()
  const tracks = new Set(),
    meters = []
  const delay = (ms) => new Promise((r) => setTimeout(r, ms))
  const until = async (fn, ms = 5000) => {
    const end = Date.now() + ms
    while (Date.now() < end) {
      if (await fn()) return true
      await delay(80)
    }
    return false
  }
  const request = (op, data = {}) => window.__TAURI_INTERNALS__.invoke('control', { op, data })
  const phase = (phase) => request('fixture_step', { phase })
  const selected = (selector) => document.querySelector(selector)
  const visible = (selector) => !!selected(selector)?.getClientRects().length
  const active = () => selected('.mic')?.getAttribute('aria-pressed') === 'true'
  const status = () => selected('.status')?.textContent || ''
  const makeInput = async () => {
    await phase('capture')
    context ||= new AudioContext()
    await context.resume()
    if (reviewAudio) {
      reply = new Int16Array(270 * 16000)
      await context.audioWorklet.addModule('./input-worklet.js')
    }
    const sink = context.createMediaStreamDestination()
    const speak = (encoded = 'SYNTHETIC_SPEECH') => {
      const samples = new Int16Array(Uint8Array.from(atob(encoded), (c) => c.charCodeAt(0)).buffer)
      const buffer = context.createBuffer(1, samples.length, 24000)
      buffer.copyToChannel(
        Float32Array.from(samples, (x) => x / 32768),
        0,
      )
      speechEnd = performance.now() + 320 + buffer.duration * 1000
      lastSound = 0
      const node = context.createBufferSource()
      node.buffer = buffer
      node.connect(sink)
      node.start(context.currentTime + 0.32)
    }
    mic = sink.stream.getAudioTracks()[0]
    tracks.add(mic)
    stats.multiple_inputs = tracks.size > 1
    return { track: sink.stream, speak }
  }
  const capture = async (constraints) => {
    if (!constraints?.audio || constraints.video) {
      stats.capture_failed = true
      throw Error('Audio only')
    }
    if (sourcePromise) stats.reacquiring = true
    sourcePromise = makeInput()
    return (await sourcePromise).track
  }
  function silenceOutput() {
    const observe = (channel) => {
      if (channel.label !== 'events') return
      channel.addEventListener('message', (e) => {
        try {
          const data = JSON.parse(typeof e.data === 'string' ? e.data : new TextDecoder().decode(e.data))
          // Keep timing and activity only. Do not store IDs, words or recordings.
          if (!sentSpeech) {
            if (data.event_type === 'output.transcript.start' && data.source === 'model')
              modelCaptions.add(data.transcript_id)
            if (
              data.event_type === 'output.transcript.delta' &&
              modelCaptions.has(data.transcript_id) &&
              data.text?.trim()
            )
              stats.earlyCaption = true
            if (data.event_type === 'output.transcript.stop') modelCaptions.delete(data.transcript_id)
          }
          if (['interaction.completed', 'interaction.cancelled'].includes(data.event_type))
            stats.rtc_complete = true
        } catch {
          /* Ignore unrelated data. */
        }
      })
      return channel
    }
    if (window.RTCPeerConnection) {
      const Original = window.RTCPeerConnection
      window.RTCPeerConnection = class ObservedPeer extends Original {
        constructor(...args) {
          super(...args)
          this.addEventListener('connectionstatechange', () => {
            if (this.connectionState === 'connected') stats.rtc_connected = true
            if (this.connectionState === 'failed') stats.rtc_failed = true
          })
          this.addEventListener('datachannel', (e) => observe(e.channel))
          this.addEventListener('track', ({ track }) => {
            if (track.kind !== 'audio' || !context) return
            stats.remote = true
            const node = context.createMediaStreamSource(new MediaStream([track]))
            if (reviewAudio && !recorder) {
              // WebRTC can negotiate multiple remote audio tracks. Mix on
              // one audio clock instead of interleaving their 20 ms buffers.
              recorder = new AudioWorkletNode(context, 'desktop-input', { numberOfOutputs: 0 })
              recorder.port.onmessage = ({ data }) => {
                if (replyLength + data.length <= reply.length) {
                  reply.set(data, replyLength)
                  replyLength += data.length
                }
              }
            }
            if (recorder) {
              const gain = context.createGain()
              gain.gain.value = 0.45
              node.connect(gain).connect(recorder)
            }
            const meter = context.createAnalyser()
            meter.fftSize = 1024
            node.connect(meter)
            const samples = new Float32Array(1024)
            meters.push(
              setInterval(() => {
                meter.getFloatTimeDomainData(samples)
                if (!sentSpeech) {
                  const rms = Math.sqrt(samples.reduce((sum, v) => sum + v * v, 0) / samples.length)
                  remoteRms = Math.max(remoteRms, rms)
                  if (rms >= 0.003) stats.earlyFrames = (stats.earlyFrames ?? 0) + 1
                }
                if (samples.some((n) => Math.abs(n) > 0.001)) {
                  stats.energy = true
                  if (samples.some((n) => Math.abs(n) > 0.006)) markAudio()
                  stats.played = true
                }
              }, 15),
            )
          })
        }
        addTrack(...args) {
          if (args[0].kind === 'audio') stats.publishing = true
          return super.addTrack(...args)
        }
        addTransceiver(...args) {
          if (args[0]?.kind === 'audio') stats.publishing = true
          return super.addTransceiver(...args)
        }
        createDataChannel(...args) {
          const channel = super.createDataChannel(...args)
          observe(channel)
          return channel
        }
      }
    }
    const play = HTMLMediaElement.prototype.play
    HTMLMediaElement.prototype.play = function () {
      this.muted = true
      const element = this
      return play.call(this).then(() => {
        if (element.srcObject) stats.played = true
      })
    }
    const connect = AudioNode.prototype.connect
    AudioNode.prototype.connect = function (target, ...args) {
      if (target === this.context.destination) {
        const silent = this.context.createGain()
        silent.gain.value = 0
        connect.call(silent, target)
        const result = connect.call(this, silent, ...args)
        if (this.buffer) {
          if (reviewAudio) {
            // PCM transports play in a separate AudioContext. Keep a
            // continuous clock, including silence between provider packets.
            if (!recorder) {
              recorder = new AudioWorkletNode(this.context, 'desktop-input', { numberOfOutputs: 0 })
              recorder.port.onmessage = ({ data }) => {
                if (replyLength + data.length <= reply.length) {
                  reply.set(data, replyLength)
                  replyLength += data.length
                }
              }
              const zero = this.context.createConstantSource()
              zero.offset.value = 0
              connect.call(zero, recorder)
              zero.start()
              replyLength = Math.min(reply.length, Math.round(this.context.currentTime * 16000))
            }
            connect.call(this, recorder)
          }
          if (this.buffer.getChannelData(0).some((x) => Math.abs(x) > 0.001)) {
            stats.energy = true
            markAudio()
            this.addEventListener('ended', markAudio, { once: true })
          }
          this.addEventListener(
            'ended',
            () => {
              stats.played = true
              silent.disconnect()
            },
            { once: true },
          )
        }
        return result
      }
      return connect.call(this, target, ...args)
    }
  }
  async function exercise() {
    if (!stats.getUserMedia || !stats.worklet || !stats.secure) return
    const devices = Object.getPrototypeOf(navigator.mediaDevices)
    Object.defineProperty(devices, 'enumerateDevices', {
      configurable: true,
      writable: true,
      value: async () => {
        stats.enumerated = true
        return [
          {
            deviceId: 'default',
            groupId: 'fixture',
            kind: 'audioinput',
            label: 'Fixture input',
          },
        ]
      },
    })
    Object.defineProperty(devices, 'getUserMedia', {
      value: capture,
      configurable: true,
      writable: true,
    })
    if (navigator.mediaDevices.getUserMedia !== capture) return
    silenceOutput()
    stats.setup = true
    if (!(await until(() => document.body?.dataset.ready === 'true', 7000))) return
    stats.scripts = true
    new MutationObserver(() => {
      const text = selected('#notice').textContent
      if (!text) return
      if (/microphone|audio device/i.test(text)) stats.device_error = true
      else if (/connect|session/i.test(text)) stats.bad_signal = true
      else if (/denied|permission|allowed/i.test(text)) stats.denied = true
      else stats.other_error = true
    }).observe(selected('#notice'), {
      childList: true,
      subtree: true,
      characterData: true,
    })
    const config = await request('fixture_stats')
    scripted = !!config.talk
    reviewAudio = !!config.reviewAudio
    const duplex = config.voice === 'duplex'
    if (duplex) {
      stats.quietBeforeSpeech = true
      new MutationObserver(() => {
        if (status() === 'Speaking') {
          if (sentSpeech) stats.indicatedReply = true
          else stats.quietBeforeSpeech = false
        } else if (stats.indicatedReply && status() === 'Listening') stats.listeningAgain = true
      }).observe(selected('.status'), {
        childList: true,
        subtree: true,
        characterData: true,
      })
    }
    await phase('trigger')
    const started = performance.now()
    selected('.mic').click()
    stats.ready = await until(() => status().includes('speak now') || status() === 'Listening', 18000)
    if (stats.ready) stats.readyMs = Math.round(performance.now() - started)
    stats.warmup = status() === 'Calibrating microphone'
    stats.replaced = navigator.mediaDevices.getUserMedia !== capture
    stats.connecting = status() === 'Connecting to Fish'
    stats.starting = status() === 'Starting microphone'
    stats.suspended = context?.state !== 'running'
    if (!stats.ready) return
    stats.compact = visible('.compact .task-mark') && !visible('#goal') && !visible('.stop')
    if (!stats.compact || !visible('.mini-end')) return
    selected('.task-mark').click()
    stats.visibleMute = visible('.mute')
    if (!stats.visibleMute) return
    selected('.mute').click()
    stats.muted = await until(
      () => status() === 'Muted' && (!mic.enabled || mic.readyState === 'ended'),
      2200,
    )
    if (!stats.muted) return
    selected('.mute').click()
    stats.restored = await until(
      () => status() === 'Listening' && mic.enabled && mic.readyState === 'live',
      2200,
    )
    if (!stats.restored) return
    selected('[data-action=minimize]').click()
    if (!visible('.mini-end')) return
    const input = await sourcePromise
    if (duplex) await delay(1600)
    await phase('streaming')
    stats.earlyRmsMillionths = Math.round(remoteRms * 1_000_000)
    sentSpeech = true
    if (scripted) {
      await rehearse(input)
      return
    }
    input.speak()
    const saved = await until(async () => {
      const native = await request('fixture_stats')
      if (native.tool) stats.firstToolMs ??= Math.round(Math.max(0, performance.now() - speechEnd))
      return (
        !active() ||
        ((native.safari ? native.launches === 1 : native.saved) &&
          native.tool &&
          native.transcript &&
          stats.played &&
          stats.energy &&
          (!duplex || stats.listeningAgain))
      )
    }, 31700)
    const follow = 'FOLLOW_UP_SPEECH'
    if (saved && follow && active()) {
      await until(() => lastSound && performance.now() - lastSound > 1100 && status() !== 'Speaking', 9500)
      const answers = () =>
        Array.from(document.querySelectorAll('#widget-feed .assistant p'), (n) => n.textContent).join(' ')
      const before = answers()
      turn = 'second'
      input.speak(follow)
      await until(async () => {
        const state = await request('fixture_stats')
        if (state.recallReceipt) stats.secondToolMs ??= Math.round(Math.max(0, performance.now() - speechEnd))
        stats.rightAnswer = /\b(seven|7)\b/i.test(answers().slice(before.length))
        return !active() || (state.recallReceipt && stats.secondPlayed && stats.rightAnswer)
      }, 19000)
    }
    if (saved) await delay(1900)
  }
  async function main() {
    try {
      await phase('initial')
      await exercise()
    } catch {
      stats.uiError = true
    } finally {
      stats.visibleEnd = visible('.mini-end')
      if (active()) selected(stats.visibleEnd ? '.mini-end' : '.mic').click()
      await until(async () => {
        const state = await request('fixture_stats')
        return (!state.opened || state.closed) && (!state.socket || state.acknowledged !== undefined)
      }, 5500)
      for (const id of meters) clearInterval(id)
      stats.micReleased = await until(
        () => tracks.size > 0 && [...tracks].every((track) => track.readyState === 'ended'),
        3200,
      )
      if ((await request('fixture_stats')).rtc) await until(() => stats.rtc_complete, 4400)
      stats.visibleReceipts = document.querySelectorAll('#widget-feed .feed-step[data-phase=voice]').length
      stats.clean = !active() && (!mic || !mic.enabled || stats.micReleased)
      await phase('finished')
      if (reviewAudio)
        await keepReplies().catch(() => {
          stats.uiError = true
        })
      await context?.close()
      await request('fixture_done', stats)
    }
  }
  window.addEventListener('securitypolicyviolation', (e) => {
    if (/script|worker/.test(e.effectiveDirective)) stats.blocked_code = true
    if (/connect/.test(e.effectiveDirective)) stats.blocked_network = true
    if (/media/.test(e.effectiveDirective)) stats.blocked_audio = true
  })
  window.addEventListener('error', () => {
    stats.uiError = true
  })
  window.addEventListener('unhandledrejection', () => {
    stats.uiError = true
  })
  window.addEventListener('DOMContentLoaded', main, { once: true })
})()

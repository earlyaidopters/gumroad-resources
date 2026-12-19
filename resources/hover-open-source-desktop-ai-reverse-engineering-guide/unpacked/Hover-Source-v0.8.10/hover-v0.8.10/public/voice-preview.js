import { icon } from './layout.js'
import { pcm } from './playout.js'

// Auditioning never opens a voice session. Keep a small per-dialog cache so
// replaying the same greeting does not incur another request.
export function previews(send, status) {
  let context, playing
  const cache = new Map()
  function display(item, phase) {
    const { button, title } = item
    button.dataset.state = phase
    button.title =
      phase === 'idle' ? 'Preview ' + title : phase === 'waiting' ? 'Cancel preview' : 'Stop preview'
    button.setAttribute('aria-label', button.title)
    button.setAttribute('aria-pressed', String(phase !== 'idle'))
    button.innerHTML = icon(phase === 'waiting' ? 'circle-dashed' : phase === 'playing' ? 'stop' : 'play')
  }
  function stop() {
    const item = playing
    if (!item) return
    playing = null
    if (item.waiting) send('cancel_preview', { id: item.id }).catch(() => {})
    if (item.node) {
      item.node.onended = null
      item.node.stop()
      item.node.disconnect()
    }
    display(item, 'idle')
    status()
  }
  async function play(button, row, service) {
    const previous = playing?.button
    stop()
    if (!row || previous === button) return
    const key = [service, row.id, row.locale].join('/')
    const title = row.name || row.id
    const item = (playing = { id: crypto.randomUUID(), button, title })
    display(item, 'waiting')
    status('Preparing ' + title + '…')
    try {
      context ||= new AudioContext()
      await context.resume()
      if (playing !== item) return
      let buffer = cache.get(key)
      if (!buffer) {
        item.waiting = true
        const reply = await send('preview_voice', {
          id: item.id,
          service,
          preset: row.id,
          locale: row.locale,
        })
        item.waiting = false
        if (playing !== item) return
        const bytes = Uint8Array.from(atob(reply.pcm), (ch) => ch.charCodeAt(0))
        if (!bytes.length || bytes.length % 2 || bytes.length > 384000)
          throw Error('No audio for this voice.')
        const data = pcm(new Int16Array(bytes.buffer))
        buffer = context.createBuffer(1, data.length, 24000)
        buffer.copyToChannel(data, 0)
        if (cache.size >= 12) cache.delete(cache.keys().next().value)
        cache.set(key, buffer)
      }
      const node = context.createBufferSource()
      node.buffer = buffer
      node.connect(context.destination)
      node.onended = () => {
        node.disconnect()
        if (playing !== item) return
        playing = null
        display(item, 'idle')
        status()
      }
      node.start()
      item.node = node
      display(item, 'playing')
      status('Playing ' + title)
    } catch (error) {
      if (playing === item) {
        stop()
        status(String(error?.message || error).replace(/[\u2013\u2014]/g, '-'))
      }
    }
  }
  function clear() {
    stop()
    cache.clear()
    context?.close().catch(() => {})
    context = null
  }
  return { play, stop, clear }
}

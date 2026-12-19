import { $, all, icon } from './layout.js'
const load = async (src) => {
  const image = new Image()
  image.src = src
  await image.decode()
  if (image.naturalWidth * image.naturalHeight > 36e6) throw Error('Use an image up to 36 megapixels.')
  return image
}
function layer(ctx, item, w, h) {
  const { x, y, kind, text } = item,
    u = Math.min(w, h) / 720
  ctx.save()
  ctx.translate(x * w, y * h)
  ctx.scale(u, u)
  ctx.strokeStyle = '#ffd684'
  ctx.fillStyle = '#ffd684'
  ctx.lineWidth = 5
  ctx.shadowBlur = 8
  ctx.shadowColor = '#0009'
  if (kind === 'text') {
    ctx.font = '700 68px Geist, sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillStyle = '#fff'
    ctx.strokeStyle = '#14121ec9'
    ctx.strokeText(text, 0, 0, (w / u) * 0.91)
    ctx.fillText(text, 0, 0, (w / u) * 0.91)
  } else if (kind === 'circle') {
    ctx.beginPath()
    ctx.arc(0, 0, 75, 0, 2 * Math.PI)
    ctx.stroke()
  } else {
    ctx.beginPath()
    ctx.moveTo(0, 0)
    ctx.bezierCurveTo(68, -78, -68, -78, 0, 0)
    ctx.fill()
    ctx.beginPath()
    ctx.arc(0, -38, 8, 0, Math.PI * 2)
    ctx.fillStyle = '#16171a'
    ctx.fill()
  }
  ctx.restore()
}
const blank = () => ({ base: null, layers: [], grade: {} })
export function studio({ send, notify, protect, ask }) {
  const canvas = $('#canvas'),
    ctx = canvas.getContext('2d')
  let current = blank(),
    undo = [],
    versions = [],
    selected = -1,
    tool = null,
    split = false,
    reqId = null,
    fromTask = false,
    sliderStart = null,
    frame,
    ticker
  // Keep each version's adjustments and layers when switching through chat or the toolbar.
  // A weak key lets evicted images and their edits go together.
  const edits = new WeakMap()
  const snapshot = () => ({
    ...current,
    layers: structuredClone(current.layers),
    grade: { ...current.grade },
    selected,
  })
  const remember = (item = snapshot()) => {
    undo.push(item)
    if (undo.length > 24) undo.shift()
  }
  function paint() {
    const { base, grade, layers } = current
    const w = base?.naturalWidth || 1280,
      h = base?.naturalHeight || 720
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w
      canvas.height = h
    }
    ctx.save()
    ctx.fillStyle = '#141923'
    ctx.fillRect(0, 0, w, h)
    if (base) {
      const n = (k) => (grade[k] || 0) / 100
      ctx.filter = `brightness(${1 + n('exposure')}) contrast(${1 + n('contrast')}) saturate(${1 + n('saturation')})`
      ctx.drawImage(base, 0, 0, w, h)
      ctx.filter = 'none'
      if (
        !('filter' in CanvasRenderingContext2D.prototype) &&
        [n('exposure'), n('contrast'), n('saturation')].some(Boolean)
      ) {
        const pic = ctx.getImageData(0, 0, w, h),
          d = pic.data
        const exposure = 1 + n('exposure'),
          contrast = 1 + n('contrast'),
          sat = 1 + n('saturation')
        for (let i = 0; i < d.length; i += 4) {
          const gray = d[i] * 0.2126 + d[i + 1] * 0.7152 + d[i + 2] * 0.0722
          for (let c = 0; c < 3; c++)
            d[i + c] = ((gray + (d[i + c] - gray) * sat) * exposure - 128) * contrast + 128
        }
        ctx.putImageData(pic, 0, 0)
      }
      if (n('warmth')) {
        ctx.fillStyle = n('warmth') > 0 ? '#ff9b22' : '#379aff'
        ctx.globalAlpha = Math.abs(n('warmth')) * 0.42
        ctx.fillRect(0, 0, w, h)
        ctx.globalAlpha = 1
      }
      if (n('vignette')) {
        const gradient = ctx.createRadialGradient(
          w / 2,
          h / 2,
          Math.min(w, h) * 0.12,
          w / 2,
          h / 2,
          Math.hypot(w, h) / 2,
        )
        gradient.addColorStop(0, 'transparent')
        gradient.addColorStop(1, n('vignette') > 0 ? 'black' : 'white')
        ctx.fillStyle = gradient
        ctx.globalAlpha = Math.abs(n('vignette'))
        ctx.fillRect(0, 0, w, h)
        ctx.globalAlpha = 1
      }
    }
    layers.forEach((v) => layer(ctx, v, w, h))
    if (split && versions.length) {
      ctx.save()
      ctx.beginPath()
      ctx.rect(0, 0, w / 2, h)
      ctx.clip()
      ctx.drawImage(versions[selected > 0 ? selected - 1 : 0], 0, 0, w, h)
      ctx.restore()
      ctx.fillStyle = '#ffe3ae'
      ctx.fillRect(w / 2 - 1, 0, Math.max(2, w / 750), h)
    }
    ctx.restore()
  }
  function sync() {
    for (const v of all('.grade')) {
      v.value = current.grade[v.dataset.filter] || 0
      v.previousElementSibling.value = v.value
    }
    $('#versions').innerHTML = versions
      .map((_, i) => `<button data-version="${i}" aria-pressed="${selected === i}">V${i + 1}</button>`)
      .join('')
    $('#stage-empty').hidden = !!current.base || !!current.layers.length
    for (const kind of ['pin', 'circle', 'compare'])
      $('[data-action="' + kind + '"]').setAttribute(
        'aria-pressed',
        kind === 'compare' ? split : tool === kind,
      )
    $('[data-action="undo"]').disabled = !undo.length
    $('[data-action="compare"]').disabled = !current.base
    canvas.style.cursor = tool ? 'crosshair' : current.layers.length ? 'move' : 'default'
    paint()
  }
  function saveVersion() {
    if (current.base) edits.set(current.base, snapshot())
    sliderStart = null
  }
  function restore() {
    saveVersion()
    current = undo.pop()
    selected = current.base ? versions.indexOf(current.base) : -1
    split = false
    tool = null
  }
  function choose(i) {
    const base = versions[i]
    if (!base || (current.base === base && selected === i)) return
    saveVersion()
    remember()
    current = edits.get(base) || { ...blank(), base }
    selected = i
    split = false
    tool = null
    sync()
  }
  function add(base) {
    if (versions.length >= 6) {
      const evicted = versions.shift()
      undo = []
      if (current.base === evicted) current = blank()
      selected = current.base ? versions.indexOf(current.base) : -1
    }
    versions.push(base)
    choose(versions.length - 1)
  }
  function imageURL(max = Infinity) {
    split = false
    sync()
    if (Math.max(canvas.width, canvas.height) <= max) return canvas.toDataURL()
    const tmp = document.createElement('canvas'),
      scale = max / Math.max(canvas.width, canvas.height)
    tmp.width = Math.round(canvas.width * scale)
    tmp.height = Math.round(canvas.height * scale)
    tmp.getContext('2d').drawImage(canvas, 0, 0, tmp.width, tmp.height)
    return tmp.toDataURL()
  }
  function cancel() {
    clearInterval(ticker)
    reqId = null
    fromTask = false
    $('#busy').hidden = true
    $('#busy').removeAttribute('title')
    $('#render button').disabled = false
  }
  for (const el of all('.grade')) {
    el.oninput = () => {
      if (reqId) {
        el.value = current.grade[el.dataset.filter] || 0
        return
      }
      if (!sliderStart) sliderStart = snapshot()
      split = false
      $('[data-action="compare"]').setAttribute('aria-pressed', 'false')
      current.grade[el.dataset.filter] = Number(el.value)
      el.previousElementSibling.value = el.value
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(paint)
    }
    el.onchange = () => {
      if (sliderStart) remember(sliderStart)
      sliderStart = null
      sync()
    }
  }
  canvas.onclick = (e) => {
    if (reqId || (!tool && !current.layers.length)) return
    const box = canvas.getBoundingClientRect(),
      pos = { x: (e.clientX - box.left) / box.width, y: (e.clientY - box.top) / box.height }
    remember()
    if (tool) current.layers.push({ kind: tool, ...pos })
    else Object.assign(current.layers.at(-1), pos)
    tool = null
    split = false
    sync()
  }
  $('#image-file').onchange = (e) => {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    protect(null, async () => {
      if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 32e6)
        throw Error('Use a PNG, JPEG or WebP under 32 MB.')
      const url = URL.createObjectURL(file)
      try {
        const img = await load(url)
        cancel()
        add(img)
      } finally {
        URL.revokeObjectURL(url)
      }
    })
  }
  $('#studio').onclick = (e) => {
    const b = e.target.closest('button')
    if (!b || b.closest('#render')) return
    const { action, version } = b.dataset
    protect(b, async () => {
      if (action === 'reset') {
        if (
          !(await ask(
            'Clear this canvas?',
            'This removes all open versions and layers from this session.',
            'Clear canvas',
          ))
        )
          return
        if (fromTask) await send('stop')
        cancel()
        versions = []
        undo = []
        sliderStart = null
        current = blank()
        selected = -1
        tool = null
        split = false
        sync()
        return
      }
      if (reqId) throw Error('Wait for generation or clear this canvas to cancel.')
      if (version !== undefined) return choose(Number(version))
      if (action === 'import') $('#image-file').click()
      if (action === 'save-png') {
        if (!current.base && !current.layers.length) throw Error('Add an image or text first.')
        await send('export', { format: 'png', data: imageURL() })
        notify('PNG saved to Downloads')
      }
      if (action === 'undo' && undo.length) restore()
      if (action === 'pin' || action === 'circle') {
        split = false
        tool = tool === action ? null : action
        if (tool) notify('Click the canvas to place a ' + tool)
      }
      if (action === 'compare') split = !split
      if (action === 'add-title') {
        const text = $('#title-text').value.trim()
        if (!text) throw Error('Enter a headline first.')
        remember()
        current.layers.push({ kind: 'text', text, x: 0.5, y: 0.45 })
        $('#title-text').value = ''
        split = false
        tool = null
      }
      sync()
    }).then(() => sync())
  }
  function showProgress(id, size) {
    $('#busy').hidden = false
    const start = performance.now()
    const update = () => {
      if (id === reqId)
        $('#render-clock').textContent =
          'Generating · ' + size + ' · ' + ((performance.now() - start) / 1000).toFixed(1) + 's'
    }
    update()
    ticker = setInterval(update, 100)
    $('#render button').disabled = true
  }
  function startTask({ req_id: id, size, ratio, prompt }) {
    if (!id || reqId) return
    reqId = id
    fromTask = true
    // An unsent draft stays intact. The active request is visible in the
    // progress label even when a different prompt is being edited.
    const draft = $('#prompt')
    if (!draft.value || draft.value === draft.dataset.generated) {
      draft.value = draft.dataset.generated = prompt
      if (Array.from($('#ratio').options).some((o) => o.value === ratio)) $('#ratio').value = ratio
    }
    $('#busy').title = prompt
    showProgress(id, size)
  }
  function settle(id) {
    if (fromTask && id === reqId) cancel()
  }
  $('#render').onsubmit = (e) => {
    e.preventDefault()
    if (reqId) return
    const id = (reqId = crypto.randomUUID())
    const size = $('#resolution').value
    $('#resolution').value = '1K'
    showProgress(id, size)
    ;(async () => {
      try {
        const reference = current.base || current.layers.length ? imageURL(1536) : undefined
        const { url } = await send('studio', {
          reqId: id,
          prompt: $('#prompt').value,
          ratio: $('#ratio').value,
          size,
          reference,
        })
        if (id !== reqId) return
        const img = await load(url)
        if (id === reqId) {
          add(img)
          notify('New version ready')
        }
      } catch (err) {
        if (reqId === id) notify(err, true)
      } finally {
        if (id === reqId) cancel()
      }
    })()
  }
  sync()
  async function control(c) {
    if (reqId && (!fromTask || c.action !== 'load_image')) return false
    const expected = reqId
    const { action, field, x, y } = c
    if (action === 'load_image') {
      if (!c.url) return false
      try {
        const previous = versions.findIndex((v) => v.src === c.url)
        if (previous !== -1) {
          // Reopening the current result must preserve its layers and edits.
          if (previous !== selected || current.base !== versions[previous]) choose(previous)
          return true
        }
        const img = await load(c.url)
        if (reqId !== expected) return false
        const draft = $('#prompt')
        if (c.prompt && (!draft.value || draft.value === draft.dataset.generated))
          draft.value = draft.dataset.generated = c.prompt
        add(img)
        return true
      } catch {
        return false
      }
    }
    if (action === 'prepare_image') {
      $('#prompt').value = c.prompt
      $('#resolution').value = c.size
      $('#prompt').focus()
      return true
    }
    if (action === 'undo') {
      if (!undo.length) return false
      restore()
    } else if (action === 'compare') {
      if (!current.base) return false
      split = !split
    } else if (action === 'color_grade') {
      if (!current.base || !all('.grade').some((el) => el.dataset.filter === field)) return false
      const next = Math.max(-75, Math.min(75, (current.grade[field] || 0) + c.delta))
      if (next === current.grade[field]) return false
      remember()
      split = false
      current.grade[field] = next
    } else if (action === 'draw_circle' || action === 'drop_pin') {
      remember()
      split = false
      current.layers.push({ kind: action === 'draw_circle' ? 'circle' : 'pin', x, y })
    } else if (action === 'add_text') {
      remember()
      split = false
      current.layers.push({ kind: 'text', text: c.text, x: 0.5, y: 0.45 })
    } else return false
    tool = null
    sync()
    return true
  }
  return { cancel, control, startTask, settle }
}

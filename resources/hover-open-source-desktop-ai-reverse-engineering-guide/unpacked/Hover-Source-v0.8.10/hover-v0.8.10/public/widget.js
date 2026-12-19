// Use pointer capture rather than a native drag region. A stationary click
// still activates the button and the text field stays selectable.
export function widgetGesture(root, send, onError) {
  let drag,
    pending,
    moving = false,
    suppress = false
  async function move() {
    if (moving) return
    moving = true
    try {
      while (pending) {
        const request = pending
        pending = null
        await send('move_widget', request)
      }
    } catch (e) {
      onError(e, true)
    } finally {
      moving = false
    }
  }
  root.addEventListener('pointerdown', (e) => {
    suppress = false
    const handle = e.target.closest('[data-grab]')
    if (!handle || e.button !== 0 || !e.isTrusted) return
    handle.setPointerCapture(e.pointerId)
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, startX: e.screenX, startY: e.screenY }
  })
  root.addEventListener('pointermove', (e) => {
    if (!drag || drag.id !== e.pointerId || !(e.buttons & 1)) return
    if (!suppress && Math.hypot(e.screenX - drag.startX, e.screenY - drag.startY) < 4) return
    suppress = true
    root.classList.add('moving')
    pending = { x: drag.x, y: drag.y, done: false }
    move()
  })
  const finish = (e) => {
    if (drag?.id !== e.pointerId) return
    root.classList.remove('moving')
    if (suppress) {
      pending = { x: drag.x, y: drag.y, done: true }
      move()
    }
    drag = null
  }
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture'])
    root.addEventListener(event, finish)
  root.addEventListener(
    'click',
    (e) => {
      if (!suppress || !e.detail) return
      suppress = false
      e.preventDefault()
      e.stopImmediatePropagation()
    },
    true,
  )
}

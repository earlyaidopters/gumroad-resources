// A working physical-input listener is required even after a grant. Keep
// unrelated errors out of setup and never submit work from a settings update.
export function desktopAccess(permissions = {}) {
  const missing = []
  if (!permissions.accessibility) missing.push(['accessibility', 'Accessibility'])
  if (!permissions.monitor && !permissions.monitor_allowed) missing.push(['monitor', 'Input Monitoring'])
  const reconnecting = !permissions.monitor && !!permissions.monitor_allowed
  return { missing, reconnecting, ready: !missing.length && !reconnecting }
}

export function accessPrompt(state, issue = '', setup = false) {
  const p = state.permissions || {}
  const desktop =
    setup ||
    /screen access|screen context|active window|accessibility|input monitor|desktop (access|control|setup)/i.test(
      issue,
    )
  const access = desktopAccess(p)
  const enable = desktop && !state.prefs.screen
  const focus = /^Check (Accessibility|Input Monitoring|Screen Recording) in Desktop setup\.$/.exec(issue)?.[1]
  const steps =
    !desktop || (!setup && focus === 'Screen Recording')
      ? []
      : setup || !focus
        ? access.missing
        : access.missing.filter(([, label]) => label === focus)
  if (/Screen Recording|Screen capture/i.test(issue) && !p.capture)
    steps.push(['capture', 'Screen Recording'])
  if (/microphone|audio input|NotAllowedError/i.test(issue) && !p.microphone)
    steps.push(['microphone', 'Microphone'])
  if (enable)
    return {
      enable,
      steps: [],
      label: 'Enable desktop',
      hint: 'Share active window labels with your model to use desktop controls.',
    }
  if (steps.length) {
    const reveal = !!state.can_reveal && steps.some(([key]) => ['accessibility', 'monitor'].includes(key))
    return {
      steps,
      reveal,
      label: 'Check ' + steps[0][1],
      hint: reveal
        ? 'Already on? Remove the old Hover entry, then add this copy.'
        : 'Allow access in system settings. Hover will check again automatically.',
    }
  }
  if (desktop && access.reconnecting && (setup || !focus || focus === 'Input Monitoring'))
    return {
      steps,
      label: 'Reconnecting input',
      hint: 'Access is on. Restart Hover if the input monitor stays offline.',
    }
  return { steps, label: '', hint: 'Desktop control is ready.' }
}

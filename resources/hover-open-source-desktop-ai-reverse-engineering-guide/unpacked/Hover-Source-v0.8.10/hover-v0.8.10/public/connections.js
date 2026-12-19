import { geminiSettings, catalogDialog, catalog } from './voice-catalog.js'
import { bridgeForm, bridgePanel } from './bridge.js'
import { providerForm, providerPanel, pendingLogin } from './providers.js'
import { $, all, icon, safe, option, select, sw, header, voices, googleVoice, fireIcon } from './layout.js'

const services = {
  google: 'Google AI',
  fish: 'Fish Audio',
  firecrawl: 'Firecrawl',
  anthropic: 'Anthropic',
  openai: 'OpenAI',
  compatible: 'Compatible API',
}
const permissionNames = {
  accessibility: 'Accessibility',
  monitor: 'Input monitoring',
  capture: 'Screen recording',
  microphone: 'Microphone',
}
const sections = {
  planner: 'Execution',
  voice: 'Voice',
  permissions: 'Desktop access',
  keys: 'API keys',
  integrations: 'Integrations',
}
const field = (key, title, hint = '', more = '') =>
  `<label>${title}<input id="${key}" placeholder="${hint}" autocomplete="off" ${more}></label>`
const consent = () => `<div class="group"><h2>Desktop access</h2>
${sw('screen', 'Read the active window', 'Allow your model and Decision 2 to see the window title and control labels. OCR can read custom controls.')}
${sw('incognito_shield', 'Incognito shield', 'Avoid reading anything in Incognito, InPrivate or Private Browsing windows: no text, controls, URLs or screenshots.')}
${sw('pixels', 'Include window images', 'Share a screenshot when possible. Hide private content before you start.')}
${sw('thumbnails', 'Save local previews', 'Keep small screenshots in your activity log. Exports include these images.')}
</div>
<div class="group"><h2>System permissions</h2><p class="hint">Desktop control uses Accessibility and Input Monitoring. Access updates automatically. Images and voice are optional.</p>
<div class="provider-line" id="repair-access" hidden><span><strong>Already enabled?</strong><small>Remove the old Hover entry, then add this copy.</small></span><button type="button" class="soft" data-action="reveal-app">Show Hover in Finder</button></div>
${Object.entries(permissionNames)
  .map(
    ([kind, title]) =>
      `<div class="provider-line"><span><strong>${title}</strong><small id="permission-${kind}">Checking</small></span><button class="soft" data-permission="${kind}" type="button">Open settings ${icon('arrow-square-out')}</button></div>`,
  )
  .join('')}
</div>`
function form() {
  return `${header('Connections', 'Choose what runs tasks, answers questions and searches the web.', `<button data-action="refresh" class="soft">${icon('arrow-clockwise')} Refresh</button>`)}
    <div class="config-tabs" aria-label="Connection settings" role="tablist">${Object.entries(sections)
      .map(
        ([name, label]) =>
          `<button class="tab" id="choose-${name}" role="tab" aria-controls="settings-${name}" data-panel="${name}">${label}</button>`,
      )
      .join('')}</div>
    ${pendingLogin()}
    <form id="preferences" aria-label="Connection preferences"><div class="group-wrap">
    <div data-section="planner">${providerForm()}</div>
    <div data-section="voice" hidden>
       <div class="group voice-setup">
       <aside class="voice-portrait"><img width="230" height="119" alt="" id="voice-print" loading="lazy">
         <h2 id="voice-title"></h2>
         <p id="voice-description"></p>
         <span id="audio-capabilities"></span>
       </aside>
       <div class="voice-fields">
       <div class="field-grid"><label>Service${select('voice', voices, 'Voice service')}</label><label>Microphone${select('mic', { '': 'System default' }, 'Microphone')}</label></div>
        <div id="mic-options">${sw('direct_mic', 'Direct input', 'Boost quiet interfaces. Use headphones and system default for a Mac studio mic on input 1.')}</div>
        <div id="fish-voice">${field('fish_voice', 'Voice ID', 'Account default')}</div>
        <p class="hint" id="fish-live-note" hidden>Uses Fish Realtime1-Mini with a Fish API key. No private agent required. Connected time is billed even on mute. Audio, tool results and transcripts go to Fish under your account’s retention settings.</p>
        <div id="agent">
          <p class="hint">Calls use your Fish Audio account balance.</p>
          <div class="field-grid">${field('agent_id', 'Private agent ID', 'Created during setup')}</div>
          <p class="hint">Setup connects six local tools to a private agent. Recording stays off.</p>
          <div class="button-row"><button class="soft" type="button" data-action="setup-agent">Set up private agent</button><button type="button" class="soft" data-action="verify-agent">Verify agent</button></div>
        </div>
        ${geminiSettings()}
        <p class="hint" id="text-hint" hidden>Type a command or use dictation in the command field.</p>
       </div>
      </div>
    </div>
    <div data-section="permissions" hidden>${consent()}</div>
    <div data-section="keys" hidden>
      <div class="group"><h2>API keys</h2><p class="hint">New keys are stored in your system credential manager. Removing one restores any key in your home environment file. Saved keys are never displayed.</p><p class="hint" id="bound-key"></p>
        ${Object.entries(services)
          .map(
            ([key, title]) =>
              `<div class="provider-line"><span><strong>${key === 'firecrawl' ? fireIcon : ''}${title}</strong><small id="key-${key}"></small></span><button class="soft" data-key="${key}" type="button">Manage key</button></div>`,
          )
          .join('')}
      </div>
    </div>
    <div data-section="integrations" hidden>
      <div class="group"><h2>Memory and Workspace</h2>
        ${sw('embedding', 'Semantic memory search', 'Generate vectors with Google Embedding 2. Saved facts and search terms go to Google. Keyword search stays local.')}
        ${sw('allow-workspace', 'Enable Google Workspace', 'Use your local Workspace CLI for mail and calendar. Drafts require a separate review.')}
        <p id="gws-status" class="hint"></p>
        <div class="button-row"><button data-login="gws" type="button" class="soft" id="login-workspace" hidden>Sign in with Google ${icon('arrow-square-out')}</button><span class="hint" id="gws-note" hidden>Requests read access to Gmail and Calendar.</span></div>
      </div>
      ${bridgeForm()}
      <div class="group"><h2>Local profile</h2><div class="field-grid">${field('display_name', 'Display name', 'Optional', 'maxlength="32"') + field('timezone', 'Time zone', 'local', 'maxlength="64"')}</div><p class="hint">Use local for the system time zone, or enter an IANA name such as Europe/London.</p></div><div class="group"><h2>Application</h2><div class="button-row"><button class="quiet" type="button" data-action="licenses">Interface licenses</button><button type="button" class="soft danger push" data-action="quit">Quit Hover</button></div></div>
    </div>
    </div><footer class="save-bar"><span class="hint" id="save-hint">Changes apply when you save.</span><div class="button-row"><button type="button" class="quiet" id="discard-settings" data-action="discard" hidden>Discard</button><button class="primary">Save settings ${icon('check')}</button></div></footer>
    </form>`
}
export function connections({ send, save, refresh, current, notify, protect }) {
  const root = $('#connections')
  root.innerHTML = form() + catalogDialog()
  const library = catalog({ current, changed, send })
  const micReady = !!navigator.mediaDevices?.getUserMedia
  const rtc = !!window.RTCPeerConnection,
    pcm = !!window.AudioWorkletNode
  const portraits = {
    fish_realtime: [
      'Speech to speech',
      'Talk naturally or interrupt. Fish hears your voice directly and can use your tools.',
    ],
    fish: ['Full duplex', 'Fish Audio uses Live 3. You can interrupt and change direction while it speaks.'],
    duplex: ['Full duplex', 'Talk and listen at the same time. Optimized for English.'],
    gemini: ['Multilingual', 'Pick a voice and an accent for everyday conversation.'],
    gemini4: ['Classic Live', 'Keep the previous Gemini voice experience.'],
    text: ['Text only', 'Use the keyboard with no cloud voice session.'],
  }
  let dirty = false,
    activePanel = 'planner',
    version = null,
    generation = 0
  const bridge = bridgePanel({ send, current, notify, protect })
  const provider = providerPanel({ current, send, notify, values, changed, probe, protect })
  for (const x of all('[data-section]')) {
    x.id = 'settings-' + x.dataset.section
    x.setAttribute('role', 'tabpanel')
    x.setAttribute('aria-labelledby', 'choose-' + x.dataset.section)
    x.tabIndex = -1
  }
  const panel = (name = activePanel, focus = true) => {
    if (!(name in sections)) return
    bridge.conceal()
    activePanel = name
    const target = $('#settings-' + name)
    // Reattach the form after a native hide/show. This refreshes the accessibility
    // subtree in the hosted webview while keeping unsaved inputs and listeners.
    const form = $('#preferences')
    if (focus && form) {
      form.remove()
      root.appendChild(form)
    }
    for (const x of all('[data-section]')) x.hidden = x !== target
    for (const x of all('.config-tabs [data-panel]')) {
      const selected = x.dataset.panel === name
      x.classList.toggle('active', selected)
      x.setAttribute('aria-selected', String(selected))
      x.tabIndex = selected ? 0 : -1
    }
    if (focus) target.focus({ preventScroll: true })
    $('#scroll').scrollTop = 0
  }
  panel('planner', false)
  $('.config-tabs').onkeydown = (e) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return
    e.preventDefault()
    const keys = Object.keys(sections)
    const i = keys.indexOf(activePanel)
    const next =
      keys[
        e.key === 'Home'
          ? 0
          : e.key === 'End'
            ? keys.length - 1
            : (i + keys.length + (e.key === 'ArrowRight' ? 1 : -1)) % keys.length
      ]
    panel(next, false)
    $('#choose-' + next).focus()
  }
  const change = () => {
    const voice = $('#voice').value
    library.update(voice)
    const portrait = portraits[voice] || portraits.text
    $('#voice-title').textContent = portrait[0]
    $('#voice-description').textContent = portrait[1]
    const print = voice === 'fish_realtime' ? 'fish' : voice
    $('#voice-print').src = './instrument-' + (Object.hasOwn(portraits, print) ? print : 'text') + '.svg'
    const supported = micReady && (voice === 'fish' ? rtc : voice === 'duplex' ? rtc || pcm : pcm)
    const badge = $('#audio-capabilities')
    badge.textContent =
      voice === 'text' ? 'Microphone off' : supported ? 'Audio supported' : 'Audio unavailable'
    badge.dataset.ready = voice === 'text' ? 'off' : String(supported)
    badge.title = supported ? 'Checks browser audio features. You still need microphone access.' : ''
    $('#fish-voice').hidden = !['fish', 'fish_realtime'].includes(voice)
    $('#fish-live-note').hidden = voice !== 'fish_realtime'
    $('#agent').hidden = voice !== 'fish'
    $('#gemini-audio').hidden = !googleVoice(voice)
    $('#gemini-mode').textContent =
      voice === 'duplex'
        ? 'Audio only. Google bills connected time, even on mute. End the call to stop billing.'
        : 'Press Space to interrupt a reply. Your mic pauses during playback to prevent echo.'
    $('#text-hint').hidden = voice !== 'text'
    $('#mic').disabled = voice === 'text'
    $('#mic-options').hidden = voice === 'text'
    $('#pixels').disabled = $('#thumbnails').disabled = !$('#screen').checked
    provider.update(dirty)
  }
  const render = (s = current(), force = false) => {
    if (!s?.prefs) return
    const source = {
      vault: 'System credential store',
      home: 'Home configuration',
      environment: 'Process environment',
    }
    for (const name in services)
      $('#key-' + name).textContent = s.keys[name] ? source[s.sources?.[name]] || 'Key available' : 'No key'
    $('#bound-key').textContent =
      'Compatible API keys are bound to the saved address ' + s.prefs.compatible_url
    if (s.router_key && !s.keys.compatible)
      $('#key-compatible').textContent = 'OpenRouter key · Default endpoint only'
    for (const name in permissionNames)
      $('#permission-' + name).textContent = s.permissions[name]
        ? 'Available'
        : name === 'monitor' && s.permissions.monitor_allowed
          ? 'Reconnecting'
          : 'Off'
    $('#repair-access').hidden =
      !s.can_reveal ||
      (s.permissions.accessibility && (s.permissions.monitor || s.permissions.monitor_allowed))
    if (!force && dirty) {
      if (version && s.settings_id !== version)
        $('#save-hint').textContent = 'Settings changed. Discard this draft to reload.'
      return
    }
    version = s.settings_id
    for (const [k, v] of Object.entries(s.prefs)) {
      const el = $('#' + (k === 'vessel' ? 'planner' : k === 'workspace' ? 'allow-workspace' : k))
      if (!el || !root.contains(el)) continue
      if (el.type === 'checkbox') el.checked = v
      else {
        if (el.tagName === 'SELECT' && v && !Array.from(el.options).some((o) => o.value === v))
          el.insertAdjacentHTML(
            'beforeend',
            option(
              v,
              k.endsWith('_profile') || ['gemini_locale', 'gemini_voice', 'duplex_voice'].includes(k)
                ? v
                : 'Previously selected',
            ),
          )
        el.value = v
      }
    }
    dirty = false
    $('#discard-settings').hidden = true
    $('#save-hint').textContent = 'Changes apply when you save.'
    change()
  }
  function values() {
    const next = { ...current().prefs }
    for (const key in current().prefs) {
      const el = $('#' + (key === 'vessel' ? 'planner' : key === 'workspace' ? 'allow-workspace' : key))
      if (el && root.contains(el))
        next[key] =
          el.type === 'checkbox' ? el.checked : el.type === 'number' ? el.valueAsNumber : el.value.trim()
    }
    if (!next.screen) {
      next.pixels = false
      next.thumbnails = false
    }
    return next
  }
  async function commit() {
    if (!$('#preferences').reportValidity()) throw Error('Please check your settings.')
    const v = values()
    if (v.timezone && v.timezone !== 'local') {
      try {
        new Intl.DateTimeFormat([], { timeZone: v.timezone })
      } catch {
        throw Error('Enter a valid time zone or use local.')
      }
    } else v.timezone = 'local'
    $('#preferences').inert = true
    try {
      await save({ ...v, onboarded: true }, version)
      render(current(), true)
    } finally {
      $('#preferences').inert = false
    }
    if (!v.workspace) $('#login-workspace').hidden = $('#gws-note').hidden = true
    probe().catch((e) => notify(e, true))
  }
  async function probe() {
    render()
    const id = ++generation
    await Promise.allSettled([
      send('auth_status', { draft: values() })
        .then((v) => {
          if (generation !== id) return
          provider.health(v)
          const enabled = current().prefs.workspace
          $('#gws-status').textContent = !v.gws
            ? 'Install the Workspace CLI to sign in.'
            : !enabled
              ? 'Workspace installed. Enable and save to check sign-in.'
              : (v.workspace_signed_in ? 'Signed in to Workspace. ' : 'Sign in with the Workspace CLI. ') +
                (v.drafts ? 'Draft helper installed.' : 'Draft helper missing.')
          $('#gws-note').hidden = $('#login-workspace').hidden = !enabled || !v.gws || v.workspace_signed_in
        })
        .catch((error) => {
          if (id === generation) notify(error, true)
        }),
      bridge.sync().catch((error) => notify(error, true)),
      navigator.mediaDevices?.enumerateDevices().then((devices) => {
        if (generation !== id) return
        const prev = $('#mic').value
        $('#mic').innerHTML =
          option('', 'System default') +
          devices
            .filter((x) => x.kind === 'audioinput' && x.deviceId)
            .map((x, i) => option(x.deviceId, x.label || 'Input ' + (i + 1)))
            .join('')
        if (prev && !Array.from($('#mic').options).some((o) => o.value === prev))
          $('#mic').insertAdjacentHTML('beforeend', option(prev, 'Saved input'))
        $('#mic').value = prev
      }),
    ])
  }
  function editKey(name) {
    if (
      name === 'compatible' &&
      ($('#compatible_url').value.trim() !== current().prefs.compatible_url ||
        $('#compatible_protocol').value !== current().prefs.compatible_protocol)
    ) {
      notify('Save the endpoint before managing its key.', true)
      return
    }
    const expected = current().settings_id
    const dialog = $('#dialog')
    dialog.innerHTML = `<form id="credential"><h2>${services[name]} key</h2><p class="hint">Use a separate key for each service. Your existing key stays hidden.</p>${name === 'compatible' ? '<p class="hint">For ' + safe(current().prefs.compatible_url) + '</p>' : ''}<input type="password" required autocomplete="off" maxlength="2048" placeholder="Paste key" aria-label="New API key"><div class="button-row"><button class="quiet danger" type="button" id="remove-key">Remove saved key</button><button type="button" class="soft push" id="cancel-key">Cancel</button><button class="primary">Save key</button></div></form>`
    const update = (value) =>
      protect(null, async () => {
        $('#credential input').value = ''
        dialog.close()
        await send('key', { name, value, expected })
        await refresh()
        notify(value ? 'Key saved' : 'Saved override removed')
      })
    $('#credential').onsubmit = (e) => {
      e.preventDefault()
      update($('#credential input').value.trim())
    }
    $('#remove-key').onclick = () => update('')
    $('#cancel-key').onclick = () => dialog.close()
    dialog.onclose = () => dialog.replaceChildren()
    dialog.showModal()
  }
  function changed() {
    dirty = true
    change()
    $('#discard-settings').hidden = false
    $('#save-hint').textContent = 'Unsaved changes'
  }
  $('#preferences').oninput = (e) => {
    if (e.target.closest('#client-access')) return
    provider.input(e.target)
    changed()
  }
  $('#preferences').onsubmit = (e) => {
    e.preventDefault()
    protect(e.submitter, async () => {
      await commit()
      notify('Settings saved')
    })
  }
  root.onclick = (e) => {
    const el = e.target.closest('button')
    if (!el) return
    const { panel: name, login, key, permission, action } = el.dataset
    if (name) return panel(name)
    if (action === 'licenses')
      return protect(el, async () => {
        const { files } = await import('ui:licenses')
        const dialog = $('#dialog')
        if (dialog.open || !el.isConnected || root.hidden) return
        dialog.innerHTML = `<form method="dialog"><div class="panel-head"><h2>Interface licenses</h2><button class="soft" autofocus>Done</button></div><div class="license-list">${files.map((file) => `<details><summary>${safe(file.name)} <small>${safe(file.version)}</small></summary><pre>${safe(file.terms)}</pre></details>`).join('')}</div></form>`
        dialog.onclose = () => dialog.replaceChildren()
        dialog.showModal()
      })
    if (action === 'browse-voices') return protect(el, library.show)
    if (
      login ||
      el.matches('[data-auth],[data-use],[data-guide],[data-preset],[data-add-account]') ||
      ['models', 'probe'].includes(action)
    ) {
      e.preventDefault()
      return protect(el, () => provider.action(el))
    }
    if (key) return editKey(key)
    if (!login && !permission && !action) return
    e.preventDefault()
    protect(el, async () => {
      if (action === 'discard') {
        render(current(), true)
        provider.update(true)
        await probe()
        notify('Saved settings restored')
      }
      if (action === 'reveal-app' && e.isTrusted) await send('reveal_app')
      if (permission) await send('permission', { kind: permission })
      if (action === 'refresh') {
        await send('reload_keys', { expected: current().settings_id })
        await refresh()
        await probe()
        notify('Connection status updated')
      }
      if (action === 'setup-agent' || action === 'verify-agent') {
        if (action === 'setup-agent') {
          await commit()
          await send('agent_setup')
          await refresh()
          render(current(), true)
        }
        const check = await send('agent_verify', { agent_id: $('#agent_id').value.trim() })
        if (
          !check.duplex ||
          !check.live ||
          !check.private ||
          check.recording !== false ||
          !check.clients ||
          check.tools !== 6
        )
          throw Error('Check agent privacy, recording, tools and live status before starting.')
        notify('Private agent ready · Six tools · Recording off')
      }
      if (['link', 'config', 'reveal'].includes(action)) return bridge.action(action)
      if (action === 'quit') await send('quit')
    })
  }
  return { render, probe, panel, stopPreview: library.stop, dirty: () => dirty }
}

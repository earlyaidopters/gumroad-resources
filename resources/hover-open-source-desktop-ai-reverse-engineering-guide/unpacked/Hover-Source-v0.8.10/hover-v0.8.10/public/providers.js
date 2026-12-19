import { $, all, icon, option, select, sw, providers, codexPresets, voices, fireIcon } from './layout.js'

const protocols = {
  chat: 'Chat Completions',
  responses: 'OpenAI Responses',
  messages: 'Anthropic Messages',
  ollama: 'Ollama native',
}
const providerNames = { codex: 'ChatGPT', claude: 'Claude', gws: 'Google' }
const descriptions = {
  gemini: 'Google AI credits · Shares a key with Decision 2 and Gemini Live.',
  carbon: 'Google AI credits · Shares a key with Decision 2 and Gemini Live.',
  codex: 'Uses your ChatGPT subscription through Codex CLI.',
  claude: 'Uses your selected account through Claude Code.',
  openai: 'Uses the Responses API with storage disabled.',
  anthropic: 'Uses the Messages API with your Anthropic key.',
  local: 'Use Ollama, LM Studio or another model server on this computer.',
  compatible: 'This HTTPS endpoint receives your requests. Its key is tied to the saved API base.',
}
const accounts = ['codex', 'claude']
const statusLabels = {
  signed_out: 'Sign in to connect',
  subscription: 'Signed in',
  token: 'OAuth token detected',
  missing: 'CLI not installed',
  api_key: 'CLI uses API billing',
  other: 'Different authentication method',
  unavailable: 'Could not verify sign-in',
}
const model = (name, hint) =>
  `<label class="model-field">Model ID<input id="${name}_model" spellcheck="false" autocomplete="off" maxlength="180" placeholder="${hint}"></label>`
function endpoint(name) {
  const local = name === 'local'
  return `<div id="${name === 'local' ? 'local' : 'remote'}-setup" class="server-setup" data-config="${name}" hidden>
    <div class="field-grid"><label>${local ? 'Loopback API address' : 'HTTPS API address'}<input id="${name}_url" spellcheck="false" autocomplete="off" maxlength="1024"></label>
    <label>Protocol${select(name + '_protocol', protocols, 'API protocol')}</label></div>
    <div class="field-grid">${model(name, 'Enter a model ID')}<div class="server-actions">${local ? `<button type="button" class="quiet" data-preset="ollama">Ollama</button><button type="button" class="quiet" data-preset="studio">LM Studio</button>` : `<button type="button" class="quiet" data-preset="router">OpenRouter</button><button type="button" class="quiet" data-panel="keys" data-jump>API keys</button>`}</div></div>
    ${sw(name + '_json', 'Request JSON mode', 'Turn off for servers that only accept plain prompts. Actions still require valid JSON.')}
  </div>`
}
// Distinct local linework lets people recognize their account without loading a remote image.
function emblem(name) {
  const petal = name === 'codex'
  const ink = petal ? '#a4dfce' : '#f3b594'
  const amount = petal ? 8 : 16
  const shape = petal
    ? '<ellipse cx="0" cy="-5.2" rx="5.2" ry="10.1" stroke-width="1.08"/>'
    : '<path d="M-.95 -3.1L-1.55 -14Q0 -17 1.4 -14L.92 -3.1Z" stroke="none" fill="currentColor"/>'
  return `<svg aria-hidden="true" class="account-symbol" viewBox="-19 -19 38 38" color="${ink}" fill="none" stroke="currentColor">${Array.from({ length: amount }, (_, i) => `<g transform="rotate(${(360 * i) / amount})">${shape}</g>`).join('')}</svg>`
}
function account(name) {
  const title = providerNames[name]
  return `<div class="account" data-account="${name}">
    <div class="account-name">${emblem(name)}<strong>${title} <span>${name === 'codex' ? 'Codex CLI' : 'CLI'}</span></strong><small id="${name}-auth" role="status">Checking local sign-in</small></div>
    <div class="account-controls">
      ${select(name + '_profile', { '': 'CLI default' }, title + ' account')}
      <button class="icon-button" data-add-account="${name}" title="Add ${title} account" aria-label="Add ${title} account" type="button">${icon('plus')}</button>
      <button class="soft" type="button" data-login="${name}">Sign in with ${title} ${icon('arrow-square-out')}</button>
      <button class="soft" type="button" data-guide="${name}" hidden>Install CLI ${icon('arrow-square-out')}</button>
      <button class="soft" type="button" data-use="${name}" hidden>Use ${title}</button>
    </div>
  </div>`
}
export const pendingLogin =
  () => `<section class="group login-stage" id="login-stage" hidden aria-live="polite">
    <div class="button-row"><strong id="login-title"></strong><button type="button" class="soft push" data-auth="reopen" hidden>Reopen browser ${icon('arrow-square-out')}</button><button type="button" class="soft" data-auth="cancel">Cancel sign-in</button></div>
    <p class="hint">Finish in your browser. The provider CLI keeps your sign-in on this computer.</p>
    <details id="one-time" hidden><summary>Browser gave you a one-time code?</summary>
      <div class="button-row"><input type="password" spellcheck="false" id="sign-in-code" aria-label="One-time sign-in code" autocomplete="off" placeholder="Paste code" maxlength="4096"><button type="button" class="soft" data-auth="code">Continue</button></div>
    </details>
  </section>`
export const providerForm = () => `<div class="group planner-settings">
  <div class="panel-head"><h2>Execution model</h2><span class="plan-kind" id="planner-billing"></span></div>
  <p class="hint">Runs multi-step tasks and answers questions. Simple commands run directly. Web research uses Firecrawl. Grok searches run in your browser.</p>
  <div class="button-row planner-controls"><div class="plan-choice"><span id="plan-symbol"></span>${select('planner', providers, 'Select an execution model')}</div>
    <button type="button" data-action="probe" class="soft" title="Test connection" aria-label="Test connection">${icon('pulse')} Test</button>
  </div>
  <div class="planner-info"><p class="hint" id="planner-hint"></p><button class="quiet" type="button" data-panel="keys" data-jump id="planner-key">API keys ${icon('arrow-right')}</button></div>
  <div class="test-report" id="probe-result" role="status" hidden></div>
  <div class="planner-model">
  ${endpoint('local') + endpoint('compatible')}
  <div class="model-config" data-config="codex" hidden>
    <label>Codex model and speed${select('codex_preset', codexPresets, 'Codex model and speed')}</label>
    ${model('codex', 'CLI default')}
    <p class="hint" id="speed-hint" hidden>Fast and Ultrafast use more of your ChatGPT allowance. Availability depends on the signed-in account.</p>
  </div>
  ${['claude', 'openai', 'anthropic'].map((name) => `<div class="model-config" data-config="${name}" hidden>${model(name, accounts.includes(name) ? 'CLI default' : 'Enter model ID')}</div>`).join('')}
  <button type="button" data-action="models" class="quiet" hidden>${icon('list')} List models</button>
  </div>
  <div id="model-list" hidden><label>Available models${select('discovered-models', {}, 'Available models')}</label></div>
  <div class="connection-path" role="group" aria-label="Services for this configuration">
    <span>${icon('crosshair')}<span id="target-info"></span></span>
    <button type="button" class="quiet" data-panel="voice" data-jump>${icon('waveform')}<span id="voice-info"></span></button>
    <button type="button" class="quiet" data-panel="keys" data-jump>${fireIcon}<span id="research-info"></span></button>
  </div>
</div>
<div class="group subscriptions">
  <div class="panel-head"><h2>Subscriptions</h2>${icon('fingerprint')}</div>
  <div id="account-rows">${accounts.map(account).join('')}</div>
  <p class="hint account-tip">Add a profile to keep work and personal sign-ins separate.</p>
  <div id="token-source" hidden>${sw('claude_use_token', 'Use Claude OAuth token', 'Use the token in your home configuration instead of the selected CLI profile.')}</div>
  <p id="subscriptions-off" class="hint" hidden>Cloud accounts are paused. Turn off Device only and save to reconnect.</p>
</div>
<div class="group privacy-control">
  <h2>Connection policy</h2>
  ${sw('local_only', 'Device only', 'Use a local model, text input and local memory. Blocks cloud requests from the app. Check that your model server also runs locally.')}
  ${sw('reflex', 'Gemini Decision 2', 'Choose the next action as the task progresses. Uses your Google API key during active tasks.')}
  <div class="field-grid" id="budget-line"><label>Daily Decision budget in USD<input id="budget" type="number" step="0.001" min="0" max="10000"></label><p class="hint">Estimated at $0.10 per million input tokens. The counter resets at midnight UTC.</p></div>
</div>`

export function providerPanel({ current, send, notify, values, changed, probe, protect }) {
  let waiting = null,
    request = 0,
    lastHealth = null,
    expiry = null
  const writeStatus = (text, tone = 'neutral') => {
    const el = $('#probe-result')
    el.hidden = !text
    el.dataset.tone = tone
    el.textContent = text
  }
  function accountStatus(health) {
    lastHealth = health
    const blocked = health?.offline || $('#local_only').checked || current()?.prefs.local_only
    $('#account-rows').hidden = !!blocked
    $('#token-source').hidden = !!blocked || !(current()?.claude_token || $('#claude_use_token').checked)
    $('#subscriptions-off').hidden = !blocked
    $('.account-tip').hidden = !!blocked
    for (const name of accounts) {
      const status = health?.accounts?.[name]
      const state = status?.state
      const ready = ['subscription', 'token'].includes(state)
      const token = name === 'claude' && $('#claude_use_token').checked
      const box = $('[data-account="' + name + '"]')
      const value = $('#' + name + '_profile')
      const known = new Set(['', ...(health?.profiles?.[name] || []), value.value])
      const old = value.value
      value.innerHTML = [...known].map((p) => option(p, p || 'CLI default')).join('')
      value.value = old
      value.disabled = token
      box.querySelector('[data-add-account]').disabled = token
      box.dataset.ready = ready ? 'true' : 'false'
      $('#' + name + '-auth').textContent = [
        state ? statusLabels[state] || 'Check sign-in' : 'Checking local sign-in',
        status?.plan,
      ]
        .filter(Boolean)
        .join(' · ')
      box.querySelector('[data-login]').hidden = ready || state === 'missing' || token
      box.querySelector('[data-guide]').hidden = state !== 'missing'
      const use = box.querySelector('[data-use]')
      use.hidden = !ready
      use.textContent = $('#planner').value === name ? 'Selected' : 'Use ' + providerNames[name]
      use.disabled = $('#planner').value === name
    }
  }
  const update = (invalidate = false) => {
    const { prefs, keys } = current() || {}
    if (!prefs) return
    const chosen = $('#planner').value
    const family = { openai: 'codex', anthropic: 'claude', carbon: 'gemini' }[chosen] || chosen
    $('#plan-symbol').innerHTML = accounts.includes(family)
      ? emblem(family)
      : icon({ gemini: 'compass', local: 'monitor', compatible: 'plugs-connected' }[family] || 'stack-simple')
    $('.planner-settings').dataset.family = family
    for (const node of all('[data-config]')) node.hidden = node.dataset.config !== chosen
    const locked = $('#local_only').checked
    for (const id of ['planner', 'reflex', 'embedding', 'allow-workspace', 'voice'])
      $('#' + id).disabled = locked
    const target = $('#reflex').checked && keys.google
    $('#target-info').textContent = target ? 'Decision 2' : 'Model targeting'
    $('#voice-info').textContent = voices[$('#voice').value]
    $('#research-info').textContent = locked ? 'Cloud off' : keys.firecrawl ? 'Firecrawl' : 'Connect research'
    $('#budget-line').hidden = !$('#reflex').checked
    $('#planner-hint').textContent = descriptions[chosen]
    $('#planner-billing').textContent = accounts.includes(chosen)
      ? 'CLI account'
      : chosen === 'local'
        ? 'Loopback'
        : chosen === 'compatible'
          ? 'Custom endpoint'
          : 'API billing'
    $('#planner-key').hidden = !['gemini', 'carbon', 'openai', 'anthropic'].includes(chosen)
    const fast = chosen === 'codex' && $('#codex_preset').value !== 'standard'
    $('#codex_model').closest('label').hidden = fast
    $('#speed-hint').hidden = !fast
    $('[data-action="models"]').hidden =
      fast || !['local', 'compatible', 'openai', 'anthropic', 'codex'].includes(chosen)
    for (const name of ['local', 'compatible'])
      $('#' + name + '_json').closest('label').hidden = $('#' + name + '_protocol').value === 'messages'
    if (invalidate) {
      request++
      $('#model-list').hidden = true
      writeStatus('')
    }
    accountStatus(lastHealth)
  }
  async function check(list) {
    const draft = values()
    const req = ++request
    const name = providers[draft.vessel]
    writeStatus(list ? 'Looking up models…' : 'Waiting for ' + name + '…')
    try {
      const data = await send(list ? 'list_models' : 'test_provider', { draft })
      if (req !== request) return
      if (list) {
        const options = data.models || []
        $('#discovered-models').innerHTML =
          option('', 'Choose a model') + options.map((v) => option(v, v)).join('')
        $('#model-list').hidden = false
        $('#discovered-models').focus()
        writeStatus(options.length + ' available · Choose a model below.', 'good')
      } else {
        writeStatus(name + ' replied in ' + Number(data.ms).toLocaleString() + ' ms.', 'good')
      }
    } catch (e) {
      if (req === request) writeStatus(String(e), 'bad')
    }
  }
  function addProfile(name) {
    const d = $('#dialog')
    d.innerHTML = `<form id="profile-form"><h2>Add ${providerNames[name]} account</h2><p class="hint">Choose a label for this sign-in. Your default CLI stays separate. Use up to 24 lowercase letters, numbers, hyphens or underscores.</p>
      <label>Profile label<input id="profile-slug" maxlength="24" autocomplete="off" placeholder="work" required pattern="[a-z0-9_\\-]{1,24}"></label>
      <div class="button-row"><button type="button" class="quiet push" id="cancel-profile">Cancel</button><button class="primary">Add profile</button></div></form>`
    $('#cancel-profile').onclick = () => d.close()
    $('#profile-form').onsubmit = (e) => {
      e.preventDefault()
      const nameField = $('#profile-slug')
      const slug = nameField.value.trim()
      if (!/^[a-z0-9_-]{1,24}$/.test(slug)) return
      const target = $('#' + name + '_profile')
      if (!Array.from(target.options).some((o) => o.value === slug))
        target.insertAdjacentHTML('beforeend', option(slug, slug))
      target.value = slug
      d.close()
      target.dispatchEvent(new Event('input', { bubbles: true }))
    }
    d.onclose = () => d.replaceChildren()
    d.showModal()
    $('#profile-slug').focus()
  }
  function showLogin(pending) {
    waiting = pending
    $('#login-stage').hidden = !pending
    $('#preferences').inert = !!pending
    $('[data-action="refresh"]').disabled = !!pending
    if (!pending) {
      $('#sign-in-code').value = ''
      $('#one-time').open = false
      clearTimeout(expiry)
      return
    }
    $('#login-title').textContent = 'Continue with ' + providerNames[pending.name]
    $('#one-time').hidden = pending.name !== 'claude'
    $('[data-auth="reopen"]').hidden = !pending.can_reopen
    $('#scroll').scrollTop = 0
  }
  async function pollLogin(id, resumed) {
    if (waiting?.id !== id) return
    let v
    try {
      v = await send('login_state')
    } catch {
      v = null
    }
    if (waiting?.id !== id) return
    if (v?.id === id) {
      $('[data-auth="reopen"]').hidden = !v.can_reopen
      expiry = setTimeout(() => pollLogin(id, resumed), 950)
    } else if (resumed) {
      showLogin(null)
      await probe()
    }
  }
  async function start(name) {
    if (waiting) return
    $('#notice').hidden = true
    const id = crypto.randomUUID()
    showLogin({ id, name })
    expiry = setTimeout(() => pollLogin(id, false), 650)
    try {
      await send('login', { id, name, draft: values() })
      notify(providerNames[name] + ' sign-in verified')
    } finally {
      showLogin(null)
      await probe()
    }
  }
  function health(v) {
    accountStatus(v)
    if (v?.login && !waiting) {
      showLogin(v.login)
      pollLogin(v.login.id, true)
    }
  }
  async function action(el) {
    const { auth, login, preset, guide, use, addAccount, action } = el.dataset
    if (action === 'probe' || action === 'models') return check(action === 'models')
    if (guide) return send('setup_guide', { name: guide })
    if (login) return start(login)
    if (auth && waiting) {
      const code = $('#sign-in-code').value.trim()
      $('#sign-in-code').value = ''
      await send('login_control', { id: waiting.id, action: auth, ...(auth === 'code' ? { code } : {}) })
      if (auth === 'code') $('#one-time').open = false
      return
    }
    if (addAccount) return addProfile(addAccount)
    if (use) {
      $('#planner').value = use
      changed()
      $('#scroll').scrollTop = 0
    }
    if (preset) {
      const target = preset === 'router' ? 'compatible' : 'local'
      const [url, protocol] = {
        ollama: ['http://127.0.0.1:11434', 'ollama'],
        studio: ['http://127.0.0.1:1234/v1', 'chat'],
        router: ['https://openrouter.ai/api/v1', 'chat'],
      }[preset]
      $('#' + target + '_url').value = url
      $('#' + target + '_protocol').value = protocol
      changed()
    }
  }
  function input(el) {
    if (el.id === 'local_only' && el.checked) {
      $('#planner').value = 'local'
      $('#voice').value = 'text'
      for (const k of ['reflex', 'embedding', 'allow-workspace']) $('#' + k).checked = false
    }
    if (el.id === 'discovered-models' && el.value) {
      $('#' + $('#planner').value + '_model').value = el.value
    }
    if (['claude_profile', 'codex_profile', 'claude_use_token', 'local_only'].includes(el.id)) {
      lastHealth = null
      queueMicrotask(() => protect(null, probe))
    }
  }
  return { health, update, input, action }
}

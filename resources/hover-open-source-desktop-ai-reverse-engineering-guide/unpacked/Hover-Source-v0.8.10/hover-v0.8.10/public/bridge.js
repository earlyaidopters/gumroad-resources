import { $, select, icon, sw } from './layout.js'
import { clientConfig } from './client-config.js'

export const bridgeForm = () => `<div class="group" id="client-access">
  <div class="panel-head"><h2>Local bridge</h2><span class="hint" id="bridge-status" role="status">Off</span></div>
  <p class="hint">Connect trusted local MCP clients and Browser Guard for this session. Clients can check status and stop work. Change access while the bridge is off.</p>
  ${sw('client-desktop', 'Desktop requests', 'In Safety mode, you approve each client input. Clients cannot approve actions or read saved memories.')}
  ${sw('client-research', 'Public web research', 'Allow Firecrawl queries of up to five pages each. Uses your credits and returns public results to the client.')}
  <div class="button-row"><button type="button" class="soft" data-action="link" id="bridge-button">Start bridge</button><button type="button" class="quiet" data-action="config">${icon('plugs-connected')} Connect an MCP client</button></div>
  <div id="pairing" hidden><label>Browser Guard pairing code<input id="pair" type="password" readonly autocomplete="off"></label><button type="button" class="quiet" data-action="reveal">Show code</button></div>
  <p class="hint" id="guard-hint" hidden>Pair Browser Guard on the tab you want to inspect. It can report hidden instructions and stop work.</p>
</div>`
export function bridgePanel({ send, current, notify, protect }) {
  let active = false,
    revision = 0
  $('#client-desktop').checked = true
  function state(data) {
    if (data.access) {
      $('#client-desktop').checked = data.access.desktop
      $('#client-research').checked = data.access.research
    }
    active = !!data.active
    const noWeb = !!current().prefs.local_only || !current().keys.firecrawl
    $('#bridge-button').textContent = active ? 'Stop bridge' : 'Start bridge'
    $('#bridge-status').textContent = active ? 'Listening on 127.0.0.1 · ' + data.port : 'Off'
    $('#bridge-status').classList.toggle('active', active)
    $('#client-desktop').disabled = active
    $('#client-research').disabled = active || noWeb
    if (!active && noWeb) $('#client-research').checked = false
    $('#pairing').hidden = $('#guard-hint').hidden = !active
    $('#pair').value = data.pair || ''
    conceal()
  }
  function conceal() {
    $('#pair').type = 'password'
    $('[data-action="reveal"]').textContent = 'Show code'
  }
  async function sync(toggle = false) {
    const version = ++revision
    const settings = toggle
      ? {
          enabled: !active,
          access: { desktop: $('#client-desktop').checked, research: $('#client-research').checked },
        }
      : {}
    const status = await send('bridge', settings)
    if (version === revision) state(status)
  }
  async function config() {
    const launch = await send('client_command')
    const dialog = $('#dialog')
    dialog.innerHTML = `<form id="client-config"><div class="panel-head"><h2>Connect an MCP client</h2><button type="button" class="quiet" id="close-config">Done</button></div>
      <p class="hint">Start the local bridge and add this entry in your client. Restart the client after changing access. Keep the app in its final location.</p>
      <label>Format${select('format-choice', { desktop: 'Desktop client JSON', toml: 'Codex TOML', editor: 'VS Code JSON', antigravity: 'Antigravity CLI command', command: 'Executable path' }, 'Client format')}</label>
      <label>Local configuration<textarea id="config-text" rows="8" readonly autocomplete="off" spellcheck="false"></textarea></label>
      <div class="button-row"><span class="hint" id="config-note">No credentials included.</span><button type="button" id="copy-config" class="soft push">${icon('copy')} Copy</button></div>
    </form>`
    const area = $('#config-text')
    const refresh = () => {
      const style = $('#format-choice').value
      area.value = clientConfig(style, launch)
      $('#config-note').textContent =
        style === 'command' ? 'Use mcp as the only argument.' : 'No credentials included.'
    }
    $('#format-choice').onchange = refresh
    $('#close-config').onclick = () => dialog.close()
    $('#copy-config').onclick = (e) =>
      protect(e.currentTarget, async () => {
        area.focus()
        area.select()
        let success = false
        try {
          await navigator.clipboard.writeText(area.value)
          success = true
        } catch {
          try {
            success = document.execCommand('copy')
          } catch {}
        }
        $('#config-note').textContent = success
          ? 'Copied to the clipboard.'
          : 'Selected. Use your system copy shortcut.'
      })
    dialog.onclose = () => dialog.replaceChildren()
    refresh()
    dialog.showModal()
  }
  async function action(kind) {
    if (kind === 'link') {
      await sync(true)
      notify(active ? 'Local bridge started' : 'Local bridge closed')
    }
    if (kind === 'config') await config()
    if (kind === 'reveal') {
      if ($('#pair').type === 'text') conceal()
      else {
        $('#pair').type = 'text'
        $('[data-action="reveal"]').textContent = 'Hide code'
      }
    }
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) conceal()
  })
  window.addEventListener('blur', conceal)
  return { sync, action, conceal }
}

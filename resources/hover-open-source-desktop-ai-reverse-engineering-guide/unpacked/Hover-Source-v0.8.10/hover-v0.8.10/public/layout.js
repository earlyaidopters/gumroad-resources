export const $ = (s) => document.querySelector(s)
export const all = (s) => [...document.querySelectorAll(s)]
export const safe = (v) =>
  String(v ?? '')
    .replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])
    .replace(/[\u2013\u2014]/g, '-')
export const icon = (name, cls = '') =>
  `<svg class="ico ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`
export const button = (id, name, title, cls = '') =>
  `<button type="${id === 'go' ? 'submit' : 'button'}" class="icon-button ${cls}"  data-action="${id}" title="${safe(title)}" aria-label="${safe(title)}">${icon(name)}</button>`
export const option = (k, v) => `<option value="${safe(k)}">${safe(v)}</option>`
export const select = (id, values, title, cls = '') =>
  `<span class="choice ${cls}"><select id="${id}" aria-label="${safe(title)}">${Object.entries(values)
    .map(([k, v]) => option(k, v))
    .join('')}</select>${icon('caret-down')}</span>`
export const sw = (key, title, desc) =>
  `<label class="switch-row"><span><strong>${title}</strong><small>${desc}</small></span><input type="checkbox" id="${key}" role="switch"><span class="switch"></span></label>`
export const providers = {
  gemini: 'Gemini 4 Neon · API',
  carbon: 'Gemini 4 Carbon · API',
  codex: 'Codex · ChatGPT',
  claude: 'Claude · Subscription',
  anthropic: 'Anthropic API',
  openai: 'OpenAI API',
  local: 'Local model',
  compatible: 'Compatible API',
}
export const codexPresets = {
  standard: 'Standard · CLI or custom model',
  astra_fast: 'Astra 6.3 · Fast',
  sol_ultrafast: 'Sol 6.2 · Ultrafast',
}
const executors = {
  ...providers,
  astra_fast: codexPresets.astra_fast,
  sol_ultrafast: codexPresets.sol_ultrafast,
}
export const executionChoice = (prefs) =>
  prefs.vessel === 'codex' && prefs.codex_preset && prefs.codex_preset !== 'standard'
    ? prefs.codex_preset
    : prefs.vessel
export const executionPrefs = (value) =>
  ['astra_fast', 'sol_ultrafast', 'codex'].includes(value)
    ? { vessel: 'codex', codex_preset: value === 'codex' ? 'standard' : value }
    : { vessel: value }
export const voices = {
  fish: 'Fish Audio · Live 3',
  fish_realtime: 'Fish Audio · Realtime',
  gemini: 'Gemini Live 1',
  duplex: 'Gemini Live Duplex 1',
  gemini4: 'Gemini 4 Live',
  text: 'Text only',
}
export const googleVoice = (service) => ['gemini', 'duplex', 'gemini4'].includes(service)
export const modes = { drive: 'Safety', yolo: 'YOLO' }
// Preserve historical activity and saved preview-only profiles without
// silently turning a non-driving session into one that controls input.
export const modeName = (mode) =>
  modes[mode] || { dry_run: 'Preview', guide: 'Preview', background: 'Read only' }[mode] || 'Choose'
export const clockNames = {
  capture: 'Capture',
  ax_scan: 'Accessibility',
  decision: 'Decision',
  safety: 'Safety',
  dispatch: 'Dispatch',
  feedback: 'Feedback',
}
export const tabs = {
  session: ['waveform', 'Session'],
  voice: ['microphone', 'Voice'],
  research: ['globe-hemisphere-west', 'Research'],
  studio: ['image-square', 'Studio'],
  memory: ['stack', 'Memory'],
  workspace: ['briefcase', 'Workspace'],
  code: ['code', 'Code'],
  connections: ['plugs', 'Connections'],
}

const mark = `<img class="brand" src="./brand.svg" alt="">`
const modeHint = {
  drive: 'Ask before sensitive actions',
  yolo: 'Run without asking, including purchases and edits',
}
const mode = `<div class="modes" role="group" aria-label="Control mode">${Object.entries(modes)
  .map(
    ([k, v]) =>
      `<button type="button" data-mode="${k}" title="${modeHint[k]}" aria-pressed="${k === 'drive'}">${v}</button>`,
  )
  .join('')}</div>`
const stop = `<button hidden type="button" class="stop" data-action="stop" title="Stop immediately. Press Escape twice." aria-label="Stop Esc ×2">${icon('stop-circle')}Stop <kbd>Esc ×2</kbd></button>`
const mic = button('mic', 'microphone', 'Start voice', 'mic')
const mute = `<button type="button" class="icon-button mute" data-action="mute" aria-label="Mute microphone" title="Mute microphone" hidden>${icon('microphone')}</button>`
const status = `<span class="led" aria-hidden="true"></span><span class="status" role="status">Ready</span>`
const voiceTime = `<span role="timer" class="call-time" hidden aria-label="Call duration"></span>`
const wave = `<canvas class="wave" aria-hidden="true"></canvas>`
const voiceMenu = `<button type="button" class="voice-menu" data-action="choose-voice" aria-haspopup="dialog" title="Change voice"><span class="voice-label">Text only</span>${icon('caret-down')}</button>`
const clocks = `<div class="clock-board">${Object.entries(clockNames)
  .map(
    ([k, v]) =>
      `<div class="clock" data-clock="${k}"><div class="clock-meta"><span>${v}</span><b>···</b></div><div class="rail"><i></i></div></div>`,
  )
  .join('')}</div>`
const illustration = { database: 'sphere', stack: 'notes', 'lock-key': 'plane', 'image-square': 'hills' }
const empty = (symbol, title, body) => {
  const art = illustration[symbol]
  return `<div class="empty">${art ? `<img src="./${art}.svg" loading="lazy" alt="" class="sketch">` : icon(symbol)}<b>${title}</b><p>${body}</p></div>`
}
const field = (prompt) =>
  `<input id="goal" spellcheck="false" autocorrect="off" autocapitalize="off" autocomplete="off" maxlength="4000" aria-label="Command" placeholder="${prompt}" required>`
const widgetField = `<textarea id="goal" rows="1" spellcheck="false" autocorrect="off" autocapitalize="off" autocomplete="off" maxlength="4000" aria-label="Command" placeholder="Ask anything" required></textarea>`
const resume = `<button type="button" data-action="resume" class="resume" hidden>Resume</button>`
const chatModel = `<button class="chat-model" data-action="codex-model" type="button" aria-haspopup="dialog" hidden><span>Codex</span>${icon('caret-down')}</button>`
const chatToolbar = `<div class="chat-toolbar">
  <button type="button" class="new-chat" data-action="new-chat">${icon('plus')}<span>New chat</span></button>
  ${select('chat-picker', { '': 'Current chat' }, 'Chat history')}
  ${button('clear-chat', 'trash', 'Clear this chat', 'clear-chat')}
</div>`
// The same small mark opens the conversation at rest and the controls during a call.
const iris = `<span class="iris" aria-hidden="true"><i></i><i></i><i></i><svg viewBox="0 0 24 24"><path d="M5.3 3.4 20 9.6a1.7 1.7 0 0 1 .1 3.1l-5.4 2.1-2.2 5.4a1.7 1.7 0 0 1-3.1-.1L3.2 5.4a1.6 1.6 0 0 1 2.1-2Z"/></svg></span>`
export function widget() {
  return `<div class="instrument bar">
  <h1 class="screen-reader">Floating controls</h1>
  <form id="composer" class="composer">
    <button type="button" class="bar-only cursor-button" data-grab data-action="fold" title="Drag to move · Click to collapse" aria-label="Collapse to cursor">${iris}</button>
    ${widgetField}
    ${button('history', 'chat-circle-text', 'Open conversation', 'bar-only bar-history')}
    <button class="bar-only quick-model" type="button" data-action="model-controls"><span>Model</span><small></small></button>
    <button class="bar-only quick-mode" type="button" data-action="controls" title="Change mode, model or voice"><span>Safety</span>${icon('caret-down')}</button>
    ${mic}${button('go', 'arrow-up', 'Run task', 'go')}</form>
  <button class="rest-entry" type="button" data-grab data-action="compose" aria-label="Control computer" title="Type a command or drag to move">Control computer</button>
  <button class="rest-mic" type="button" data-action="rest-mic" aria-label="Talk now">${icon('microphone')}</button>
  <button class="rest-fold" type="button" data-action="fold-rest" aria-label="Minimize to cursor">${icon('x')}</button>
  <div class="welcome-line" hidden>
    <div><b>How should Hover act?</b><p>Safety asks before sensitive actions. YOLO shares window labels with your model and skips approval, even for purchases.</p></div>
    <div><button type="button" data-action="start-yolo">Use YOLO</button><button type="button" data-action="keep-drive">Use Safety</button></div>
  </div>
  <div id="widget-banner" class="widget-banner" hidden></div>
  <div id="widget-drawer" class="widget-drawer" hidden>
    ${chatToolbar}
    <div id="widget-feed" class="widget-feed" role="log" aria-live="polite" aria-label="Conversation and actions" tabindex="0"></div>
  </div>
  <div class="widget-options">
    ${mode}
    <div class="model-line">
      <div><small>Execution model</small>${select('widget-planner', executors, 'Execution model')}</div>
      <div><small>Voice</small>${select('widget-voice', voices, 'Voice service')}</div>
    </div>
    <div class="width-setting"><label for="bar-width">Bar width</label><input id="bar-width" type="range" min="316" max="640" step="4" value="424"><output for="bar-width">424</output><button type="button" data-action="reset-place">Reset position &amp; size</button></div>
  </div>
  <button type="button" class="task-mark" data-grab data-action="task-controls" title="Show controls" aria-label="Show controls">${iris}<img class="live-fire" alt="" src="./firecrawl.png"></button>
  <div class="widget-strip lower">
    <span class="handle panel-only" data-grab title="Drag to move">${icon('dots-six-vertical')}</span>
    <button class="panel-only console-link" data-action="console" title="Open console" aria-label="Open console">${icon('squares-four')}<span>Console</span></button>
    <div class="mini-status"><span class="live-service" hidden></span>${status}${voiceTime}<button class="summary-open" data-grab type="button" data-action="show-conversation" aria-label="Show conversation"></button></div>
    ${chatModel}
    ${wave}<div class="compact-timing" hidden></div><button class="latency panel-only" type="button" title="View timing for this step" disabled><span>Ready</span><span class="segments" hidden></span></button>
    ${mute + button('toggle-feed', 'chat-circle-text', 'Toggle conversation and actions', 'panel-only feed-toggle') + button('desktop-access', 'monitor', 'Desktop setup', 'panel-only widget-access') + button('connections', 'plugs-connected', 'Connections', 'panel-only widget-connections') + button('minimize', 'caret-down', 'Minimize controls', 'panel-only') + button('hide', 'x', 'Hide controls', 'panel-only')}
    ${resume}${stop}
    ${button('mic', 'phone-disconnect', 'End voice session', 'mini-only mini-end')}
    ${button('compose', 'plus', 'New request', 'mini-only new-request')}
  </div>
  <div id="notice" role="status" hidden></div>
  <dialog id="dialog"></dialog>
</div>`
}
export function overlay() {
  return `<h1 class="screen-reader">Current target</h1><div class="reticle"><i></i><i></i><i></i><i></i><span></span></div><div class="label" hidden></div>`
}
export function confirm() {
  return `<section class="confirm-card" role="alertdialog" aria-labelledby="action-title" aria-describedby="review-context reason risk-score">
  <div class="review-heading">${icon('shield-warning')} Review action <button data-action="details" type="button" class="details" aria-expanded="false" aria-controls="review-context">Details</button><span class="timer" role="timer"></span></div>
  <h1 id="action-title">Waiting for a target</h1>
  <div id="review-context" role="region" aria-label="Action details"></div>
  <div class="risk"><span id="reason">Check the request before continuing.</span><b id="risk-score"></b></div>
  <div class="review-actions"><button data-action="cancel" class="soft" disabled>Cancel</button><button data-action="approve" class="primary" disabled>Approve once ${icon('arrow-right')}</button></div>
</section>`
}
export const fireIcon = '<img class="fire-icon" src="./firecrawl.png" alt="">'
const times = (n) => (n === 1 ? 'once' : n + ' times')
// Which models actually answered this request, from the backend's own record.
export const modelUse = (trace) => {
  if (!trace || typeof trace !== 'object') return ''
  const decision = trace.decision_calls
    ? `Decision 2 asked ${times(trace.decision_calls)}, ${Math.round(trace.decision_ms || 0)} ms`
    : 'Decision 2 not asked'
  const main = trace.executor_calls ? `main model asked ${times(trace.executor_calls)}` : 'main model not asked'
  return decision + ' · ' + main
}
const modelUseDetail = (trace) =>
  [...(trace?.skipped || []).map((s) => 'Skipped ' + s), ...(trace?.fallbacks || []).map((s) => 'Fell back, ' + s), ...(trace?.blocked || []).map((s) => 'Refused, ' + s)]
    .slice(0, 6)
    .join('. ')
export const routeNote = (via, trace) => {
  const use = modelUse(trace)
  const detail = use ? modelUseDetail(trace) : ''
  return `<small class="route-note"${detail ? ` title="${safe(detail)}"` : ''}>${via.startsWith('Firecrawl') ? fireIcon : ''}${safe(via)}${use ? `<span class="model-use"> · ${safe(use)}</span>` : ''}</small>`
}
const nav = (id) =>
  `<button data-tab="${id}">${id === 'research' ? fireIcon : icon(tabs[id][0])}<span>${tabs[id][1]}</span></button>`
const header = (label, hint, extra = '') =>
  `<header class="section-head"><div><h1>${label}</h1><p>${hint}</p></div>${extra}</header>`

const setup = `<section class="intro" id="setup" hidden>
    <div class="intro-head"><h2>Quick setup</h2><button class="quiet" data-tab="connections">Choose a model ${icon('arrow-right')}</button><button data-action="skip" class="quiet">Skip for now</button></div>
    <div class="intro-row">${icon('monitor')}<div><strong>Control this computer</strong><p id="access-hint"></p></div><div class="button-row" id="access-steps"></div></div>
    <div class="intro-row">${icon('lightning')}<div><strong>Run without asking</strong><p>Run typed and voice actions without asking, including purchases. Share active window labels with your model.</p></div><button class="primary" data-action="start-yolo">Use YOLO</button></div>
</section>`
const starters = `<div class="starters">
  <h2>Try a task</h2>
  <button data-starter="Go on YouTube and search for AI agents"><span>${icon('cursor-click')}</span><b>Control your browser or apps</b><small>Desktop</small>${icon('arrow-up-left')}</button>
  <button data-starter="Create a Nano Banana image of an obsidian minimalist desk at golden hour"><span>${icon('image-square')}</span><b>Create a Nano Banana image in Studio</b><small>Studio</small>${icon('arrow-up-left')}</button>
  <button data-starter="label Hello"><span>${icon('lightning')}</span><b>Show a label on my screen</b><small>Works offline</small>${icon('arrow-up-left')}</button>
  <button data-starter="research"><span>${icon('globe-hemisphere-west')}</span><b>Turn a web page into a table</b><small>Research</small>${icon('arrow-right')}</button>
  <button data-starter="memory"><span>${icon('notebook')}</span><b>Save a note for later</b><small>Memory</small>${icon('arrow-right')}</button>
</div>`
function session() {
  return `<section class="page" id="session" aria-label="Current session">
  <div class="voice-stage">
    <div class="welcome">
      <div class="state">${status}${voiceTime}</div>
      <h1 id="session-name">Welcome.</h1>
      <h1 class="voice-room-title">Voice <em>session</em></h1>
      <button type="button" class="voice-screen-link screen-link" data-tab="connections" data-destination="permissions">${icon('monitor')}<span></span></button>
      <div id="mode-hint">I’ll ask before sensitive actions.</div>
    </div>
    <div class="sound">${wave}
      <div class="voice-channel voice-input"><span>${icon('microphone')}Mic input</span><canvas class="input-wave" aria-hidden="true"></canvas></div>
      <div class="voice-switch"><div class="talk">${mic}${mute}</div>
        ${voiceMenu}<span class="billing" hidden>Billed even on mute</span></div>
      <div class="voice-channel voice-output"><span>${icon('speaker-high')}Hover output</span><canvas class="output-wave" aria-hidden="true"></canvas></div>
    </div>
  </div>
  <aside class="voice-tools" aria-labelledby="voice-tools-title">
    <header>${icon('wrench')}<h2 id="voice-tools-title">Tool calls</h2><span id="voice-tool-count" hidden></span></header>
    <div id="voice-tool-list" role="log" aria-label="Voice tool calls"></div>
  </aside>
  <div class="session-chat">${chatToolbar}${chatModel}</div>
  <form id="composer" class="composer">
     ${field('What would you like to do?')}
     <div class="command-footer">${mode}<button type="button" data-tab="connections" data-destination="permissions" class="screen-link">${icon('monitor')}<span id="model-state">Screen off</span></button>${resume}</div>
     <button class="go" title="Run task" data-action="go" aria-label="Run task">${icon('arrow-up')}</button>
  </form>
  <div class="inline-answer" id="answer" hidden></div>
  <div id="plan" hidden></div>
  ${setup}
  <div class="desk-grid">
   <div class="primary-column">
    ${starters}
    <div class="timeline" hidden>
      <div class="log-head"><div class="log-tabs"><button class="tab active" data-log="actions">Activity</button><button class="tab" data-log="history">History</button><button class="tab" data-log="speech">Transcript</button></div>
      <span id="voice-receipts" role="status" hidden></span>
      <div class="button-row">${button('details-pane', 'pulse', 'Step details', 'inspect-toggle') + button('replay', 'play', 'Replay visible steps without controlling the desktop') + button('jsonl', 'download-simple', 'Export action log') + button('clear', 'trash', 'Clear local activity')}</div></div>
      <div id="actions"></div><div id="conversation" hidden></div><div id="speech" hidden></div>
    </div>
   </div>
   <aside class="telemetry" hidden>
     <div class="panel-head"><h2>Step timing</h2><div class="meter"><b id="total">···</b><span>ms</span></div></div>
     <div class="meter-caption" id="elapsed-hint"></div>
     ${clocks}
     <div id="detail" hidden></div>
     <div class="cost"><div>Decision 2 today <span id="price">$0.00</span></div><small id="usage">No recorded calls</small></div>
   </aside>
  </div>
</section>`
}
function research() {
  return `<section class="page" id="research" hidden>
  ${header('Research', 'Search the web or collect structured rows from public pages.', `<button type="button" class="badge" data-tab="connections" data-destination="keys" title="Manage Firecrawl access">${fireIcon}<span id="fire-status">Firecrawl</span>${icon('caret-right')}</button>`)}
  <section id="research-summary" class="panel form-panel" aria-labelledby="research-summary-heading" hidden>
    <h2 id="research-summary-heading">Firecrawl summary</h2><p></p>
  </section>
  <form id="lookup" class="panel form-panel"><label for="query">Query or public URL</label>
   <textarea id="query" rows="3" maxlength="4000" placeholder="Compare the pricing tiers on a public website" required></textarea>
   <label id="columns-wrap">Columns <span class="hint">Optional · Separate field names with commas. Source is always included.</span><input id="columns" placeholder="Plan, monthly price, included minutes" maxlength="640" autocomplete="off" spellcheck="false"></label>
   <div class="button-row">${select('research-mode', { auto: 'Automatic', search: 'Search', scrape: 'Scrape page', extract: 'Extract fields', dataset: 'Build dataset' }, 'Research mode')}
   <label for="limit" class="inline">Page limit</label><input type="number" id="limit" min="1" max="20" value="5">
   <button class="primary push" type="submit">${icon('magnifying-glass')} Research</button></div></form>
  <div id="results">${empty('database', 'Bring a few sources together', 'Enter a topic or URL. You can export the results as a spreadsheet or JSON.')}</div>
</section>`
}
function studio() {
  return `<section class="page" id="studio" hidden>
  ${header('Studio', 'Generate a new image or work on a local file.', `<div class="button-row"><button class="soft" data-action="import">${icon('upload-simple')} Import</button><input hidden type="file" id="image-file" accept="image/png,image/jpeg,image/webp"><button class="primary" data-action="save-png">${icon('download-simple')} PNG</button></div>`)}
  <div class="studio-grid"><div class="studio-left">
   <div class="stage"><canvas id="canvas" width="1280" height="720"></canvas><div id="stage-empty">${empty('image-square', 'Blank canvas', 'Import a photo or describe an image to start.')}</div><div id="busy" hidden><div class="render-progress"><span class="render-orbit" aria-hidden="true"></span><strong>Nano Banana 3</strong><span id="render-clock"></span></div></div></div>
   <div class="tools"><div class="button-row">${button('pin', 'map-pin', 'Place a pin') + button('circle', 'circle', 'Circle an area') + button('undo', 'arrow-counter-clockwise', 'Undo last change') + button('compare', 'circle-half', 'Compare two versions') + button('reset', 'trash', 'Clear canvas')}</div><div id="versions"></div></div>
   <form id="render" class="panel form-panel"><label for="prompt">Nano Banana 3</label>
     <textarea required id="prompt" rows="3" maxlength="5000" placeholder="Describe an image or an edit to this canvas"></textarea>
     <div class="button-row">${select('ratio', { '16:9': '16:9', '1:1': '1:1', '9:16': '9:16', '4:5': '4:5' }, 'Aspect ratio') + select('resolution', { '1K': '1K', '4K': '4K' }, 'Resolution')}
       <button class="primary push" type="submit">Generate ${icon('arrow-right')}</button></div>
   </form>
   </div><aside class="panel adjustments"><h2>Adjustments</h2>
    ${['Exposure', 'Contrast', 'Saturation', 'Warmth', 'Vignette'].map((x) => `<label>${x}<output>0</output><input aria-label="${x}" class="grade" type="range" min="-75" max="75" value="0" data-filter="${x.toLowerCase()}"></label>`).join('')}
    <label for="title-text">Text layer</label><input id="title-text" placeholder="Add a headline" maxlength="100">
    <button class="soft" data-action="add-title">${icon('plus')} Add text</button><p class="hint">Click the canvas to move the latest text layer.</p>
   </aside>
  </div>
</section>`
}
function memory() {
  return `<section class="page" id="memory" hidden>
  ${header('Memory', 'Saved workflows and notes on this device.')}
  <div class="search-row">${icon('magnifying-glass')}<input id="find-note" placeholder="Search workflows and notes" aria-label="Search workflows and notes"></div>
  <section class="workflow-library" aria-labelledby="workflows-heading">
    <h2 id="workflows-heading">Saved workflows</h2>
    <div id="saved-workflows" aria-live="polite"><p class="hint">Loading workflows…</p></div>
  </section>
  <form class="panel form-panel" id="notes"><label for="fact">Remember a fact</label><textarea rows="2" id="fact" placeholder="What would you like to remember?" required></textarea>
    <div class="button-row"><span class="hint" id="memory-mode">Stored on this device</span><button class="primary push">Save memory</button></div></form>
  <div id="saved"></div>
</section>`
}
function workspace() {
  return `<section class="page" id="workspace" hidden>
  ${header('Workspace', 'Read the next seven days or find a message to reply to.')}
  <div id="workspace-search" class="panel form-panel" hidden><form class="button-row" id="inbox"><input id="mail-search" placeholder="Search Gmail" aria-label="Search Gmail"><button class="soft">${icon('envelope-simple')} Find mail</button><button class="primary" data-action="calendar" type="button">${icon('calendar-blank')} Next 7 days</button></form></div>
  <div id="workspace-setup">${empty('lock-key', 'Mail and calendar', 'Enable Workspace to search Gmail, see your week and prepare a reply for review.')}<button class="soft" data-tab="connections" data-destination="integrations">Connect Workspace ${icon('arrow-right')}</button></div>
  <div id="matches" aria-live="polite"></div>
  <form class="panel form-panel" id="draft" hidden><h2>Review your reply</h2><p id="recipient"></p><textarea id="reply" rows="7" required placeholder="Write your reply"></textarea>
    <div class="button-row"><span class="hint">Saves an unsent Gmail draft in this thread.</span><button class="primary push">Save reply draft</button></div></form>
</section>`
}
function codePanel() {
  return `<section class="page" id="code" hidden>
  ${header('Code', 'Draft a change with your model. Your original file stays untouched.', `<button class="soft" data-action="open-code">${icon('folder-open')} Open file</button><input hidden type="file" id="source-file">`)}
  <form id="code-job" class="panel form-panel">
    <div class="button-row"><label for="source-code" id="source-name">Source snippet</label><span class="hint push" id="source-size">Optional · 24 KB limit</span></div>
    <textarea id="source-code" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false" rows="6" placeholder="Paste a function or select a text file"></textarea>
    <label for="code-goal">Requested change</label>
    <textarea id="code-goal" rows="2" maxlength="4000" placeholder="Add input validation and show me what changed" required></textarea>
    <div class="button-row"><span class="hint" id="code-provider"></span><button type="button" data-action="clear-code" class="quiet push">Clear</button><button class="primary" id="propose">Draft change ${icon('arrow-right')}</button></div>
  </form>
  <div class="panel code-result" hidden>
    <div class="panel-head"><h2 id="proposal-heading">Proposed change</h2><div class="button-row"><button class="soft" data-action="toggle-diff">View diff</button><button class="soft" data-action="export-code">${icon('download-simple')} Save copy</button></div></div>
    <pre id="proposal" tabindex="0"></pre>
  </div>
</section>`
}

function voiceChooser() {
  const descriptions = {
    fish: 'Full duplex with your private agent',
    fish_realtime: 'Direct speech to speech. Billed even on mute.',
    gemini: 'Multilingual conversation and local tools',
    duplex: 'Talk at the same time. Billed even on mute.',
    gemini4: 'Classic voice with press-to-interrupt',
    text: 'Keep the microphone off',
  }
  return `<dialog id="voice-chooser" aria-labelledby="chooser-title">
    <div class="panel-head"><h2 id="chooser-title">Choose a voice service</h2>${button('dismiss-voice', 'x', 'Close voice choices')}</div>
    <section id="output-voice-picker" hidden>
      <label for="output-voice">Speaking voice</label>
      ${select('output-voice', {}, 'Speaking voice')}
      <form id="custom-output-voice" hidden>
        <label for="custom-fish-id">Fish Audio voice ID</label>
        <div><input id="custom-fish-id" type="text" placeholder="32-character voice ID" autocomplete="off" spellcheck="false" maxlength="32" required>
          <button type="submit" class="soft">Save voice</button></div>
      </form>
      <p id="output-voice-status" class="hint" role="status"></p>
    </section>
    <div class="voice-list">${Object.entries(voices)
      .map(
        ([id, name]) =>
          `<button data-service="${id}" aria-pressed="false">${id === 'text' ? icon('keyboard', 'station-print') : `<img alt="" class="station-print" loading="lazy" width="46" height="46" src="./instrument-${id === 'fish_realtime' ? 'fish' : id}.svg">`}<span><b>${name}</b><small>${descriptions[id]}</small></span>${icon('check')}</button>`,
      )
      .join('')}</div>
    <button class="quiet" data-action="voice-settings">${icon('sliders-horizontal')} Voice settings</button>
  </dialog>`
}
export function consoleView() {
  return `<div class="desktop">
  <nav aria-label="Workspace"><div class="logo">${mark}<b>Hover</b></div><div class="nav-items">
    ${nav('session')}
    ${nav('voice')}
    <div class="nav-group">Tools</div>
    ${['research', 'studio', 'code', 'memory', 'workspace'].map(nav).join('')}</div>
    <div class="aside-foot">${nav('connections')}</div>
  </nav>
  <article>
    <header class="app-head">
      <div class="voice-brand">${mark}<b>Hover</b></div>
      <div class="vessel">${icon('stack-simple')}${select('vessel', executors, 'Active execution model', 'bare')}</div><span class="divider"></span><button class="reflex-link" data-tab="connections" data-destination="planner">${icon('lightning')}<span id="reflex-label"></span></button><span class="push"></span><button class="link float-launch" data-action="widget">${icon('cursor')} Command bar <kbd id="hotkey" aria-hidden="true">⌥ Space</kbd></button>${stop}
      <div class="voice-window-controls">
        <button type="button" data-action="minimize-voice">${icon('minus')}Minimize</button>
        <button type="button" data-tab="session">${icon('arrow-left')}Back to Session</button>
      </div>
    </header>
    <div id="scroll">${session() + research() + studio() + memory() + workspace() + codePanel()}<section id="connections" class="page" hidden></section></div>
  </article>
  <div id="notice" role="status" hidden></div>
  <dialog id="dialog"></dialog>
  ${voiceChooser()}
</div>`
}
export { empty, header }

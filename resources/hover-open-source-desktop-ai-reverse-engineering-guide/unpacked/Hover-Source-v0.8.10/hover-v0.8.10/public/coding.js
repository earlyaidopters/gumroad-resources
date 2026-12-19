import { createTwoFilesPatch } from 'diff'
import { $, providers } from './layout.js'

const maxBytes = 24576
const size = (v) => new TextEncoder().encode(v).length
export function sourceName(name = '') {
  if (
    !/^[a-z0-9][a-z0-9._-]{0,94}$/i.test(name) ||
    /(^|[._-])(env|pem|key|pfx|credentials|secrets?|kdbx|keystore)($|[._-])/i.test(name)
  )
    throw Error('Choose a source file without private data.')
  return name
}
export function makePatch(file, input, code) {
  const name = sourceName(file)
  const patch = createTwoFilesPatch('a/' + name, 'b/' + name, input, code, undefined, undefined, {
    context: 3,
    timeout: 300,
    maxEditLength: 2000,
  })
  if (!patch) throw Error('Too many changes for a quick diff. Save the text copy instead.')
  return patch
}
export function coding({ send, notify, protect, ask, current }) {
  const src = $('#source-code'),
    goal = $('#code-goal'),
    output = $('#proposal'),
    submit = $('#propose')
  const view = $('[data-action="toggle-diff"]'),
    save = $('[data-action="export-code"]')
  let changed = false,
    base = '',
    result = '',
    file = 'snippet.txt',
    pending = 0
  function render(diff = false) {
    const text = diff ? makePatch(file, base, result) : result
    changed = diff
    view.hidden = !base || result === base
    view.textContent = diff ? 'View code' : 'View diff'
    save.lastChild.textContent = diff ? ' Save patch' : ' Save copy'
    output.replaceChildren()
    if (!diff) output.textContent = text
    else
      for (const line of text.split('\n')) {
        const row = document.createElement('span')
        row.className = line.startsWith('+')
          ? 'plus'
          : line.startsWith('-')
            ? 'minus'
            : line.startsWith('@@')
              ? 'hunk'
              : ''
        row.textContent = line + '\n'
        output.appendChild(row)
      }
    $('.code-result').hidden = !result
    output.scrollTop = 0
  }
  function cancel() {
    pending++
    submit.disabled = false
    submit.firstChild.textContent = 'Draft change '
  }
  function reset() {
    cancel()
    result = ''
    base = ''
    const bytes = size(src.value)
    $('#source-size').textContent = bytes
      ? `${bytes.toLocaleString()} bytes · 24 KB limit`
      : 'Optional · 24 KB limit'
    $('#source-name').textContent = file === 'snippet.txt' ? 'Source snippet' : file
    src.setCustomValidity(bytes > maxBytes ? 'Use a source under 24 KB.' : '')
    render()
  }
  src.oninput = goal.oninput = reset
  $('[data-action="open-code"]').onclick = () => $('#source-file').click()
  $('#source-file').onchange = (e) =>
    protect(null, async () => {
      const f = e.target.files[0]
      e.target.value = ''
      if (!f) return
      const name = sourceName(f.name)
      if (f.size > maxBytes) throw Error('Choose a source under 24 KB.')
      const v = new TextDecoder('utf-8', { fatal: true }).decode(await f.arrayBuffer())
      if (v.includes('\0')) throw Error('Choose a text source file.')
      if (src.value && !(await ask('Replace the current source?', name, 'Replace'))) return
      src.value = v
      file = name
      reset()
    })
  $('[data-action="clear-code"]').onclick = () => {
    src.value = goal.value = ''
    file = 'snippet.txt'
    reset()
  }
  view.onclick = () => protect(null, () => render(!changed))
  save.onclick = () =>
    protect(save, async () => {
      if (!result) throw Error('Draft a change first.')
      await send('export', {
        format: changed ? 'patch' : 'txt',
        data: changed ? makePatch(file, base, result) : result,
      })
      notify('Saved to Downloads · Hover')
    })
  $('#code-job').onsubmit = (e) => {
    e.preventDefault()
    if (submit.disabled) return
    const source = src.value,
      request = goal.value.trim(),
      provider = current().prefs.vessel
    if (!request) return
    const id = ++pending
    protect(null, async () => {
      if (
        !(await ask(
          'Send to ' + providers[provider] + '?',
          `${request}\n\n${file} · ${size(source).toLocaleString()} bytes\nThe selected model receives this request and the displayed source. Remove private information first. It can only return a proposal.`,
          'Draft change',
        ))
      )
        return
      if (id !== pending) return
      submit.disabled = true
      submit.firstChild.textContent = 'Drafting… '
      try {
        const response = await send('propose_code', { provider, source, request })
        if (id !== pending) return
        result = response.code
        base = source
        $('#proposal-heading').textContent = providers[provider] + ' · Proposal'
        render()
        if (base && base !== result)
          try {
            render(true)
          } catch (err) {
            notify(err, true)
          }
        $('.code-result').scrollIntoView({ behavior: 'smooth', block: 'nearest' })
      } finally {
        if (id === pending) cancel()
      }
    })
  }
  function received(request, answer) {
    if (src.value || goal.value || result) {
      notify('Code answer saved in Session. Your draft is still here.')
      return
    }
    goal.value = request
    result = answer
    base = ''
    $('#proposal-heading').textContent = 'Model response'
    render()
  }
  return { received, cancel }
}

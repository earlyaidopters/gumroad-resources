import { previews } from './voice-preview.js'
import { $, icon, safe, select, option, button } from './layout.js'
export const compactVoices =
  'Aoede Kore Puck Charon Fenrir Zephyr Leda Orus Autonoe Callirrhoe Despina Erinome Gacrux Iapetus Laomedeia Achernar Algenib Algieba Alnilam Enceladus Pulcherrima Rasalgethi Sadachbia Sadaltager Schedar Sulafat Umbriel Vindemiatrix Zubenelgenubi Achird'.split(
    ' ',
  )
const names = (list) => Object.fromEntries(list.map((v) => [v, v]))
const lang = new Intl.DisplayNames(['en'], { type: 'language' })
const describe = (key) => {
  try {
    return lang.of(key) || key
  } catch {
    return key
  }
}
const locales =
  'en-US en-CA en-GB en-AU en-IE en-IN en-NG en-NZ en-SG en-ZA ar-EG de-DE es-ES fr-CA fr-FR hi-IN it-IT ja-JP pt-BR zh-CN'.split(
    ' ',
  )
const languageOptions = (keys) =>
  Object.fromEntries(keys.map((k) => [k, describe(k)]).sort((a, b) => a[1].localeCompare(b[1])))
export const geminiSettings = () => `<div id="gemini-audio" hidden>
  <div class="field-grid" id="regular-voices">
    <label>Gemini voice${select('gemini_voice', names(compactVoices), 'Gemini voice')}</label>
    <label>Language and region${select('gemini_locale', { '': 'Model default', ...languageOptions(locales) }, 'Language and region')}</label>
  </div>
  <label id="duplex-preset" hidden>Duplex voice${select('duplex_voice', names(['Fola', ...compactVoices]), 'Duplex voice')}</label>
  <div class="voice-guidance">
    <p class="hint" id="gemini-mode"></p>
    <button class="soft" type="button" data-action="browse-voices">${icon('waveform')} Browse voices</button>
  </div>
  <div class="voice-key" hidden>Use a Google AI key to start a call. <button type="button" class="quiet" data-panel="keys">API keys ${icon('arrow-right')}</button></div>
</div>`
export const catalogDialog = () => `<dialog id="voice-library" aria-labelledby="library-title">
  <header class="panel-head"><h2 id="library-title">Gemini voices</h2>${button('close-library', 'x', 'Close voice library')}</header>
  <p class="hint">Play a greeting or select a voice and language. Previews use your Google API credits.</p>
  <div class="library-actions"><label>${icon('magnifying-glass')}<input type="search" id="voice-search" aria-label="Search voices" autocomplete="off" placeholder="Search by voice, tone or accent"></label>
    ${select('voice-filter', { '': 'All languages' }, 'Filter voices by language')}</div>
  <div id="voice-matches" role="status"></div>
  <div id="voice-results"></div>
  <div class="library-actions pagination"><span id="voice-range"></span>
    <button type="button" data-page="-1" class="soft">${icon('arrow-left')} Previous</button>
    <button type="button" data-page="1" class="soft">Next ${icon('arrow-right')}</button></div>
</dialog>`
function ensureOption(id, key, title) {
  const input = $('#' + id)
  const existing = Array.from(input.options).find((o) => o.value === key)
  if (!existing) input.add(new Option(title, key))
  else existing.textContent = title
}
export function catalog({ send, current, changed }) {
  const dialog = $('#voice-library')
  let items = [],
    matches = [],
    page = 0,
    request = 0
  const size = 20
  let count = ''
  const player = previews(send, (message) => {
    $('#voice-matches').textContent = message || count
  })
  function render() {
    const first = page * size
    const rows = matches.slice(first, first + size)
    player.stop()
    count = $('#voice-matches').textContent = matches.length
      ? matches.length.toLocaleString() + ' ' + (matches.length === 1 ? 'preset' : 'presets')
      : 'No matching voices. Try another word or language.'
    $('#voice-results').innerHTML = rows
      .map(
        (
          row,
          i,
        ) => `<div class="preset-row"><button type="button" class="timbre" data-preview="${first + i}" title="Preview ${safe(row.name || row.id)}" aria-label="Preview ${safe(row.name || row.id)}" aria-pressed="false">${icon('play')}</button><button type="button" class="voice-result" data-index="${first + i}" aria-pressed="${row.id.toLowerCase() === $('#gemini_voice').value.toLowerCase()}">
      <span class="preset-info"><b>${safe(row.name || row.id)}</b>
      <small>${safe([row.accent, row.gender, row.pitch].filter(Boolean).join(' · '))}</small>
      <span>${safe(row.description)}</span></span>
      <span class="language">${safe(row.locale)}</span>${icon('check')}</button></div>`,
      )
      .join('')
    $('#voice-results').scrollTop = 0
    $('#voice-range').textContent = rows.length
      ? first + 1 + ' to ' + (first + rows.length) + ' of ' + matches.length.toLocaleString()
      : ''
    dialog.querySelector('[data-page="-1"]').disabled = page === 0
    dialog.querySelector('[data-page="1"]').disabled = first + rows.length >= matches.length
  }
  function filter() {
    const words = $('#voice-search').value.toLocaleLowerCase().trim().split(/\s+/)
    const locale = $('#voice-filter').value
    matches = items.filter(
      (row) => (!locale || locale === row.locale) && words.every((w) => row.search.includes(w)),
    )
    page = 0
    render()
  }
  function apply(row) {
    if (
      !row ||
      !dialog.open ||
      $('#local_only').checked ||
      !['gemini', 'gemini4'].includes($('#voice').value)
    )
      return
    ensureOption('gemini_voice', row.id, row.name || row.id)
    ensureOption('gemini_locale', row.locale, describe(row.locale))
    $('#gemini_voice').value = row.id
    $('#gemini_locale').value = row.locale
    changed()
    dialog.close()
    $('#gemini_voice').focus()
  }

  async function show() {
    if ($('#local_only').checked || current().prefs.local_only) throw Error('Device only is on.')
    const version = ++request
    dialog.showModal()
    $('#voice-results').replaceChildren()
    $('#voice-search').value = ''
    $('#voice-matches').textContent = 'Checking the Google voice library…'
    dialog.querySelector('.pagination').hidden = true
    dialog.querySelector('.library-actions').inert = true
    try {
      if (!items.length) {
        const response = await send('list_voices')
        if (!dialog.open || request !== version) return
        items = response.voices.map((row) => ({
          ...row,
          search: [
            row.name,
            row.id,
            row.locale,
            describe(row.locale),
            row.accent,
            row.gender,
            row.pitch,
            row.description,
          ]
            .join(' ')
            .toLocaleLowerCase(),
        }))
      }
      const options = languageOptions([...new Set(items.map((v) => v.locale))])
      $('#voice-filter').innerHTML =
        option('', 'All languages') +
        Object.entries(options)
          .map(([k, v]) => option(k, v))
          .join('')
      dialog.querySelector('.pagination').hidden = false
      dialog.querySelector('.library-actions').inert = false
      filter()
      $('#voice-search').focus()
    } catch (error) {
      if (dialog.open && request === version)
        $('#voice-matches').textContent = String(error?.message || error)
    }
  }
  dialog.onclose = () => {
    request++
    player.clear()
  }
  window.addEventListener('pagehide', player.clear)
  $('#voice-filter').onchange = $('#voice-search').oninput = filter
  dialog.onclick = (e) => {
    const b = e.target.closest('button')
    if (!b) return
    if (b.dataset.action === 'close-library') dialog.close()
    if (b.dataset.preview !== undefined) {
      if (!e.isTrusted || !dialog.open || current().prefs.local_only || $('#local_only').checked) return
      return player.play(b, matches[Number(b.dataset.preview)], $('#voice').value)
    }
    if (b.dataset.index !== undefined) apply(matches[Number(b.dataset.index)])
    if (b.dataset.page) {
      page += Number(b.dataset.page)
      render()
    }
  }
  return {
    show,
    stop: () => player.clear(),
    update(service) {
      const duplex = service === 'duplex'
      $('#regular-voices').hidden = duplex
      $('#duplex-preset').hidden = !duplex
      $('[data-action="browse-voices"]').hidden = duplex || !current()?.keys.google
      $('.voice-key').hidden = !!current()?.keys.google
      if ($('#local_only').checked || !current()?.keys.google) {
        items = []
        matches = []
        if (dialog.open) dialog.close()
      }
    },
  }
}

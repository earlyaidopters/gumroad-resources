import { $, icon, safe, select } from './layout.js'

const asString = (value) => (typeof value === 'object' ? JSON.stringify(value) : String(value ?? ''))
const pageSize = 60
const formats = { csv: 'CSV', tsv: 'TSV', json: 'JSON', ndjson: 'JSON Lines' }
const origins = { local: 'You', voice: 'Voice', mcp: 'MCP client' }
function label(data) {
  const source = data.rows[0]?.source
  let site = ''
  try {
    site = new URL(source).hostname
  } catch {}
  return [
    `#${data.serial}`,
    origins[data.origin] || 'You',
    site || data.mode,
    data.rows.length + ' ' + (data.rows.length === 1 ? 'row' : 'rows'),
  ].join(' · ')
}
export function tables({ send, notify, protect, ask }, tab) {
  const panel = $('#results')
  const placeholder = panel.innerHTML
  let recent = [],
    selected = null,
    cleared = 0,
    page = 0
  const current = () => recent.find((item) => item.id === selected)
  function merge(list) {
    const all = new Map()
    for (const item of [...recent, ...list]) {
      if (item?.id && item.serial > cleared && item.rows?.length) all.set(item.id, item)
    }
    recent = Array.from(all.values())
      .sort((a, b) => b.serial - a.serial)
      .slice(0, 5)
  }
  function grid(data) {
    const header = [...new Set(data.rows.flatMap(Object.keys))].sort()
    const start = page * pageSize
    const rows = data.rows.slice(start, start + pageSize)
    const columns = header.map((key) => `<th scope="col">${safe(key)}</th>`).join('')
    const cells = rows
      .map(
        (row, index) =>
          `<tr>${header
            .map((key) => {
              const value = Object.hasOwn(row, key) ? asString(row[key]) : ''
              // Preserve the displayed value as the accessible name. Row details are supplemental.
              const preview = value.slice(0, 185)
              return `<td><button data-row="${index + start}" aria-description="Row ${index + start + 1}, ${safe(key)}"${preview.trim() ? '' : ' aria-label="Empty cell"'}>${safe(preview)}</button></td>`
            })
            .join('')}</tr>`,
      )
      .join('')
    const controls =
      data.rows.length > pageSize
        ? `<div class="panel-head table-nav">
      <button class="soft" data-page="-1" ${page === 0 ? 'disabled' : ''}>Previous</button><div class="hint">Rows ${start + 1} to ${start + rows.length} of ${data.rows.length}</div>
      <button class="soft" data-page="1" ${start + rows.length === data.rows.length ? 'disabled' : ''}>Next</button></div>`
        : ''
    return `<div class="table-wrap"><table aria-label="Research results"><thead><tr>${columns}</tr></thead><tbody>${cells}</tbody></table></div>${controls}`
  }
  function render() {
    const data = current()
    const brief = $('#research-summary')
    if (brief) {
      brief.hidden = !data?.summary
      brief.querySelector('p').textContent = data?.summary || ''
    }
    if (!data) {
      panel.innerHTML = placeholder
      return
    }
    const choices = Object.fromEntries(recent.map((item) => [item.id, label(item)]))
    const buttons = Object.entries(formats)
      .map(
        ([format, name]) =>
          `<button type="button" class="soft" data-format="${format}" title="Save ${name} in Downloads">${icon('download-simple')} ${name}</button>`,
      )
      .join('')
    const pages = Number(data.pages) || 0
    panel.innerHTML = `<div class="results-head">
      <div class="result-choice">${select('table-choice', choices, 'Recent results')}
      <button type="button" class="icon-button" data-clear-tables aria-label="Clear recent tables" title="Clear recent tables">${icon('trash')}</button></div>
      <div class="button-row">${buttons}</div>
      </div><p class="hint table-meta">${pages} ${pages === 1 ? 'page' : 'pages'} · ${safe(data.mode)} · Last five tables kept until quit</p>
      ${grid(data)}`
    $('#table-choice').value = data.id
    $('#table-choice').onchange = (e) => choose(e.target.value)
  }
  function choose(id) {
    selected = id
    page = 0
    render()
  }
  function details(item) {
    const dlg = $('#dialog')
    if (dlg.open) return
    dlg.onclose = () => dlg.replaceChildren()
    dlg.innerHTML = `<form method="dialog"><div class="panel-head"><h2>Source details</h2><button class="soft">Close</button></div><dl>${Object.entries(
      item,
    )
      .map(([key, value]) => `<dt>${safe(key)}</dt><dd>${safe(asString(value))}</dd>`)
      .join('')}</dl></form>`
    dlg.showModal()
  }
  panel.onclick = (e) => {
    const b = e.target.closest('button')
    const data = current()
    if (!b || !data || !panel.contains(b)) return
    if (b.dataset.format) {
      protect(b, async () => {
        await send('export', { format: b.dataset.format, id: data.id })
        notify(`Table #${data.serial} saved to Downloads`)
      })
    } else if (b.hasAttribute('data-clear-tables')) {
      protect(b, async () => {
        if (
          !(await ask(
            'Clear recent tables?',
            'This clears the session previews. Files you saved in Downloads stay there.',
            'Clear',
          ))
        )
          return
        const result = await send('forget_datasets')
        cleared = Math.max(cleared, result.through)
        recent = recent.filter((item) => item.serial > cleared)
        choose(recent[0]?.id)
      })
    } else if (b.dataset.page) {
      const next = page + Number(b.dataset.page)
      if (next < 0 || next * pageSize >= data.rows.length) return
      page = next
      render()
      $('.table-wrap').scrollIntoView({ block: 'nearest' })
    } else if (b.dataset.row && data.rows[Number(b.dataset.row)]) {
      details(data.rows[Number(b.dataset.row)])
    }
  }
  return {
    summarize({ id, summary }) {
      const table = recent.find((data) => data.id === id)
      if (!table || typeof summary !== 'string') return
      table.summary = summary
      if (selected === id) render()
    },
    async restore() {
      const saved = await send('datasets')
      if (Array.isArray(saved) && saved.length) {
        merge(saved)
        choose(current()?.id || recent[0]?.id)
      }
    },
    receive(data) {
      if (!data.id || data.serial <= cleared) return
      const first = recent[0]?.serial || 0
      merge([data])
      if (data.origin === 'mcp' || data.serial < first) {
        // Background clients may add a result without taking focus or
        // changing the table being exported.
        if (current()) {
          const choice = $('#table-choice')
          if (choice) {
            choice.replaceChildren(...recent.map((item) => new Option(label(item), item.id)))
            choice.value = selected
          }
        } else choose(recent[0]?.id)
        if (data.origin === 'mcp') notify('Client results available in Research')
        return
      }
      choose(data.id)
      tab('research')
    },
  }
}

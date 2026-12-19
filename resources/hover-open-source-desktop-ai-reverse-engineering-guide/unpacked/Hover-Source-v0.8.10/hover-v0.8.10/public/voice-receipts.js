// Model text cannot supply a receipt, an icon or a displayed action name.
const outcomes = {
  saved: 'Saved to Memory',
  searched: 'Searched Memory',
  opened: 'Panel opened',
  studio: 'Studio updated',
  generated: 'Image ready. Studio import unconfirmed.',
  unconfirmed: 'Action sent. Result unconfirmed.',
  preview: 'Preview only. No input sent.',
  checked: 'Desktop steps checked',
  inspected: 'Screen inspected',
  research: 'Firecrawl sources ready',
  indexed: 'Firecrawl search only · Reviews unconfirmed',
  blocked: 'Store unavailable',
}
const names = {
  save_memory: 'Save to Memory',
  recall_memory: 'Search Memory',
  inspect_screen: 'Read screen',
  run_desktop_task: 'Desktop task',
  research_with_firecrawl: 'Research',
  control_app_ui: 'Open panel',
  control_studio: 'Studio change',
  generate_image: 'Generate image',
}

const accessMessages = {
  accessibility: 'Check Accessibility in Desktop setup.',
  input_monitoring: 'Check Input Monitoring in Desktop setup.',
  screen_context: 'Enable screen access in Desktop setup.',
  screen_recording: 'Check Screen Recording in Desktop setup.',
  browser_source: 'Bring the original browser window to the front and try again.',
  desktop_busy: 'The previous task is still closing.',
  desktop_target: 'Specify the tabs or windows you mean.',
  tool_input: 'The tool needs corrected arguments.',
}

export const voiceToolName = (name) => Object.hasOwn(names, name) ? names[name] : 'Tool'

export function voiceLine(event) {
  if (event.type === 'text' && typeof event.text === 'string' && event.text) {
    const segment =
      typeof event.segmentId === 'string' && event.segmentId.length <= 180 ? event.segmentId : ''
    return {
      role: event.role === 'user' ? 'user' : 'agent',
      text: event.text,
      final: event.final === true,
      ...(segment ? { segment } : {}),
    }
  }
  if (!['tool', 'tool_cancelled'].includes(event.type)) return null
  const item = { role: 'tool', final: true }
  const label = voiceToolName(event.name)
  if (event.type === 'tool_cancelled' || event.ok !== true) {
    const cancelled = event.type === 'tool_cancelled'
    const access =
      !cancelled &&
      ['inspect_screen', 'run_desktop_task'].includes(event.name) &&
      Object.hasOwn(accessMessages, event.receipt) &&
      accessMessages[event.receipt]
    return {
      ...item,
      tone: cancelled ? 'note' : 'stopped',
      glyph: cancelled ? 'stop-circle' : 'warning-circle',
      text: access || label + (cancelled ? ' cancelled' : ' stopped'),
      ...(access ? { access: true } : {}),
    }
  }
  const code = event.receipt
  const known = typeof code === 'string' && Object.hasOwn(outcomes, code) && Object.hasOwn(names, event.name)
  const note = !known || ['preview', 'generated', 'unconfirmed', 'indexed', 'blocked'].includes(code)
  return {
    ...item,
    tone: note ? 'note' : 'success',
    glyph: note ? 'eye' : 'check-circle',
    firecrawl:
      known &&
      ((code === 'research' && event.name === 'research_with_firecrawl') ||
        (code === 'indexed' && event.name === 'run_desktop_task')),
    text: known ? outcomes[code] : 'Tool returned a result',
  }
}

// Realtime transcripts can run a whole sentence ahead of playback.
// If a caller takes the floor, mark that unfinished segment. Its late
// final transcript must not look like another answer that played in full.
export function finishSpeech(line, event) {
  if (!line) return false
  const interrupted = event === 'interrupt' && line.role === 'agent' && line.segment && !line.final
  line.final = true
  if (!interrupted) return false
  line.interrupted = true
  return true
}

// Fish sends the whole phrase as it is refined. A receipt or the start of
// a new sentence can arrive before the tail of the previous one. Gemini
// Live sends deltas instead and may have no segment identifier.
export function reviseSpeech(items, line, session) {
  if (!line.segment || line.role === 'tool') return false
  const prior = items.findLast(
    (item) => item.segment === line.segment && item.session === session && item.role === line.role,
  )
  if (!prior) return false
  // A tool or end-of-turn event may arrive before the caller's ASR.
  if (!prior.final || (prior.role === 'user' && prior.text === '…' && line.final)) {
    prior.text = line.text
    prior.final = line.final
  }
  return true
}

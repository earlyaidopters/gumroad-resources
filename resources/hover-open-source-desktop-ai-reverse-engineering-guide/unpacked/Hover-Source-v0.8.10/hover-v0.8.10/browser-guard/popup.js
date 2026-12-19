const input = document.querySelector('input'),
  output = document.querySelector('output')
chrome.storage.session.get('pair').then(({ pair }) => {
  if (pair && !input.value) input.value = pair
})
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
function validPair(pair) {
  const parts = pair.split(':')
  if (parts.length !== 2) return false
  const port = Number(parts[0])
  return /^\d{1,5}$/.test(parts[0]) && port >= 1 && port <= 65535 && UUID.test(parts[1])
}
document.querySelector('form').onsubmit = async (e) => {
  e.preventDefault()
  const pair = input.value.trim()
  if (!validPair(pair)) {
    output.textContent = 'Copy the pairing code from the desktop app.'
    return
  }
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
    if (!tab?.id || !/^https?:/.test(tab.url)) throw Error()
    const previous = (await chrome.storage.session.get('pair')).pair
    await chrome.storage.session.set({ pair })
    const [reply] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ['watch.js'] })
    const result = reply.result
    if (result.blocked && !result.delivered && previous) {
      await chrome.storage.session.set({ pair: previous })
    }
    output.dataset.stop = String(result.blocked)
    output.textContent = result.blocked
      ? result.delivered
        ? 'Stopped control. The page contains untrusted instructions.'
        : 'Untrusted instructions found. Check the pairing code and stop desktop control.'
      : 'Watching this page. No matching instructions found.'
  } catch {
    output.textContent = 'Open a normal web page and try again.'
  }
}

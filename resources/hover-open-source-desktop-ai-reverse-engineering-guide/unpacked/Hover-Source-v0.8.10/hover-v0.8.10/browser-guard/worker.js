chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (
    sender.id !== chrome.runtime.id ||
    !sender.tab?.id ||
    message?.type !== 'stop' ||
    typeof message.title !== 'string' ||
    message.title.length > 240
  )
    return false
  ;(async () => {
    const { pair } = await chrome.storage.session.get('pair')
    const [port, secret] = (pair || '').split(':')
    const portNum = Number(port)
    if (
      !/^\d{1,5}$/.test(port) ||
      portNum < 1 ||
      portNum > 65535 ||
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(secret || '')
    )
      return false
    const response = await fetch('http://127.0.0.1:' + port + '/guard', {
      method: 'POST',
      redirect: 'error',
      cache: 'no-store',
      credentials: 'omit',
      signal: AbortSignal.timeout(3000),
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + secret },
      body: JSON.stringify({ title: message.title, blocked: true }),
    })
    return response.status === 204
  })().then(respond, () => respond(false))
  return true
})

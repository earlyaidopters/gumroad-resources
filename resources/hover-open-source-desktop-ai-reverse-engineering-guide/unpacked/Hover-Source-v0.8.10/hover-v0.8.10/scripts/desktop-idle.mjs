// A native fixture needs temporary foreground access. Only read the system
// idle interval. Never capture a key, pointer location, window name or account.
import { execFileSync } from 'node:child_process'
import { setTimeout as delay } from 'node:timers/promises'

function secondsIdle() {
  const raw = execFileSync('/usr/sbin/ioreg', ['-c', 'IOHIDSystem', '-r', '-d', '1'], { encoding: 'utf8' })
  const match = raw.match(/"HIDIdleTime"\s*=\s*(\d+)/)
  if (!match) throw Error('Unable to verify a quiet desktop. Native test skipped.')
  return Number(match[1]) / 1e9
}

export async function beforeNativeTest() {
  if (process.platform !== 'darwin') return
  return await requireIdle(secondsIdle, delay)
}

export async function requireIdle(read, wait) {
  const quiet = 10
  const idle = read()
  if (!(idle >= 0 && Number.isFinite(idle))) throw Error('No idle interval')
  if (idle < quiet) {
    await wait(Math.ceil((quiet - idle) * 1000) + 250)
    const current = read()
    if (!Number.isFinite(current) || current < quiet)
      throw Error('Desktop in use. Native test did not start.')
  }
}

// Poll only while waiting for an action. The app itself handles takeover
// immediately. An interrupted trial must stop, never resume itself.
export function stopOnTakeover(paused, now = () => performance.now()) {
  let next = now() + 650
  return () => {
    if (now() < next) return
    next = now() + 600
    if (paused()) throw Error('Desktop takeover paused the fixture. Ending without resuming.')
  }
}

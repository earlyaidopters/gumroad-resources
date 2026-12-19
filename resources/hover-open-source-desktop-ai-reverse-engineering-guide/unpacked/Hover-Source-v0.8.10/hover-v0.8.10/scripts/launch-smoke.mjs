// Launches a built Hover binary on a throwaway isolated profile and waits for
// the readiness receipt the interface writes after it has started and
// completed a round trip to the backend. A live process with a blank or
// crashed view does not pass.
//
//   node scripts/launch-smoke.mjs <path to binary> [--timeout 90] [--keep]
//
// The profile lives in a temp folder. The default profile, the OS credential
// store and ~/.env are never read. Nothing is sent to any service.
import { spawn, spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, existsSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

const args = process.argv.slice(2)
const binary = args.find((a) => !a.startsWith('--'))
if (!binary) throw new Error('Use launch-smoke.mjs <path to binary>')
const flag = (name, fallback) => {
  const at = args.indexOf(name)
  return at >= 0 ? args[at + 1] : fallback
}
const limit = Number(flag('--timeout', 90)) * 1000
const root = mkdtempSync(join(tmpdir(), 'hover-smoke-'))
const receipt = join(root, 'receipt.json')
const keep = ['PATH', 'HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'SystemRoot', 'TEMP', 'TMP', 'TMPDIR',
  'DISPLAY', 'WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR', 'XAUTHORITY', 'DBUS_SESSION_BUS_ADDRESS', 'LANG', 'ProgramData',
  'ProgramFiles', 'ProgramFiles(x86)', 'windir', 'COMSPEC', 'PATHEXT', 'USERNAME', 'WEBVIEW2_USER_DATA_FOLDER']
const env = Object.fromEntries(keep.filter((k) => process.env[k]).map((k) => [k, process.env[k]]))
Object.assign(env, {
  HOVER_DATA_DIR: join(root, 'data'),
  HOVER_SMOKE_FILE: receipt,
  HOVER_SMOKE_EXIT: '1',
  // Software rendering paths that work on headless Linux runners.
  WEBKIT_DISABLE_DMABUF_RENDERER: '1',
  WEBKIT_DISABLE_COMPOSITING_MODE: '1',
  LIBGL_ALWAYS_SOFTWARE: '1',
})
if (process.platform === 'win32') env.WEBVIEW2_USER_DATA_FOLDER = join(root, 'webview')

const path = resolve(binary)
const report = spawnSync(path, ['doctor', '--json'], { env, encoding: 'utf8', timeout: 30000 })
let doctor = null
try {
  doctor = JSON.parse(report.stdout)
} catch {
  console.error('doctor did not print JSON', report.status, report.stderr?.slice(0, 600))
  process.exit(1)
}
const headless = process.platform === 'linux' && !env.DISPLAY && !env.WAYLAND_DISPLAY
const child = headless
  ? spawn('xvfb-run', ['-a', '-s', '-screen 0 1440x900x24', path], { env, stdio: ['ignore', 'pipe', 'pipe'] })
  : spawn(path, [], { env, stdio: ['ignore', 'pipe', 'pipe'] })
let log = ''
child.stdout.on('data', (d) => (log += d))
child.stderr.on('data', (d) => (log += d))
const started = Date.now()
const done = await new Promise((settle) => {
  let code = null
  child.on('exit', (c) => {
    code = c
  })
  const timer = setInterval(() => {
    if (existsSync(receipt) && code !== null) settle({ code })
    else if (code !== null && Date.now() - started > 1500 && !existsSync(receipt)) settle({ code })
    else if (Date.now() - started > limit) settle({ code, timeout: true })
    else return
    clearInterval(timer)
  }, 200)
})
if (child.exitCode === null) child.kill('SIGKILL')
let seen = null
try {
  seen = JSON.parse(readFileSync(receipt, 'utf8'))
} catch {}
const faults = []
if (done.timeout) faults.push('no exit within ' + limit / 1000 + ' s')
if (!seen) faults.push('no readiness receipt: the interface never finished starting')
else {
  if (seen.ready !== true) faults.push('interface reported a start-up failure: ' + seen.error)
  if (seen.missing_icons !== 0) faults.push(seen.missing_icons + ' icons missing')
  if (seen.database !== true) faults.push('database was not created')
}
if (done.code !== 0 && !done.timeout) faults.push('exit code ' + done.code)
if (/panicked|WebProcess.*crash|Failed to start desktop/i.test(log)) faults.push('crash text in output')
if (doctor.profile !== 'isolated') faults.push('doctor did not see the isolated profile')
const result = {
  ok: faults.length === 0,
  faults,
  platform: process.platform + ' ' + process.arch,
  headless,
  seconds: (Date.now() - started) / 1000,
  receipt: seen,
  doctor: { supports: doctor.supports, decision_2: doctor.decision_2, executor: doctor.executor, keys_present: doctor.keys_present },
}
console.log(JSON.stringify(result, null, 1))
if (!result.ok && log) console.error(log.slice(-3000))
if (!args.includes('--keep')) {
  // A webview helper can hold the folder briefly after exit. Cleanup is best effort.
  try {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 300 })
  } catch {}
}
process.exit(result.ok ? 0 : 1)

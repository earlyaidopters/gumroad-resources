// Keep the application's runtime and the separately executable QA fixtures
// in different Cargo packages for installer discovery.
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import {
  cpSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  renameSync,
  rmSync,
  writeFileSync,
  existsSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'
import { unzipSync } from 'fflate'

process.chdir(fileURLToPath(new URL('..', import.meta.url)))
const argumentsList = process.argv.slice(2)
const portable = argumentsList[0] === '--from-portable'
const check = argumentsList[0] === '--check'
const stage = mkdtempSync(join(tmpdir(), 'reflex-installer-'))
const cargo = join(stage, 'src-rust')
const cli = resolve('node_modules/@tauri-apps/cli/tauri.js')
const release = resolve('release')
const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')
const identifier = 'reflexdesk'

function prepare() {
  mkdirSync(cargo)
  const source = resolve('src-rust')
  for (const name of [
    'Cargo.toml',
    'Cargo.lock',
    'build.rs',
    'Info.plist',
    'capabilities',
    'icons',
    'native',
    'src',
  ]) {
    cpSync(join(source, name), join(cargo, name), {
      recursive: true,
      filter: (file) => file !== join(source, 'src', 'bin'),
    })
  }
  const config = JSON.parse(readFileSync(join(source, 'tauri.conf.json')))
  delete config.build.beforeBuildCommand
  config.bundle.publisher = config.productName
  if (portable) {
    config.bundle.targets = ['nsis']
    // The GNU LLVM target does not auto-discover the dynamic loader.
    if (argumentsList.includes('--arm64')) config.bundle.resources = ['WebView2Loader.dll']
  }
  writeFileSync(join(cargo, 'tauri.conf.json'), JSON.stringify(config))
  if (!portable && !check) {
    execFileSync(process.execPath, [resolve('scripts/build.mjs'), '--stage', stage], { stdio: 'inherit' })
  }
  const meta = JSON.parse(
    execFileSync('cargo', ['metadata', '--format-version', '1', '--no-deps', '--locked'], {
      cwd: cargo,
      encoding: 'utf8',
    }),
  )
  const bins = meta.packages.flatMap((p) =>
    p.targets.filter((t) => t.kind.includes('bin')).map((t) => t.name),
  )
  assert.deepEqual(bins, [identifier], 'Installer staging must expose only the desktop executable')
  console.log('Validated the single desktop binary in the installer manifest')
}
function bundlePortable() {
  const arch = argumentsList.includes('--arm64') ? 'arm64' : 'x64'
  assert(
    argumentsList.slice(1).every((a) => a === '--arm64' || a === '--x64') && argumentsList.length <= 2,
    'Use --from-portable [--arm64|--x64]',
  )
  const target = arch === 'arm64' ? 'aarch64-pc-windows-gnullvm' : 'x86_64-pc-windows-gnu'
  const basename = 'Hover-Windows-' + arch
  const output = join(stage, 'target')
  const dir = join(output, target, 'release')
  mkdirSync(dir, { recursive: true })
  const content = unzipSync(readFileSync(join(release, basename + '.zip')))
  assert.deepEqual(Object.keys(content).sort(), ['Hover.exe', 'WebView2Loader.dll'])
  for (const [name, bytes] of Object.entries(content)) {
    const executable = Buffer.from(bytes)
    assert.equal(executable.subarray(0, 2).toString(), 'MZ')
    const offset = executable.readUInt32LE(60)
    assert.equal(executable.readUInt32LE(offset), 0x4550)
    assert.equal(
      executable.readUInt16LE(offset + 4),
      arch === 'arm64' ? 0xaa64 : 0x8664,
      'Wrong Windows architecture',
    )
    writeFileSync(join(dir, name === 'Hover.exe' ? identifier + '.exe' : name), bytes)
  }
  if (arch === 'arm64') cpSync(join(dir, 'WebView2Loader.dll'), join(cargo, 'WebView2Loader.dll'))
  execFileSync(
    process.execPath,
    [cli, 'bundle', '--target', target, '--ci', '--no-sign', '--no-binary-patching'],
    {
      stdio: 'inherit',
      cwd: cargo,
      env: { ...process.env, CARGO_TARGET_DIR: output },
    },
  )
  const nsis = join(dir, 'bundle', 'nsis')
  const installers = readdirSync(nsis).filter((f) => f.endsWith('-setup.exe'))
  assert.equal(installers.length, 1)
  const file = join(nsis, installers[0])
  const unpack = join(stage, 'readback')
  execFileSync('7zz', ['t', file], { stdio: 'pipe' })
  execFileSync('7zz', ['x', '-y', '-o' + unpack, file], { stdio: 'pipe' })
  assert.deepEqual(readdirSync(unpack).sort(), [
    '$PLUGINSDIR',
    'WebView2Loader.dll',
    'reflexdesk.exe',
    'uninstall.exe',
  ])
  for (const [name, bytes] of Object.entries(content)) {
    const f = join(unpack, name === 'Hover.exe' ? identifier + '.exe' : name)
    assert.equal(digest(readFileSync(f)), digest(bytes), 'Installer payload did not match ' + name)
  }
  const destination = join(release, basename + '-setup.exe')
  if (existsSync(destination)) {
    const previous = mkdtempSync(join(release, 'previous.'))
    renameSync(destination, join(previous, basename + '-setup.exe'))
  }
  cpSync(file, destination)
  assert.equal(digest(readFileSync(file)), digest(readFileSync(destination)))
  console.log('Verified the extracted NSIS payload against the portable archive')
}
try {
  prepare()
  if (portable) bundlePortable()
  else if (!check)
    execFileSync(process.execPath, [cli, 'build', ...argumentsList], {
      stdio: 'inherit',
      cwd: cargo,
      env: { ...process.env, CARGO_TARGET_DIR: resolve('src-rust/target') },
    })
} finally {
  rmSync(stage, { force: true, recursive: true })
}

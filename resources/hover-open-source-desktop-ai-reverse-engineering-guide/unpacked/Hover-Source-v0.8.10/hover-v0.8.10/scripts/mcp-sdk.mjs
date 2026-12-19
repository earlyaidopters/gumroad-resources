// Exercise both MCP transports with the official client. The server has no input
// driver. Its temporary credentials stay in private files and process memory.
import assert from 'node:assert/strict'
import { Client, StreamableHTTPClientTransport } from '@modelcontextprotocol/client'
import { StdioClientTransport } from '@modelcontextprotocol/client/stdio'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { copyFile, mkdir, mkdtemp, readFile, rm } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { createInterface } from 'node:readline'
const live = process.argv.includes('--live-research')
const exe = process.platform === 'win32' ? '.exe' : ''
const root = resolve(process.env.CARGO_TARGET_DIR || 'src-rust/target', 'debug')
const command = resolve(process.env.TEST_APP || join(root, 'reflexdesk' + exe))
const home = await mkdtemp(join(tmpdir(), 'desktop-client-'))
const dir = join(
  home,
  ...(process.platform === 'darwin' ? ['Library', 'Application Support'] : []),
  'ReflexDesk',
)
const env = { HOME: home, USERPROFILE: home, LOCALAPPDATA: home, APPDATA: home, XDG_DATA_HOME: home }
if (process.platform === 'win32') {
  assert(!process.env.TEST_APP, 'Use the isolated debug transport on Windows.')
  env.RD_TEST_MCP_DIR = dir
}
const outcomes = []
const parallel = process.argv.includes('--parallel-clients')
assert(!(live && parallel), 'Concurrency fixtures must stay offline')
const loads = []

// Share one bridge between independent callers. Mix both protocol versions
// over both transports, then tear them down and reconnect with fresh clients.
async function loadCheck(scope, makeClient) {
  const expected = [
    'status',
    'stop',
    scope === 'desktop' ? 'run_desktop_task' : 'research_with_firecrawl',
  ].sort()
  for (let wave = 1; wave <= 3; wave++) {
    const sessions = Array.from({ length: 8 }, async (_, slot) => {
      const kind = slot % 2 ? 'http' : 'stdio'
      const mode = slot % 4 < 2 ? 'legacy' : 'auto'
      const { client, transport } = makeClient(kind, mode)
      const result = { scope, wave, slot, kind, mode, reads: 0, catalogs: 0, denied: 0, recovered: false }
      loads.push(result)
      try {
        await client.connect(transport)
        assert.equal(client.getNegotiatedProtocolVersion(), mode === 'legacy' ? '2025-11-25' : '2026-07-28')
        const read = async () => {
          const reply = await client.callTool({ name: 'status', arguments: {} })
          assert.equal(reply.structuredContent.state, 'idle')
          assert.deepEqual(JSON.parse(reply.content[0].text), reply.structuredContent)
          result.reads++
        }
        const list = async () => {
          const reply = await client.listTools()
          assert.deepEqual(reply.tools.map((t) => t.name).sort(), expected)
          result.catalogs++
        }
        for (let round = 0; round < 8; round++) {
          await Promise.all([read(), read(), read(), list()])
        }
        await assert.rejects(
          client.callTool({ name: 'approve', arguments: {} }),
          (err) => err.code === -32602,
        )
        result.denied++
        await Promise.all([read(), list()])
        result.recovered = true
      } catch (error) {
        result.failed = true
        result.errorCode = Number.isInteger(error.code) ? error.code : null
      } finally {
        await client.close().catch(() => {})
      }
    })
    await Promise.all(sessions)
    assert(
      loads.every((test) => test.recovered),
      'An isolated concurrency check failed',
    )
  }
}
async function run(scope) {
  const read = scope === 'research'
  const args = read ? [live ? '--live-research' : '--research', '--no-desktop'] : []
  const fixture = spawn(join(root, 'guard_check' + exe), args, {
    stdio: ['pipe', 'pipe', 'ignore'],
    env: { ...process.env, RD_TEST_PIPE: '1' },
  })
  const lines = createInterface({ input: fixture.stdout })[Symbol.asyncIterator]()
  try {
    fixture.stdin.write('directory\n')
    const first = await lines.next()
    assert(!first.done, 'Server closed')
    const server = JSON.parse(first.value)
    const descriptor = join(server.directory, 'bridge.json')
    await mkdir(dir, { recursive: true, mode: 0o700 })
    await copyFile(descriptor, join(dir, 'bridge.json'))
    const { port, token } = JSON.parse(await readFile(descriptor, 'utf8'))
    const url = new URL('http://127.0.0.1:' + port + '/mcp')
    const makeClient = (kind, mode) => {
      const transport =
        kind === 'stdio'
          ? new StdioClientTransport({ command, args: ['mcp'], env, stderr: 'ignore' })
          : new StreamableHTTPClientTransport(url, {
              requestInit: { headers: { authorization: 'Bearer ' + token } },
            })
      const client = new Client(
        { name: 'interop-check', version: '1.0.0' },
        { capabilities: {}, versionNegotiation: { mode } },
      )
      return { client, transport }
    }
    if (parallel) return await loadCheck(scope, makeClient)
    const modes = read ? ['auto'] : ['legacy', 'auto', { pin: '2026-07-28' }]
    for (const kind of ['stdio', 'http']) {
      for (const mode of modes) {
        const { client, transport } = makeClient(kind, mode)
        const check = { scope, transport: kind, negotiation: typeof mode === 'object' ? 'pinned' : mode }
        outcomes.push(check)
        try {
          const connect = client.connect(transport)
          const deadline = AbortSignal.timeout(15000)
          await Promise.race([
            connect,
            new Promise((_, reject) =>
              deadline.addEventListener('abort', () => reject(Error('Timeout')), { once: true }),
            ),
          ])
          check.version = client.getNegotiatedProtocolVersion()
          assert.equal(check.version, mode === 'legacy' ? '2025-11-25' : '2026-07-28')
          assert.equal(client.getServerVersion()?.name, 'reflexdesk')
          if (mode === 'legacy') await client.ping()
          else assert((await client.discover()).supportedVersions.includes(check.version))
          const catalog = await client.listTools()
          check.tools = catalog.tools.map((t) => t.name).sort()
          const tool = read ? 'research_with_firecrawl' : 'run_desktop_task'
          assert.deepEqual(check.tools, ['stop', 'status', tool].sort())
          const status = await client.callTool({ name: 'status', arguments: {} })
          assert.equal(status.structuredContent.state, 'idle')
          assert.deepEqual(JSON.parse(status.content[0].text), status.structuredContent)
          for (const name of ['approve', 'save_memory', 'read_mail', 'key', 'review']) {
            let denied = false
            try {
              await client.callTool({ name, arguments: {} })
            } catch {
              denied = true
            }
            assert(denied, 'Unlisted tool unexpectedly returned')
          }
          check.denied = 5
          const result = await client.callTool(
            read
              ? { name: tool, arguments: { query_or_url: 'https://example.com/', mode: 'scrape', limit: 1 } }
              : { name: tool, arguments: { goal: 'Click Preview' } },
          )
          if (read && live) {
            assert.equal(result.isError, false)
            assert.equal(result.structuredContent.untrusted, true)
            check.pages = result.structuredContent.pages
            assert.equal(check.pages, 1)
            assert.match(result.structuredContent.rows[0].source, /^https:\/\/example\.com\/?$/)
          } else {
            assert.equal(result.isError, true)
          }
          const stop = await client.callTool({ name: 'stop', arguments: {} })
          assert.deepEqual(stop.structuredContent, { stopped: true })
          check.passed = true
        } catch (e) {
          // No error text or raw transport output. SDK errors can include headers.
          check.passed = false
          check.code = Number.isInteger(e.code) || /^[A-Za-z_]*$/.test(String(e.code)) ? e.code : null
          check.cause = typeof e.cause?.code === 'number' ? e.cause.code : null
          check.invalid = !!e.cause?.issues
          check.reason = [
            'Invalid response',
            'protocol version',
            'Unknown method',
            'not supported',
            'timed out',
            'schema',
            'rejected',
            'Invalid',
            'client capabilities',
            'metadata',
            'No result',
            'not available',
            'legacy',
            'modern',
            'ping',
          ].filter((k) => e.message?.toLowerCase().includes(k.toLowerCase()))
          check.location = (String(e.stack).match(/mcp-sdk\.mjs:\d+:\d+/) || [])[0]
          check.kind = e.name
        } finally {
          await client.close().catch(() => {})
        }
      }
    }
  } finally {
    const exited = once(fixture, 'exit')
    fixture.stdin.end('quit\n')
    if (fixture.exitCode === null) await exited
  }
}
try {
  await run('desktop')
  await run('research')
} finally {
  await rm(home, { force: true, recursive: true })
  console.log(JSON.stringify({ scope: 'development', live, ...(parallel ? { loads } : { outcomes }) }))
}
if (parallel) assert.equal(loads.length, 48)
else assert(outcomes.length === 8 && outcomes.every((r) => r.passed), 'SDK transport check failed')

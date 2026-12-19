import test from 'node:test'
import assert from 'node:assert/strict'
import { clientConfig } from '../public/client-config.js'
const paths = [
  [
    '/Applications/Reflex Desk.app/Contents/MacOS/reflexdesk',
    '/Applications/Reflex Desk.app/Contents/MacOS/reflexdesk',
  ],
  [
    String.raw`\\?\C:\Program Files\ReflexDesk\reflexdesk.exe`,
    String.raw`C:\Program Files\ReflexDesk\reflexdesk.exe`,
  ],
  [String.raw`D:\Local "Dev" Apps\reflexdesk.exe`, String.raw`D:\Local "Dev" Apps\reflexdesk.exe`],
  ['/opt/Édition/chairs & (tables)/reflexdesk', '/opt/Édition/chairs & (tables)/reflexdesk'],
]
test('MCP copy formats preserve spaces, unicode and path escapes without credentials', () => {
  for (const [raw, command] of paths) {
    const args = ['mcp']
    const launch = { command: raw, args, token: 'ignored-secret', env: { foo: 'ignored-secret' } }
    assert.deepEqual(JSON.parse(clientConfig('desktop', launch)), {
      mcpServers: { reflexdesk: { command, args } },
    })
    assert.deepEqual(JSON.parse(clientConfig('editor', launch)), {
      servers: { reflexdesk: { type: 'stdio', command, args } },
    })
    const [header, path, argv] = clientConfig('toml', launch).split('\n')
    assert.equal(header, '[mcp_servers.reflexdesk]')
    assert.equal(JSON.parse(path.slice('command = '.length)), command)
    assert.deepEqual(JSON.parse(argv.slice('args = '.length)), args)
    assert.equal(clientConfig('command', launch), command)
    // One command for the Antigravity CLI, with the path quoted so spaces,
    // ampersands and parentheses cannot be read as shell syntax.
    const line = clientConfig('antigravity', launch)
    assert.ok(line.startsWith("agy mcp add reflexdesk -- '") && line.endsWith("' mcp"), line)
    assert.equal(line.slice("agy mcp add reflexdesk -- '".length, -"' mcp".length), command)
    assert.ok(!line.includes('ignored-secret'))
  }
  // A single quote in a POSIX path is closed, escaped and reopened.
  assert.equal(
    clientConfig('antigravity', { command: "/opt/it's here/reflexdesk", args: ['mcp'] }),
    "agy mcp add reflexdesk -- '/opt/it'\\''s here/reflexdesk' mcp",
  )
})
test('MCP copy refuses command injection and unexpected arguments', () => {
  for (const launch of [
    null,
    {},
    { command: 'invalid\nprogram', args: ['mcp'] },
    { command: 'program', args: ['mcp', '--force'] },
    { command: 'program', args: ['run'] },
  ]) {
    assert.throws(() => clientConfig('toml', launch))
  }
  assert.throws(() => clientConfig('legacy', { command: 'program', args: ['mcp'] }))
})

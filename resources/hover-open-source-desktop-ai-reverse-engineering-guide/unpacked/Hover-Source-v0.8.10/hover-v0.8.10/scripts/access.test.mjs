import test from 'node:test'
import assert from 'node:assert/strict'
import { accessPrompt, desktopAccess } from '../public/access.js'

const state = (permissions, screen = true) => ({
  permissions,
  prefs: { screen },
  can_reveal: true,
})

test('A stale approval points to the running app and names only unavailable controls', () => {
  const s = state({ monitor: true })
  const prompt = accessPrompt(s, 'Open Desktop setup to allow Accessibility')
  assert.equal(prompt.label, 'Check Accessibility')
  assert.deepEqual(prompt.steps, [['accessibility', 'Accessibility']])
  assert(prompt.reveal && prompt.hint.includes('this copy'))
  assert(!accessPrompt({ ...s, can_reveal: false }, '', true).reveal)
  assert.equal(accessPrompt(state({ accessibility: true }), '', true).label, 'Check Input Monitoring')
})

test('A granted but disconnected listener never shows Ready or asks for another permission', () => {
  const permissions = {
    accessibility: true,
    monitor_allowed: true,
    monitor: false,
  }
  const prompt = accessPrompt(state(permissions), 'Input monitor unavailable')
  assert.deepEqual(prompt.steps, [])
  assert.equal(prompt.label, 'Reconnecting input')
  assert(!prompt.reveal)
  assert(!desktopAccess(permissions).ready)
  permissions.monitor = true
  assert(desktopAccess(permissions).ready)
  assert.equal(accessPrompt(state(permissions), 'Input monitor unavailable').label, '')
})

test('Voice and recording errors stay separate from desktop setup', () => {
  const s = state({}, false)
  assert.equal(accessPrompt(s, 'Enable screen access').label, 'Enable desktop')
  assert.equal(accessPrompt(s, 'Microphone unavailable').label, 'Check Microphone')
  assert.equal(accessPrompt(s, 'Allow Screen Recording').label, 'Check Screen Recording')
  assert.equal(accessPrompt(s, 'The model timed out').label, '')
  assert.equal(accessPrompt(s).label, '')
})


test('An access receipt from a voice tool asks for the permission that blocked it', () => {
  const s = state({})
  assert.deepEqual(accessPrompt(s, 'Check Accessibility in Desktop setup.').steps, [
    ['accessibility', 'Accessibility'],
  ])
  assert.deepEqual(accessPrompt(s, 'Check Screen Recording in Desktop setup.').steps, [
    ['capture', 'Screen Recording'],
  ])
})

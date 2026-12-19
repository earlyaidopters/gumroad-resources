import test from 'node:test'
import assert from 'node:assert/strict'
import { micError, savedMicMissing } from '../public/audio.js'
import { accessPrompt } from '../public/access.js'

const failure = (name, message) => Object.assign(Error(message), { name })
// What each engine actually says. None of these mention a microphone.
const webkitDenied = failure('NotAllowedError', 'The request is not allowed by the user agent or the platform in the current context, possibly because the user denied permission.')
const chromiumDenied = failure('NotAllowedError', 'Permission denied')

test('A denied microphone is explained in words that lead to the settings button', () => {
  const state = {
    prefs: { screen: true },
    mode: 'drive',
    permissions: { accessibility: true, monitor: true, monitor_allowed: true, capture: true, microphone: false },
  }
  for (const raw of [webkitDenied, chromiumDenied]) {
    const shown = micError(raw)
    assert.match(shown.message, /Allow Microphone in system settings/)
    assert.equal(shown.cause, raw)
    assert.equal(accessPrompt(state, shown.message).label, 'Check Microphone')
  }
})

test('A missing or busy microphone gets its own plain message and other errors pass through', () => {
  assert.match(micError(failure('NotFoundError', 'Requested device not found')).message, /No microphone was found/)
  assert.match(micError(failure('NotReadableError', 'Could not start audio source')).message, /in use by another app/)
  const other = Error('The call ended')
  assert.equal(micError(other), other)
})

test('Only a missing device triggers the fall back to the default microphone', () => {
  assert.ok(savedMicMissing(failure('OverconstrainedError', '')))
  assert.ok(savedMicMissing(failure('NotFoundError', '')))
  assert.ok(!savedMicMissing(webkitDenied))
  assert.ok(!savedMicMissing(failure('NotReadableError', '')))
})

import test from 'node:test'
import assert from 'node:assert/strict'
import { shouldExpireSession, sourceElementId, sourceNavigationTarget, stoppedAnswer } from '../src/session.js'

test('only authenticated 401 responses expire a session', () => {
  assert.equal(shouldExpireSession(401, true), true)
  assert.equal(shouldExpireSession(401, false), false)
  assert.equal(shouldExpireSession(403, true), false)
  assert.equal(shouldExpireSession(500, true), false)
})

test('source anchors are unique across messages with repeated source labels', () => {
  assert.equal(sourceElementId(12, 'S1'), 'source-12-S1')
  assert.equal(sourceElementId(13, 'S1'), 'source-13-S1')
  assert.notEqual(sourceElementId(12, 'S1'), sourceElementId(13, 'S1'))
})


test('citation links resolve to source panel targets', () => {
  assert.equal(sourceNavigationTarget('#source-12-S1'), 'source-12-S1')
  assert.equal(sourceNavigationTarget('#source-13-W2'), 'source-13-W2')
  assert.equal(sourceNavigationTarget('#source-13-S1'), 'source-13-S1')
})

test('non-citation links cannot trigger source panel navigation', () => {
  assert.equal(sourceNavigationTarget('https://example.com'), null)
  assert.equal(sourceNavigationTarget('#source-12-X1'), null)
  assert.equal(sourceNavigationTarget('#source-not-a-number-S1'), null)
  assert.equal(sourceNavigationTarget(undefined), null)
})


test('stopping generation preserves partial answer and marks it stopped', () => {
  assert.deepEqual(stoppedAnswer('Partial response so far'), {
    content: 'Partial response so far',
    stopped: true,
  })
  assert.deepEqual(stoppedAnswer(''), {
    content: 'Generation stopped before any text was received.',
    stopped: true,
  })
})

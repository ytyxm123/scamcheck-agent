import test from 'node:test'
import assert from 'node:assert/strict'
import {captureFirst, finishTiming, formatSeconds, restoreTimings, saveTimings, timingFromJob} from '../src/js/scamcheck/replyTiming.js'

const date = t => new Date(t).toISOString()
const job = {conversation_id: 'abc', response_message_id: 9, created_at: date(4000)}

test('first content and total include the original send wait and freeze independently', () => {
  const sent = {caseId: 'abc', startedAt: 1000, acceptedAt: 4500}
  const first = captureFirst(sent, 6200)
  const done = finishTiming(first, 8400, 'completed')
  assert.equal(formatSeconds(first.firstAt - first.startedAt), '5.2 秒')
  assert.equal(formatSeconds(done.finishedAt - done.startedAt), '7.4 秒')
  assert.equal(captureFirst(done, 9000), done)
  assert.equal(finishTiming(done, 9500, 'completed'), done)
})

test('history restores completion without counting time spent away', () => {
  const terminal = {...job, status:'completed', finished_at: date(6800)}
  const resumed = timingFromJob(terminal, {caseId:'abc', startedAt:1000, acceptedAt:4350}, 50000)
  assert.equal(resumed.finishedAt, 7150)
  assert.equal(resumed.firstAt, undefined)
  const fallback = timingFromJob(terminal, null, 50000)
  assert.equal(fallback.serverOnly, true)
  assert.equal(fallback.finishedAt-fallback.startedAt, 2800)
})

test('timings persist a bounded set and handle inaccessible browser storage', () => {
  const storage = new Map()
  storage.getItem = storage.get.bind(storage)
  storage.setItem = storage.set.bind(storage)
  const timings = Object.fromEntries(Array.from({length:160}, (_, i) => [i, {caseId:'abc', startedAt:i}]))
  assert.equal(Object.keys(saveTimings(storage, 'test', timings)).length, 150)
  assert.equal(restoreTimings(storage, 'test')[159].startedAt, 159)
  assert.deepEqual(restoreTimings({getItem(){throw Error('denied')}}, 'test'), {})
})

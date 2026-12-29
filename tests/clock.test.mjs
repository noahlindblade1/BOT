import test from 'node:test'
import assert from 'node:assert/strict'
import {intervalSeconds, nextSlot} from '../scripts/clock.mjs'

test('five-minute default and per-process cadence', () => {
  for (const value of [undefined, null, '', '300']) assert.equal(intervalSeconds(value), 300)
  assert.equal(intervalSeconds('60'), 60)
  assert.equal(intervalSeconds('86400'), 86400)
  for (const value of ['0','-1','abc','59','12.5','86401','Infinity',' 60','1e3'])
    assert.throws(() => intervalSeconds(value), RangeError)
})

test('scheduled start does not drift by the time spent collecting data', () => {
  const start = 1798578400677
  let slot = start
  for (const elapsed of [50, 15000, 54999, 55000, 1000]) {
    const next = nextSlot(slot, slot + elapsed, 300)
    assert.equal(next, slot + 300000)
    slot = next
  }
  assert.equal(slot, start + 1500000)
  assert.equal(nextSlot(start, start + 55000, 60), start + 60000)
})

test('overruns skip missed slots without retry bursts', () => {
  const start = 1798578400677
  assert.equal(nextSlot(start, start, 300), start + 300000)
  assert.equal(nextSlot(start, start + 300000, 300), start + 300000)
  assert.equal(nextSlot(start, start + 300001, 300), start + 600000)
  assert.equal(nextSlot(start, start + 1234567, 300), start + 1500000)
  assert.equal(nextSlot(start, start + 125000, 60), start + 180000)
})

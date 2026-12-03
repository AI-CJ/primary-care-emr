import assert from 'node:assert/strict'
import test from 'node:test'
import { localDate } from '../src/date.ts'

test('clinical date limits follow the local calendar across midnight', () => {
  const original = process.env.TZ
  try {
    process.env.TZ = 'America/New_York'
    assert.equal(localDate(new Date('2026-12-04T04:59:59Z')), '2026-12-03')
    assert.equal(localDate(new Date('2026-12-04T05:00:00Z')), '2026-12-04')
    process.env.TZ = 'Asia/Tokyo'
    assert.equal(localDate(new Date('2026-12-03T14:59:59Z')), '2026-12-03')
    assert.equal(localDate(new Date('2026-12-03T15:00:00Z')), '2026-12-04')
  } finally {
    if (original === undefined) delete process.env.TZ
    else process.env.TZ = original
  }
})

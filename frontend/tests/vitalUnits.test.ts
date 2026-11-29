import assert from 'node:assert/strict'
import test from 'node:test'
import { CM_PER_INCH, KG_PER_POUND, displayMeasurement, storedMeasurement } from '../src/vitalUnits.ts'

test('height and weight round-trip through the metric API', () => {
  for (const [entered, factor] of [[70.25, CM_PER_INCH], [185.5, KG_PER_POUND]]) {
    assert.equal(displayMeasurement(storedMeasurement(entered, factor)!, factor), entered)
    assert.equal(storedMeasurement(null, factor, 80), null)
  }
  assert.equal(storedMeasurement(70, CM_PER_INCH), 177.8)
  assert.equal(storedMeasurement(100, KG_PER_POUND), 45.359237)
})

test('saving a pre-existing rounded reading preserves the original value', () => {
  const original = 83.51234
  assert.equal(storedMeasurement(displayMeasurement(original, KG_PER_POUND), KG_PER_POUND, original), original)
})

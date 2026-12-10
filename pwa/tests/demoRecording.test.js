import assert from 'node:assert/strict'
import test from 'node:test'
import { DEMO_DURATION_MS, demoSnapshot, recordUpdate } from '../src/components/demoRecording.js'

const startedAt = Date.parse('2026-12-10T18:00:00Z')
const wearable = {
  received_at: '2026-12-10T17:59:55',
  heart_rate_bpm: 71,
  resting_heart_rate_bpm: 62,
  steps: 18,
}
const baseline = demoSnapshot(wearable)
const recording = { startedAt, baseline, samples: [] }

test('repeated polls and a live reading from before the demo are skipped', () => {
  const oldHeart = demoSnapshot(wearable, { recorded_at: '2026-12-10T17:59:58Z', heart_rate_bpm: 75 })
  assert.strictEqual(recordUpdate(recording, baseline, startedAt + 5_000), recording)
  assert.strictEqual(recordUpdate(recording, oldHeart, startedAt + 5_000), recording)
})

test('records new batch, heart rate, and step updates once each', () => {
  const batch = { ...wearable, received_at: '2026-12-10T18:00:10', resting_heart_rate_bpm: 61 }
  const live = { recorded_at: '2026-12-10T18:00:18Z', heart_rate_bpm: 82 }
  const afterBatch = recordUpdate(recording, demoSnapshot(batch), startedAt + 12_000)
  const afterLive = recordUpdate(afterBatch, demoSnapshot(batch, live), startedAt + 20_000)
  const afterSteps = recordUpdate(afterLive, demoSnapshot({ ...batch, steps: 0 }), startedAt + 30_000)
  assert.deepEqual(afterSteps.samples.map(({ elapsed, heartRate, restingHeartRate, steps }) => (
    [elapsed, heartRate, restingHeartRate, steps]
  )), [[12_000, 71, 61, 18], [20_000, 82, 61, 18], [30_000, 71, 61, 0]])
  assert.strictEqual(recordUpdate(afterSteps, demoSnapshot({ ...batch, steps: 0 }, live), startedAt + 35_000), afterSteps)
})

test('keeps recorded values after saving and stops at two minutes', () => {
  const snapshot = demoSnapshot({ ...wearable, steps: 24 })
  const beforeEnd = recordUpdate(recording, snapshot, startedAt + DEMO_DURATION_MS - 1)
  const restored = JSON.parse(JSON.stringify(beforeEnd))
  assert.equal(restored.samples[0].steps, 24)
  assert.strictEqual(recordUpdate(restored, { ...snapshot, steps: 30 }, startedAt + DEMO_DURATION_MS), restored)
})

import assert from 'node:assert/strict'
import test from 'node:test'
import { DEMO_DURATION_MS, demoSnapshot, recordUpdate } from '../src/components/demoRecording.js'

const startedAt = Date.parse('2026-12-10T18:00:00Z')
const wearable = {
  received_at: '2026-12-10T17:59:55',
  heart_rate_bpm: 71,
  heart_rate_timestamp: '2026-12-10T17:59:53',
  resting_heart_rate_bpm: 62,
  steps: 18,
}
const snapshotAt = (batch, live, seconds = 0) => demoSnapshot(batch, live, startedAt + seconds * 1000)
const baseline = snapshotAt(wearable)
const recording = { startedAt, baseline, samples: [] }

test('repeated polls and a live reading from before the demo are skipped', () => {
  const oldHeart = snapshotAt(wearable, { recorded_at: '2026-12-10T17:59:58Z', heart_rate_bpm: 75 }, 5)
  assert.strictEqual(recordUpdate(recording, baseline, startedAt + 5_000), recording)
  assert.strictEqual(recordUpdate(recording, oldHeart, startedAt + 5_000), recording)
})

test('records new batch, heart rate, and step updates once each', () => {
  const batch = { ...wearable, received_at: '2026-12-10T18:00:10', resting_heart_rate_bpm: 61 }
  const live = { recorded_at: '2026-12-10T18:00:18Z', heart_rate_bpm: 82 }
  const afterBatch = recordUpdate(recording, snapshotAt(batch, null, 12), startedAt + 12_000)
  const afterLive = recordUpdate(afterBatch, snapshotAt(batch, live, 20), startedAt + 20_000)
  const afterSteps = recordUpdate(afterLive, snapshotAt({ ...batch, steps: 0 }, null, 30), startedAt + 30_000)
  assert.deepEqual(afterSteps.samples.map(({ elapsed, heartRate, restingHeartRate, steps }) => (
    [elapsed, heartRate, restingHeartRate, steps]
  )), [[12_000, 71, 61, 18], [20_000, 82, 61, 18], [30_000, 71, 61, 0]])
  assert.strictEqual(recordUpdate(afterSteps, snapshotAt({ ...batch, steps: 0 }, live, 35), startedAt + 35_000), afterSteps)
})

test('keeps recorded values after saving and stops at two minutes', () => {
  const snapshot = snapshotAt({ ...wearable, steps: 24 }, null, 119)
  const beforeEnd = recordUpdate(recording, snapshot, startedAt + DEMO_DURATION_MS - 1)
  const restored = JSON.parse(JSON.stringify(beforeEnd))
  assert.equal(restored.samples[0].steps, 24)
  assert.strictEqual(recordUpdate(restored, { ...snapshot, steps: 30 }, startedAt + DEMO_DURATION_MS), restored)
})

test('new step uploads do not present an old heart rate as current', () => {
  const oldBatch = { ...wearable, heart_rate_bpm: 78, heart_rate_timestamp: '2026-12-10T06:59:53' }
  const live = { heart_rate_bpm: 91, recorded_at: '2026-12-10T18:00:05Z' }
  assert.equal(snapshotAt(oldBatch).heartRate, null)
  assert.equal(snapshotAt(oldBatch, live, 10).heartRate, 91)
  const stepsOnly = snapshotAt({ ...oldBatch, steps: 28 }, live, 40)
  assert.equal(stepsOnly.heartRate, null)
  assert.equal(stepsOnly.restingHeartRate, 62)
  assert.equal(stepsOnly.steps, 28)
})

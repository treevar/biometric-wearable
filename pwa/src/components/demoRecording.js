export const DEMO_DURATION_MS = 120_000
const LIVE_HEART_RATE_MAX_AGE_MS = 30_000
const BATCH_HEART_RATE_MAX_AGE_MS = 90_000

function timestamp(value) {
  if (!value) return 0
  const utc = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : value + 'Z'
  return Date.parse(utc) || 0
}

export function demoSnapshot(wearable, liveBpm, now = Date.now()) {
  const liveAt = timestamp(liveBpm?.recorded_at)
  const batchHeartAt = timestamp(wearable?.heart_rate_timestamp)
  const liveHeartRate = liveBpm?.heart_rate_bpm != null && liveAt + LIVE_HEART_RATE_MAX_AGE_MS > now
  const heartExpiresAt = liveHeartRate
    ? liveAt + LIVE_HEART_RATE_MAX_AGE_MS
    : batchHeartAt + BATCH_HEART_RATE_MAX_AGE_MS
  const heartRate = liveHeartRate ? liveBpm.heart_rate_bpm : wearable?.heart_rate_bpm

  return {
    uploadAt: timestamp(wearable?.received_at),
    liveAt,
    liveHeartRate,
    heartRate: heartExpiresAt > now ? heartRate ?? null : null,
    heartExpiresAt,
    restingHeartRate: wearable?.resting_heart_rate_bpm ?? null,
    steps: wearable?.steps ?? null,
  }
}

export function recordUpdate(recording, snapshot, now) {
  const elapsed = now - recording.startedAt
  if (elapsed < 0 || elapsed >= DEMO_DURATION_MS) return recording

  const previous = recording.samples.at(-1) ?? recording.baseline
  if (snapshot.uploadAt < previous.uploadAt) return recording
  const newUpload = snapshot.uploadAt > previous.uploadAt
  const newHeartRate = snapshot.liveAt >= recording.startedAt && snapshot.liveAt > previous.liveAt
  const newSteps = snapshot.steps != null && snapshot.steps !== previous.steps
  if (!newUpload && !newHeartRate && !newSteps) return recording
  if (snapshot.heartRate == null && snapshot.restingHeartRate == null && snapshot.steps == null) {
    return recording
  }

  const sample = { ...snapshot, elapsed, liveAt: Math.max(snapshot.liveAt, previous.liveAt) }
  return { ...recording, samples: [...recording.samples, sample] }
}

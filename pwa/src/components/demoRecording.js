export const DEMO_DURATION_MS = 120_000
const LIVE_HEART_RATE_MAX_AGE_MS = 30_000

function timestamp(value) {
  if (!value) return 0
  const utc = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : value + 'Z'
  return Date.parse(utc) || 0
}

export function demoSnapshot(wearable, liveBpm, now = Date.now()) {
  const liveAt = timestamp(liveBpm?.recorded_at)
  const heartExpiresAt = liveAt ? liveAt + LIVE_HEART_RATE_MAX_AGE_MS : 0

  return {
    uploadAt: timestamp(wearable?.received_at),
    liveAt,
    heartRate: heartExpiresAt > now ? liveBpm?.heart_rate_bpm ?? null : null,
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

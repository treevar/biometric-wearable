import { demoSnapshot } from './demoRecording.js'

const CHECK_INTERVAL_MS = 5_000
const WATCH_WAIT_MS = 75_000
const RECENT_BATCH_MS = 90_000
const REQUEST_TIMEOUT_MS = 10_000

export const OFFLINE_MESSAGE = 'This device is offline. Connect to Wi-Fi or mobile data and try again.'
const WATCH_MESSAGE = 'No new readings from the watch. Check that it’s powered on and connected to Wi-Fi, then try again.'
const SERVER_MESSAGE = 'Wristly couldn’t reach the server. Check your internet connection and try again.'

async function readJson(response) {
  try {
    return await response.json()
  } catch {
    throw new Error('The server returned unreadable watch data. Try again in a moment.')
  }
}

async function loadReadings(apiBaseUrl, signal) {
  const controller = new AbortController()
  const cancelRequest = () => controller.abort()
  signal.addEventListener('abort', cancelRequest, { once: true })
  const timer = setTimeout(cancelRequest, REQUEST_TIMEOUT_MS)

  async function get(path) {
    try {
      return await fetch(apiBaseUrl + path, { signal: controller.signal, cache: 'no-store' })
    } catch {
      throw new Error(navigator.onLine === false ? OFFLINE_MESSAGE : SERVER_MESSAGE)
    }
  }

  try {
    const response = await get('/api/readings/latest')
    if (response.status === 401 || response.status === 403) {
      throw new Error('Connect Google in Profile to access your watch.')
    }
    if (response.status === 404) {
      throw new Error('Wristly hasn’t received any readings from your watch. Check its power and Wi-Fi, then try again.')
    }
    if (!response.ok) throw new Error('The server couldn’t load watch readings. Try again in a moment.')
    const wearable = await readJson(response)
    if (!wearable?.device_id) throw new Error('Wristly couldn’t find your watch. Check its connection and try again.')

    const liveResponse = await get('/api/readings/live_bpm?device_id=' + encodeURIComponent(wearable.device_id))
    if (liveResponse.status === 401 || liveResponse.status === 403) {
      throw new Error('Connect Google in Profile to access your watch.')
    }
    if (!liveResponse.ok) throw new Error('The server couldn’t load live heart rate. Try again in a moment.')
    const liveBpm = liveResponse.status === 204 ? null : await readJson(liveResponse)
    return { deviceId: wearable.device_id, snapshot: demoSnapshot(wearable, liveBpm) }
  } finally {
    clearTimeout(timer)
    signal.removeEventListener('abort', cancelRequest)
  }
}

export async function checkDemoConnection(apiBaseUrl, signal, onWaiting) {
  if (navigator.onLine === false) throw new Error(OFFLINE_MESSAGE)
  const checkedAt = Date.now()
  const initial = await loadReadings(apiBaseUrl, signal)
  if (signal.aborted) throw signal.reason
  if (Date.now() - initial.snapshot.uploadAt > RECENT_BATCH_MS && !initial.snapshot.liveAt) {
    throw new Error(WATCH_MESSAGE)
  }

  onWaiting()
  const deadline = Date.now() + WATCH_WAIT_MS
  let receivedUpdate = false
  while (Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, CHECK_INTERVAL_MS))
    if (signal.aborted) throw signal.reason
    if (navigator.onLine === false) throw new Error(OFFLINE_MESSAGE)
    const current = await loadReadings(apiBaseUrl, signal)
    if (current.deviceId !== initial.deviceId) {
      throw new Error('The connected watch changed. Start the demo again.')
    }
    const { uploadAt, liveAt, heartRate, restingHeartRate, steps } = current.snapshot
    const newLiveReading = liveAt >= checkedAt && liveAt > initial.snapshot.liveAt
    const newReading = uploadAt > initial.snapshot.uploadAt || newLiveReading
    receivedUpdate ||= newReading
    if (newReading && [heartRate, restingHeartRate, steps].some(value => value != null)) {
      return current
    }
  }
  if (receivedUpdate) {
    throw new Error('The watch connected, but no demo metrics came through. Adjust the watch on your wrist and try again.')
  }
  throw new Error(WATCH_MESSAGE)
}

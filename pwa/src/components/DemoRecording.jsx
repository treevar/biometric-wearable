import { useEffect, useRef, useState } from 'react'
import { DEMO_DURATION_MS, demoSnapshot, recordUpdate } from './demoRecording.js'
import { checkDemoConnection, OFFLINE_MESSAGE } from './demoConnection.js'

function readRecording(key) {
  if (!key) return null
  try {
    const saved = JSON.parse(localStorage.getItem(key))
    if (Number.isFinite(saved?.startedAt) && saved.baseline && Array.isArray(saved.samples)) {
      return saved
    }
  } catch {
    // A demo can still run when browser storage is unavailable.
  }
  return null
}

function formatTime(seconds) {
  const minutes = Math.floor(seconds / 60)
  return minutes + ':' + String(seconds % 60).padStart(2, '0')
}

const metrics = [
  { key: 'heartRate', label: 'Live heart rate', unit: 'BPM' },
  { key: 'restingHeartRate', label: 'Est. resting heart rate', unit: 'BPM' },
  { key: 'steps', label: 'Steps' },
]

export default function DemoRecording({ wearable, liveBpm, apiBaseUrl, hidden, wearableError }) {
  const storageKey = wearable?.device_id ? 'wristly-demo:' + wearable.device_id : null
  const [recording, setRecording] = useState(() => readRecording(storageKey))
  const [now, setNow] = useState(Date.now)
  const [saveFailed, setSaveFailed] = useState(false)
  const [checking, setChecking] = useState('')
  const [connectionError, setConnectionError] = useState('')
  const [offline, setOffline] = useState(() => navigator.onLine === false)
  const connectionCheck = useRef(null)
  const remaining = recording ? Math.max(0, recording.startedAt + DEMO_DURATION_MS - now) : DEMO_DURATION_MS
  const active = Boolean(recording && remaining > 0)
  const samples = recording?.samples ?? []
  const latest = samples.at(-1)
  const current = active ? latest ?? recording.baseline : latest
  const savedLivePulse = current?.liveHeartRate !== false && current?.heartExpiresAt > now ? current.heartRate : null
  const pulse = active ? demoSnapshot(wearable, liveBpm, now).heartRate ?? savedLivePulse : current?.heartRate

  useEffect(() => {
    function updateConnection() {
      const isOffline = navigator.onLine === false
      setOffline(isOffline)
      if (!isOffline) setConnectionError(error => error === OFFLINE_MESSAGE ? '' : error)
      if (isOffline && connectionCheck.current) {
        connectionCheck.current.abort()
        connectionCheck.current = null
        setChecking('')
      }
    }
    window.addEventListener('online', updateConnection)
    window.addEventListener('offline', updateConnection)
    return () => {
      window.removeEventListener('online', updateConnection)
      window.removeEventListener('offline', updateConnection)
      connectionCheck.current?.abort()
    }
  }, [])

  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(timer)
  }, [active])

  useEffect(() => {
    if (!active) return
    const snapshot = demoSnapshot(wearable, liveBpm)
    const receivedAt = Date.now()
    setRecording(current => recordUpdate(current, snapshot, receivedAt))
  }, [active, wearable, liveBpm])

  useEffect(() => {
    if (!recording || !storageKey) return
    try {
      localStorage.setItem(storageKey, JSON.stringify(recording))
      setSaveFailed(false)
    } catch {
      setSaveFailed(true)
    }
  }, [recording, storageKey])

  async function start() {
    if (connectionCheck.current || active || !storageKey) return
    setConnectionError('')
    const check = new AbortController()
    connectionCheck.current = check
    setChecking('Checking your connection…')
    try {
      const ready = await checkDemoConnection(apiBaseUrl, check.signal, () => {
        setChecking('Waiting for a new watch reading before starting…')
      })
      if (check.signal.aborted) return
      if (ready.deviceId !== wearable.device_id) {
        throw new Error('The connected watch changed. Start the demo again.')
      }
      const startedAt = Date.now()
      setNow(startedAt)
      setRecording({ startedAt, liveBpmOnly: true, baseline: ready.snapshot, samples: [] })
    } catch (error) {
      if (!check.signal.aborted) setConnectionError(error.message)
    } finally {
      if (connectionCheck.current === check) {
        connectionCheck.current = null
        setChecking('')
      }
    }
  }

  let status = 'Record two minutes of wearable data.'
  if (!storageKey) status = wearableError || 'Checking for your wearable…'
  if (active) status = samples.length ? 'Recording · Keep Wristly open' : 'Recording · Waiting for new wearable data'
  if (recording && !active) status = samples.length ? 'Recording complete' : 'Recording complete · No new readings received'
  if (checking) status = checking
  if (connectionError) status = connectionError
  if (offline) status = OFFLINE_MESSAGE

  return (
    <section className="demo-card panel" aria-labelledby="demo-title" hidden={hidden}>
      <div className="demo-heading">
        <div>
          <h2 id="demo-title">Wearable demo</h2>
          <p role="status">{status}</p>
        </div>
        {recording && <span className="demo-timer" role="timer" aria-label="Time remaining">{formatTime(Math.ceil(remaining / 1000))}</span>}
      </div>
      {current && (
        <div className="wearable-values demo-values" aria-label={active ? 'Latest demo values' : 'Final recorded values'}>
          {metrics.map(({ key, label, unit }) => (
            <div key={key}>
              <strong>{(key === 'heartRate' ? pulse : current[key])?.toLocaleString() ?? '—'}</strong>
              <span>{key === 'heartRate' && !active && !recording.liveBpmOnly ? 'Heart rate' : label}{unit && ' (' + unit + ')'}</span>
            </div>
          ))}
        </div>
      )}
      {active && pulse == null && <p>Waiting for live heart rate. Keep the sensor snug and still.</p>}
      {samples.length > 0 && (
        <details className="demo-history">
          <summary>Recorded updates ({samples.length})</summary>
          <table>
            <thead><tr><th scope="col">Elapsed</th><th scope="col">{recording.liveBpmOnly ? 'Live BPM' : 'Heart BPM'}</th><th scope="col">Resting BPM</th><th scope="col">Steps</th></tr></thead>
            <tbody>
              {samples.map(({ elapsed, heartRate, restingHeartRate, steps }, index) => (
                <tr key={index}>
                  <th scope="row">{formatTime(Math.floor(elapsed / 1000))}</th>
                  <td>{heartRate ?? '—'}</td><td>{restingHeartRate ?? '—'}</td><td>{steps ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
      {saveFailed && <p role="status">Browser storage is unavailable. Keep this page open to view the recording.</p>}
      <button type="button" className="primary-button" onClick={start} disabled={!storageKey || active || Boolean(checking) || offline}>
        {active ? 'Recording…' : checking ? 'Checking connection…' : 'Start demo'}
      </button>
      {recording && !active && !saveFailed && <p>Starting a new demo replaces this recording.</p>}
    </section>
  )
}

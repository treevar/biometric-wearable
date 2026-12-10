import { useEffect, useRef, useState } from 'react'
import DemoRecording from '../components/DemoRecording.jsx'
import { demoSnapshot } from '../components/demoRecording.js'
import ShowcaseSteps from '../components/ShowcaseSteps.jsx'
import './Dashboard.css'

const asset = name => `/design/${name}.svg`
const sameOriginApi = import.meta.env.VITE_SAME_ORIGIN_API === 'true'
const apiBaseUrl = sameOriginApi
  ? ''
  : import.meta.env.VITE_API_BASE_URL || 'https://biowear-api-ehdvaddmdgd3bxa8.canadacentral-01.azurewebsites.net'
const liveDeviceOverride = import.meta.env.DEV ? import.meta.env.VITE_LIVE_DEVICE_ID?.trim() : ''
const days = ['Thu', 'Fri', 'Sat', 'Sun', 'Mon', 'Tue', 'Wed']
const sleep = [78, 82, 76, 88, 85, 80, 84]
const fatigue = [50, 35, 40, 32, 25, 25, 32]
const navigation = [['Today', 'imgFrame4'], ['Trends', 'imgFrame5'], ['Profile', 'imgFrame7']]
const loadLevels = {
  high: { label: 'High mental load' },
  moderate: { label: 'Moderate mental load' },
  low: { label: 'Low mental load' },
}
function readStored(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback } catch { return fallback }
}

function eventLoadLevel(name) {
  if (/\b[A-Z]{2,4}-\d{3}\b/.test(name)) return 'high'
  if (/soccer|practice|workout|walk|rest/i.test(name)) return 'low'
  return 'moderate'
}

function dateKey(value) {
  const date = typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00`) : new Date(value)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

function ScoreCard({ title, score, isSleep, onTrends }) {
  const available = Number.isFinite(score)
  const level = !available ? 'unknown' : (isSleep ? score >= 80 : score <= 35) ? 'good' : (isSleep ? score >= 60 : score <= 65) ? 'fair' : 'poor'
  const status = !available ? 'No data' : isSleep ? { good: 'Good', fair: 'Fair', poor: 'Poor' }[level] : { good: 'Low', fair: 'Moderate', poor: 'High' }[level]
  return <article className="score-card" aria-label={available ? `${title}: ${score} out of 100, ${status}` : `${title}: no data for this day`}>
    <div className={`score-ring score-${level}`}>
      <svg viewBox="0 0 144 144" aria-hidden="true"><circle className="ring-track" cx="72" cy="72" r="65" /><circle className="ring-progress" cx="72" cy="72" r="65" pathLength="100" strokeDasharray={`${available ? Math.max(0, Math.min(100, score)) : 0} 100`} /></svg>
      <div className="score-number">{available ? score : '—'}<span>/100</span></div>
    </div>
    <button className="score-link" onClick={onTrends}>{title}<span aria-hidden="true">›</span></button>
    <p className={`score-status score-${level}`}>{status}</p>
    {isSleep ? <div className="score-detail"><strong>{available ? '7h 42m' : '—'}</strong></div> : <p className="fatigue-note">Lower is better</p>}
  </article>
}

function WeeklyChart({ metric, setMetric }) {
  const values = metric === 'Sleep' ? sleep : fatigue
  return <section className="week-card panel" id="weekly-trends" aria-labelledby="week-title">
    <div className="week-heading"><h2 id="week-title">Your week</h2><div className="metric-tabs" aria-label="Trend metric">
      {['Sleep', 'Mental fatigue'].map(label => <button key={label} aria-pressed={metric === label} onClick={() => setMetric(label)}>{label}</button>)}
    </div></div>
    <div className="chart-plot" role="img" aria-label={`${metric} scores: ${days.map((day, i) => `${day} ${values[i]}`).join(', ')}`}>
      {metric === 'Sleep' ? <img className="trend-line" src={asset('imgTrendLine')} alt="" /> : <svg className="dynamic-trend" viewBox="0 0 322 70" preserveAspectRatio="none" aria-hidden="true"><polyline points={values.map((value, i) => `${14 + i * 49},${48 - value * .5}`).join(' ')} fill="none" stroke="var(--wristly-teal)" strokeWidth="1.5" /></svg>}
      {values.map((value, i) => <div className="chart-point" key={days[i]} style={{ left: `${(14 + i * 49) / 322 * 100}%`, top: metric === 'Sleep' ? 42 - (value - 76) * 1.1 : 48 - value * .5 }}><span className="chart-value">{value}</span><img src={asset('imgEllipse')} alt="" /></div>)}
      <div className="chart-days">{days.map(day => <span key={day}>{day}</span>)}</div>
    </div>
  </section>
}

function HeartRateChart({ readings, loading, error }) {
  const samples = readings.length > 120
    ? readings.filter((_, index) => index % Math.ceil(readings.length / 120) === 0 || index === readings.length - 1)
    : readings
  const values = samples.map(reading => reading.heart_rate_bpm)
  const minimum = values.length ? Math.min(...values) : null
  const maximum = values.length ? Math.max(...values) : null
  const average = values.length ? Math.round(values.reduce((sum, value) => sum + value, 0) / values.length) : null
  const yMin = minimum == null ? 50 : Math.max(20, minimum - 10)
  const yMax = maximum == null ? 120 : Math.min(250, maximum + 10)
  const range = Math.max(1, yMax - yMin)
  const points = samples.map((reading, index) => {
    const x = samples.length === 1 ? 50 : (index / (samples.length - 1)) * 100
    const y = 94 - ((reading.heart_rate_bpm - yMin) / range) * 80
    return `${x},${y}`
  }).join(' ')
  const firstTime = samples[0] ? new Date(samples[0].recorded_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : ''
  const lastTime = samples.at(-1) ? new Date(samples.at(-1).recorded_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : ''

  return <section className="heart-trend-card panel" aria-labelledby="heart-trend-title">
    <div className="heart-trend-heading"><div><h2 id="heart-trend-title">Heart rate</h2><p>Last 24 hours</p></div>
      <div className="heart-summary" aria-label={average == null ? 'No heart-rate summary' : `Average ${average}, range ${minimum} to ${maximum} beats per minute`}>
        <strong>{average ?? '—'}</strong><span>avg BPM</span>
      </div>
    </div>
    {samples.length ? <>
      <div className="heart-chart" role="img" aria-label={`Heart rate from ${minimum} to ${maximum} BPM across ${readings.length} readings`}>
        <span className="heart-axis heart-axis-high">{yMax}</span><span className="heart-axis heart-axis-low">{yMin}</span>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><line x1="0" y1="14" x2="100" y2="14" /><line x1="0" y1="54" x2="100" y2="54" /><line x1="0" y1="94" x2="100" y2="94" /><polyline points={points} /></svg>
      </div>
      <div className="heart-chart-times"><span>{firstTime}</span><span>{lastTime}</span></div>
      <p className="heart-reading-count">{readings.length} saved reading{readings.length === 1 ? '' : 's'} · Range {minimum}–{maximum} BPM</p>
    </> : <p className="heart-chart-empty">{loading ? 'Loading heart-rate history…' : error || 'Run a sensor test to start your heart-rate graph.'}</p>}
  </section>
}

export default function Dashboard() {
  const [selectedDate, setSelectedDate] = useState(() => new Date())
  const [metric, setMetric] = useState('Sleep')
  const [activeTab, setActiveTab] = useState('Today')
  const [modal, setModal] = useState(null)
  const [name, setName] = useState(() => readStored('wristly-name', 'Mansour'))
  const [activities, setActivities] = useState(() => readStored('wristly-activities', []))
  const [storageError, setStorageError] = useState('')
  const [wearable, setWearable] = useState(null)
  const [liveBpm, setLiveBpm] = useState(null)
  const [readingsCheckedAt, setReadingsCheckedAt] = useState(Date.now)
  const [heartRateHistory, setHeartRateHistory] = useState([])
  const [heartRateHistoryError, setHeartRateHistoryError] = useState('')
  const [heartRateHistoryLoading, setHeartRateHistoryLoading] = useState(true)
  const [wearableError, setWearableError] = useState('')
  const [calendarEvents, setCalendarEvents] = useState([])
  const [calendarConnected, setCalendarConnected] = useState(false)
  const [calendarError, setCalendarError] = useState('')
  const [calendarLoading, setCalendarLoading] = useState(true)
  const dialog = useRef(null)
  const addButton = useRef(null)
  useEffect(() => {
    if (modal && !dialog.current.open) dialog.current.showModal()
    if (!modal && dialog.current.open) dialog.current.close()
  }, [modal])
  useEffect(() => {
    const request = new AbortController()
    let loading = false

    async function loadLatestReading() {
      if (loading) return
      loading = true
      try {
        const response = await fetch(`${apiBaseUrl}/api/readings/latest`, {
          signal: request.signal,
          cache: 'no-store',
        })
        if (response.status === 401) {
          setWearable(null)
          throw new Error('Connect Google in Profile to see your wearable data.')
        }
        if (!response.ok) throw new Error('Wearable data is not available yet.')
        const data = await response.json()
        if (!request.signal.aborted) {
          setWearable(data)
          setWearableError('')
        }
      } catch (error) {
        if (!request.signal.aborted) setWearableError(error.message)
      } finally {
        loading = false
        if (!request.signal.aborted) setReadingsCheckedAt(Date.now())
      }
    }

    loadLatestReading()
    const latestInterval = setInterval(loadLatestReading, 15000)
    return () => {
      request.abort()
      clearInterval(latestInterval)
    }
  }, [])
useEffect(() => {
  const deviceId = liveDeviceOverride || wearable?.device_id

  if (!deviceId) return

  let cancelled = false

  async function loadLiveBpm() {
    try {
      const response = await fetch(
        `${apiBaseUrl}/api/readings/live_bpm?device_id=${encodeURIComponent(deviceId)}`
      )

      if (cancelled) return

      if (response.status === 204) {
        setLiveBpm(null)
        return
      }

      if (!response.ok) {
        throw new Error('Live heart rate could not be loaded.')
      }

      const data = await response.json()
      if (!cancelled) setLiveBpm({ ...data, deviceId })
    } catch {
      if (!cancelled) setLiveBpm(null)
    } finally {
      if (!cancelled) setReadingsCheckedAt(Date.now())
    }
  }

  loadLiveBpm()
  const interval = setInterval(loadLiveBpm, 10000)

  return () => {
    cancelled = true
    clearInterval(interval)
  }
}, [wearable?.device_id])

  useEffect(() => {
    const deviceId = liveDeviceOverride || wearable?.device_id
    if (!deviceId) {
      setHeartRateHistoryLoading(false)
      return
    }

    let cancelled = false
    async function loadHeartRateHistory() {
      try {
        const response = await fetch(`${apiBaseUrl}/api/readings/heart_rate/history?device_id=${encodeURIComponent(deviceId)}&hours=24`)
        if (!response.ok) throw new Error()
        const data = await response.json()
        if (!cancelled) {
          setHeartRateHistory(data.readings || [])
          setHeartRateHistoryError('')
          setHeartRateHistoryLoading(false)
        }
      } catch {
        if (!cancelled) {
          setHeartRateHistoryError('Heart-rate history could not be loaded.')
          setHeartRateHistoryLoading(false)
        }
      }
    }

    loadHeartRateHistory()
    const interval = setInterval(loadHeartRateHistory, 10000)
    return () => { cancelled = true; clearInterval(interval) }
  }, [wearable?.device_id])

  useEffect(() => {
    let cancelled = false
    fetch(`${apiBaseUrl}/api/calendar/events`, { credentials: 'include' })
      .then(response => {
        if (response.status === 401 || response.status === 404) return null
        if (!response.ok) throw new Error()
        return response.json()
      })
      .then(data => {
        if (cancelled) return
        if (data) {
          setCalendarEvents(data.events)
          setCalendarConnected(true)
        }
        setCalendarLoading(false)
      })
      .catch(() => {
        if (!cancelled) {
          setCalendarError('Calendar events could not be loaded.')
          setCalendarLoading(false)
        }
      })
    return () => { cancelled = true }
  }, [])
  function connectCalendar() {
    window.location.assign(`${apiBaseUrl}/api/calendar/connect`)
  }
  const selectedKey = dateKey(selectedDate)
  const viewingToday = selectedKey === dateKey(new Date())
  const dayLabel = viewingToday ? 'Today' : selectedDate.toLocaleDateString([], { month: 'short', day: 'numeric' })
  const displayedLiveBpm = liveBpm?.deviceId === (liveDeviceOverride || wearable?.device_id) ? liveBpm : null
  const pulse = demoSnapshot(liveDeviceOverride ? null : wearable, displayedLiveBpm, readingsCheckedAt)
  const todaySchedule = [
    ...calendarEvents.filter(event => event.start && dateKey(event.start) === selectedKey).map(event => ({ ...event, level: eventLoadLevel(event.name) })),
    ...activities.filter(activity => activity.date === selectedKey).map(activity => ({ name: `${activity.type} · ${activity.minutes} min`, start: `${activity.date}T12:00:00`, manual: true, level: activity.load || 'moderate' })),
  ].sort((a, b) => Number(a.manual || false) - Number(b.manual || false) || new Date(a.start) - new Date(b.start))
  function changeDay(offset) {
    setSelectedDate(current => { const next = new Date(current); next.setDate(next.getDate() + offset); return next })
  }
  function saveActivity(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const next = [...activities, { id: Date.now(), type: data.get('type'), minutes: Number(data.get('minutes')), date: data.get('date'), notes: data.get('notes').trim() }]
    try { localStorage.setItem('wristly-activities', JSON.stringify(next)) } catch { setStorageError('This browser could not save the activity. Please try again.'); return }
    setActivities(next); setStorageError(''); setModal(null); addButton.current.focus()
  }
  function navigate(label) {
    setActiveTab(label)
    if (label === 'Today') { setSelectedDate(new Date()); document.querySelector('.dashboard-scroll').scrollTo({ top: 0, behavior: 'smooth' }) }
    else if (label === 'Profile') setModal(label)
  }
  return <div className="dashboard">
    <div className="dashboard-scroll">
      <header className="dashboard-header">
        <div className="day-selector" aria-label="Choose day"><button aria-label="Previous day" onClick={() => changeDay(-1)}>‹</button><button className="selected-day" onClick={() => setSelectedDate(new Date())} aria-label={`${dayLabel}, return to today`}>{dayLabel}</button><button aria-label="Next day" onClick={() => changeDay(1)}>›</button></div>
        <button className={`device-indicator ${wearable ? 'is-connected' : ''}`} onClick={() => setModal('Profile')} aria-label={`Wearable ${wearable ? 'connected' : 'waiting'}, battery ${wearable?.battery_percent != null ? `${Math.round(wearable.battery_percent)} percent` : 'unavailable'}. Open profile`}><span>{wearable?.battery_percent != null ? `${Math.round(wearable.battery_percent)}%` : '—'}</span><img src={asset('imgFrame6')} alt="" /><i /></button>
      </header>
      <main className="dashboard-content">
        {activeTab !== 'Trends' ? <>
        <div className="scores-grid">
          <ScoreCard title="Sleep score" score={viewingToday ? 84 : null} isSleep onTrends={() => { setMetric('Sleep'); setActiveTab('Trends') }} />
          <ScoreCard title="Mental fatigue" score={viewingToday ? 32 : null} onTrends={() => { setMetric('Mental fatigue'); setActiveTab('Trends') }} />
        </div>
        <div className="score-legend" aria-label="Score status"><span><i className="good" />Good</span><span><i className="fair" />Fair</span><span><i className="poor" />Poor</span></div>
        {viewingToday && <p className="score-sample-note">Sample sleep and fatigue scores</p>}
        <section className="wearable-card panel" aria-live="polite">
          <h2>Latest wearable data</h2>
          <div className="wearable-values">
            <div><strong>{pulse.heartRate ?? '—'}</strong><span>{pulse.liveHeartRate ? 'Live heart rate (BPM)' : 'Heart rate (BPM)'}</span></div>
            <div><strong>{wearable?.resting_heart_rate_bpm ?? '—'}</strong><span>Estimated resting<br />heart rate (BPM)</span>{wearable?.resting_heart_rate_bpm != null && <span>24-hour estimate</span>}</div>
            <ShowcaseSteps savedSteps={wearable?.steps} />
          </div>
          {!wearable && <p className="wearable-message">{wearableError || 'Loading wearable data…'}</p>}
          {wearable && pulse.heartRate == null && <p className="wearable-message">No recent heart-rate reading. Keep the sensor snug and still.</p>}
        </section>
        <section className="schedule-card panel" aria-live="polite">
          <div className="schedule-heading"><h2>{viewingToday ? "Today's schedule" : `${dayLabel} schedule`}</h2><p>Mental load by activity</p></div>
          {calendarLoading ? <p className="calendar-message">Checking your calendar…</p> : todaySchedule.length ? <ul className="schedule-list">{todaySchedule.map((event, index) => {
            const level = event.level
            return <li className={`schedule-event load-${level}`} key={`${event.start}-${index}`} aria-label={`${event.name}, ${loadLevels[level].label}`}><time dateTime={event.start}>{event.manual ? 'Manual activity' : /^\d{4}-\d{2}-\d{2}$/.test(event.start) ? 'All day' : new Date(event.start).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</time><strong>{event.name}</strong></li>
          })}</ul> : <p className="calendar-message">{calendarError || (calendarConnected ? 'No events scheduled for today.' : 'Connect Google Calendar from Profile to see today’s schedule.')}</p>}
          <div className="schedule-legend" aria-label="Mental load levels">{Object.entries(loadLevels).map(([level, { label }]) => <span key={level}><i className={`legend-dot load-${level}`} />{label}</span>)}</div>
          <p className="sample-note">Estimated load · Based on activity type</p>
          {!viewingToday && <p className="sample-note">Showing loaded calendar events. Earlier events may be unavailable.</p>}
        </section>
        </> : <div className="trends-page"><h1>Trends</h1><HeartRateChart readings={heartRateHistory} loading={heartRateHistoryLoading} error={heartRateHistoryError} /><WeeklyChart metric={metric} setMetric={setMetric} /><p className="local-note">Heart rate uses saved sensor readings. Sleep and fatigue scores are examples until their algorithms are connected.</p></div>}
        <DemoRecording
          key={wearable?.device_id ?? ''}
          wearable={wearable}
          liveBpm={liveBpm?.deviceId === wearable?.device_id ? liveBpm : null}
          apiBaseUrl={apiBaseUrl}
          wearableError={wearableError}
          hidden={!viewingToday || activeTab === 'Trends'}
        />
      </main>
    </div>
    <button className="add-activity" ref={addButton} aria-label="Add activity manually" onClick={() => { setStorageError(''); setModal('Activity') }}><img src={asset('imgFrame8')} alt="" /></button>
    <nav className="bottom-navigation" aria-label="Main navigation">{navigation.map(([label, icon]) => <button key={label} onClick={() => navigate(label)} aria-current={activeTab === label ? 'page' : undefined}><img src={asset(icon)} alt="" /><span>{label}</span></button>)}</nav>
    <dialog className="dashboard-dialog" ref={dialog} onCancel={() => setModal(null)} onClose={() => { setModal(null); if (activeTab === 'Profile') setActiveTab('Today') }}>
      <div className="dialog-heading"><h2>{modal === 'Activity' ? 'Add activity' : modal}</h2><button type="button" aria-label="Close" onClick={() => setModal(null)}>×</button></div>
      {modal === 'Activity' && <form onSubmit={saveActivity}><label>Activity<select name="type" defaultValue="Walk"><option>Walk</option><option>Workout</option><option>Study</option><option>Work</option><option>Rest</option><option>Other</option></select></label><label>Duration (minutes)<input name="minutes" type="number" min="1" max="1440" required defaultValue="20" /></label><label>Date<input name="date" type="date" required defaultValue={selectedKey} /></label><label>Notes (optional)<textarea name="notes" maxLength="500" rows="3" /></label>{storageError && <p role="alert">{storageError}</p>}<p className="local-note">Saved on this device only.</p><button className="primary-button" type="submit">Save activity</button></form>}
      {modal === 'Profile' && <div className="profile-content">
        <form onSubmit={event => { event.preventDefault(); const value = new FormData(event.currentTarget).get('name').trim(); if (!value) return; try { localStorage.setItem('wristly-name', JSON.stringify(value)) } catch { return } setName(value) }}><label>Your name<input name="name" required maxLength="24" defaultValue={name} /></label><button className="primary-button">Save name</button></form>
        <section className="profile-section" aria-labelledby="device-settings-title">
          <div className="profile-section-heading"><div><h3 id="device-settings-title">Device</h3><p>Your connected wearable</p></div><span className={`status-badge ${wearable ? 'is-connected' : ''}`}>● {wearable ? 'Connected' : 'Waiting'}</span></div>
          <dl><div><dt>Device</dt><dd>{wearable?.device_id ?? '--'}</dd></div><div><dt>Battery</dt><dd>{wearable?.battery_percent != null ? `${Math.round(wearable.battery_percent)}%` : '--'}</dd></div></dl>
          <p className="local-note">{wearable ? 'Showing the latest upload saved by the backend.' : 'Run the mock wearable to send an upload.'}</p>
        </section>
        <section className="profile-section" aria-labelledby="calendar-settings-title">
          <div className="profile-section-heading"><div><h3 id="calendar-settings-title">Google Calendar</h3><p>Used to show your upcoming schedule</p></div><span className={`status-badge ${calendarConnected ? 'is-connected' : ''}`}>● {calendarConnected ? 'Connected' : 'Not connected'}</span></div>
          {calendarError && !calendarConnected && <p className="local-note">{calendarError}</p>}
          <button className="secondary-button" type="button" onClick={connectCalendar}>{calendarConnected ? 'Reconnect calendar' : 'Connect calendar'}</button>
        </section>
      </div>}
    </dialog>
  </div>
}

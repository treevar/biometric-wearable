import { useEffect, useRef, useState } from 'react'
import './Dashboard.css'

const asset = name => `/design/${name}.svg`
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'https://biowear-api-ehdvaddmdgd3bxa8.canadacentral-01.azurewebsites.net'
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

function isToday(value) {
  const eventDate = new Date(value)
  const today = new Date()
  return eventDate.getFullYear() === today.getFullYear() && eventDate.getMonth() === today.getMonth() && eventDate.getDate() === today.getDate()
}

function ScoreCard({ title, icon, score, status, progress, isSleep }) {
  return <article className="score-card" aria-label={`${title}: ${score} out of 100, ${status}`}>
    <div className="score-heading"><img src={asset(icon)} alt="" /><h2>{title}</h2></div>
    <div className="score-ring">
      <img className="ring-track" src={asset('imgScoreRingTrack')} alt="" />
      <img className={`ring-progress ${isSleep ? '' : 'fatigue-progress'}`} src={asset(progress)} alt="" />
      <div className="score-number">{score}<span>/100</span></div>
    </div>
    <p className="score-status">{status}</p>
    {isSleep ? <div className="score-detail"><strong>7h 42m</strong><span>Total sleep duration</span></div> : <p className="fatigue-note">Lower is better</p>}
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

export default function Dashboard() {
  const [metric, setMetric] = useState('Sleep')
  const [activeTab, setActiveTab] = useState('Today')
  const [modal, setModal] = useState(null)
  const [name, setName] = useState(() => readStored('wristly-name', 'Mansour'))
  const [activities, setActivities] = useState(() => readStored('wristly-activities', []))
  const [storageError, setStorageError] = useState('')
  const [wearable, setWearable] = useState(null)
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
    let cancelled = false
    fetch(`${apiBaseUrl}/api/readings/latest`)
      .then(response => {
        if (!response.ok) throw new Error('Wearable data is not available yet.')
        return response.json()
      })
      .then(data => { if (!cancelled) setWearable(data) })
      .catch(() => { if (!cancelled) setWearableError('Run the mock wearable to load current data.') })
    return () => { cancelled = true }
  }, [])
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
  const todaySchedule = calendarEvents.filter(event => isToday(event.start))
  function saveActivity(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const next = [...activities, { id: Date.now(), type: data.get('type'), minutes: Number(data.get('minutes')), date: data.get('date'), notes: data.get('notes').trim() }]
    try { localStorage.setItem('wristly-activities', JSON.stringify(next)) } catch { setStorageError('This browser could not save the activity. Please try again.'); return }
    setActivities(next); setStorageError(''); setModal(null); addButton.current.focus()
  }
  function navigate(label) {
    setActiveTab(label)
    if (label === 'Trends') document.getElementById('weekly-trends').scrollIntoView({ behavior: 'smooth', block: 'center' })
    else if (label === 'Today') document.querySelector('.dashboard-scroll').scrollTo({ top: 0, behavior: 'smooth' })
    else setModal(label)
  }
  return <div className="dashboard">
    <div className="dashboard-scroll">
      <header className="dashboard-header">
        <div className="greeting-row"><h1>Hi, {name}</h1><button className="connection-pill" onClick={() => { setActiveTab('Profile'); setModal('Profile') }} aria-label="View wearable in profile"><img src={asset('imgFrame')} alt="" /><span>● {wearable ? 'Connected' : 'Waiting'}</span></button></div>
        <div className="today-row"><strong>Today</strong><span className="wearable-battery" aria-label="Wearable battery"><img src={asset('imgFrame1')} alt="" />{wearable?.battery_percent != null ? `${Math.round(wearable.battery_percent)}%` : '--'}</span></div>
        <p className="dashboard-date">Wed, Oct 7</p>
      </header>
      <main className="dashboard-content">
        <div className="scores-grid">
          <ScoreCard title="Sleep score" icon="imgFrame2" score={84} status="Good" progress="imgScoreProgress84Percent" isSleep />
          <ScoreCard title="Mental fatigue" icon="imgFrame3" score={32} status="Low" progress="imgScoreProgress32Percent" />
        </div>
        <section className="wearable-card panel" aria-live="polite">
          <h2>Latest wearable data</h2>
          {wearable ? <div className="wearable-values">
            <div><strong>{wearable.heart_rate_bpm ?? '--'}</strong><span>Heart rate (BPM)</span></div>
            <div><strong>{wearable.movement_count ?? '--'}</strong><span>Movements</span></div>
            <div><strong>{wearable.movement_level != null ? wearable.movement_level.toFixed(2) : '--'}</strong><span>Movement level</span></div>
          </div> : <p className="wearable-message">{wearableError || 'Loading wearable data…'}</p>}
        </section>
        <section className="schedule-card panel" aria-live="polite">
          <div className="schedule-heading"><h2>Today's schedule</h2><p>Mental load by activity</p></div>
          {calendarLoading ? <p className="calendar-message">Checking your calendar…</p> : todaySchedule.length ? <ul className="schedule-list">{todaySchedule.map((event, index) => {
            const level = eventLoadLevel(event.name)
            return <li className={`schedule-event load-${level}`} key={`${event.start}-${index}`}><time dateTime={event.start}>{new Date(event.start).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</time><strong>{event.name}</strong></li>
          })}</ul> : <p className="calendar-message">{calendarError || (calendarConnected ? 'No events scheduled for today.' : 'Connect Google Calendar from Profile to see today’s schedule.')}</p>}
          <div className="schedule-legend" aria-label="Mental load levels">{Object.entries(loadLevels).map(([level, { label }]) => <span key={level}><i className={`legend-dot load-${level}`} />{label}</span>)}</div>
          <p className="sample-note">Sample load levels</p>
        </section>
        <WeeklyChart metric={metric} setMetric={setMetric} />
        <section className="overview-card panel"><h2>Overview</h2><p>Your sleep score for the night before has been really good. You slept more than average and you have a calm day ahead. Your expected to have a mental fatigue score of 50-60 by the end of the day based on your calendar events planned for the day.</p></section>
        {activities.length > 0 && <section className="activities-card panel" aria-live="polite"><h2>Activities</h2><ul>{activities.map(activity => <li key={activity.id}><strong>{activity.type} · {activity.minutes} min</strong><span>{activity.date}</span>{activity.notes && <p>{activity.notes}</p>}</li>)}</ul></section>}
      </main>
    </div>
    <button className="add-activity" ref={addButton} aria-label="Add activity manually" onClick={() => { setStorageError(''); setModal('Activity') }}><img src={asset('imgFrame8')} alt="" /></button>
    <nav className="bottom-navigation" aria-label="Main navigation">{navigation.map(([label, icon]) => <button key={label} onClick={() => navigate(label)} aria-current={activeTab === label ? 'page' : undefined}><img src={asset(icon)} alt="" /><span>{label}</span></button>)}</nav>
    <dialog className="dashboard-dialog" ref={dialog} onCancel={() => setModal(null)} onClose={() => { setModal(null); if (activeTab === 'Profile') setActiveTab('Today') }}>
      <div className="dialog-heading"><h2>{modal === 'Activity' ? 'Add activity' : modal}</h2><button type="button" aria-label="Close" onClick={() => setModal(null)}>×</button></div>
      {modal === 'Activity' && <form onSubmit={saveActivity}><label>Activity<select name="type" defaultValue="Walk"><option>Walk</option><option>Workout</option><option>Study</option><option>Work</option><option>Rest</option><option>Other</option></select></label><label>Duration (minutes)<input name="minutes" type="number" min="1" max="1440" required defaultValue="20" /></label><label>Date<input name="date" type="date" required defaultValue={new Date().toLocaleDateString('en-CA')} /></label><label>Notes (optional)<textarea name="notes" maxLength="500" rows="3" /></label>{storageError && <p role="alert">{storageError}</p>}<p className="local-note">Saved on this device only.</p><button className="primary-button" type="submit">Save activity</button></form>}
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

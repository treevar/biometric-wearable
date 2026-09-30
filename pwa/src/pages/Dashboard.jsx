import { useState, useEffect } from 'react'

const Dashboard = () => {
  const [heartRate, setHeartRate] = useState(72)
  const [steps, setSteps] = useState(4832)
  const [battery, setBattery] = useState(85)

  useEffect(() => {
    const interval = setInterval(() => {
      setHeartRate(prev => prev + (Math.random() > 0.5 ? 1 : -1))
      setSteps(prev => prev + (Math.random() > 0.7 ? 1 : 0))
      setBattery(prev => Math.max(0, prev - (Math.random() * 0.05)))
    }, 2000)
    return () => clearInterval(interval)
  }, [])

  return (
    <div style={styles.container}>
      <h1 style={styles.header}>Today's Overview</h1>

      <div style={styles.graphContainer}>
        <div style={styles.graphTitle}>Heart Rate</div>
        <svg width="320" height="120" style={styles.svg} viewBox="0 0 320 120">
          <path
            d="M 0 100 L 20 95 L 40 98 L 60 85 L 80 88 L 100 70 L 120 65 L 140 80 L 160 75 L 180 60 L 200 55 L 220 70 L 240 68 L 260 50 L 280 48 L 300 55"
            fill="none"
            stroke="#3b82f6"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="300" cy="55" r="4" fill="#3b82f6" />
        </svg>
        <div style={styles.statRow}>
          <span style={styles.statLabel}>{heartRate} bpm</span>
          <span style={styles.avgLabel}>Avg: 70</span>
        </div>
      </div>

      <div style={styles.tilesContainer}>
        <div style={styles.tile}>
          <div style={styles.tileIcon}>👟</div>
          <div style={styles.tileValue}>{Math.floor(steps)}</div>
          <div style={styles.tileLabel}>Steps</div>
        </div>
        <div style={styles.tile}>
          <div style={styles.tileIcon}>🔋</div>
          <div style={styles.tileValue}>{Math.floor(battery)}%</div>
          <div style={styles.tileLabel}>Battery</div>
        </div>
      </div>

      <div style={styles.statRow}>
        <span style={styles.statLabel}>Distance: 3.2 km</span>
        <span style={styles.avgLabel}>Calories: 245</span>
      </div>
    </div>
  )
}

const styles = {
  container: {
    padding: 16,
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
    color: '#1f2937',
  },
  header: {
    fontSize: 24,
    fontWeight: 'bold',
    marginBottom: 16,
    margin: 0,
  },
  graphContainer: {
    backgroundColor: '#f9fafb',
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  graphTitle: {
    fontSize: 14,
    fontWeight: '600',
    marginBottom: 8,
    color: '#6b7280',
  },
  svg: {
    margin: '0 auto',
  },
  statRow: {
    display: 'flex',
    justifyContent: 'space-between',
    padding: 12,
    backgroundColor: '#f3f4f6',
    borderRadius: 8,
    fontSize: 14,
    marginBottom: 16,
  },
  statLabel: {
    fontWeight: '500',
  },
  avgLabel: {
    color: '#6b7280',
  },
  tilesContainer: {
    display: 'flex',
    gap: 12,
  },
  tile: {
    flex: 1,
    backgroundColor: '#eff6ff',
    borderRadius: 12,
    padding: 14,
    textAlign: 'center',
  },
  tileIcon: {
    fontSize: 28,
    marginBottom: 6,
  },
  tileValue: {
    fontSize: 32,
    fontWeight: 'bold',
    color: '#2563eb',
  },
  tileLabel: {
    fontSize: 12,
    color: '#6b7280',
    marginTop: 4,
  },
}

export default Dashboard

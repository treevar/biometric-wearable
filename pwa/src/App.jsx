import { useState, useEffect } from 'react'
import PhoneFrame from './components/PhoneFrame'
import ActiveScreen from './activeScreen'

function App() {
  const [isMobile, setIsMobile] = useState(window.innerWidth < 768)

  useEffect(() => {
    const handleResize = () => {
      setIsMobile(window.innerWidth < 768)
    }
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  if (isMobile) {
    return <ActiveScreen />
  }

  return <PhoneFrame><ActiveScreen /></PhoneFrame>
}

export default App

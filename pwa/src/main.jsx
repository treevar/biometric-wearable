import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'

// Set up CSS variables for UI alignment tuner
const style = document.createElement('style')
style.textContent = `
:root {
  --ui-left: 30.16%;
  --ui-top: 5.92%;
  --ui-width: 39.64%;
  --ui-height: 83.84%;
}
`
document.head.appendChild(style)

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)

import { useState } from 'react'

const REPL_COMMAND = "exec(open('/steps_showcase.py').read())\r"

export default function ShowcaseSteps({ savedSteps }) {
  const [steps, setSteps] = useState(null)
  const [active, setActive] = useState(false)
  const [message, setMessage] = useState('')

  async function start() {
    setActive(true)
    let port
    let reader
    let timeout
    try {
      port = await navigator.serial.requestPort()
      await port.open({ baudRate: 115200 })
      setSteps(null)
      setMessage('Starting the watch…')
      reader = port.readable.getReader()
      const writer = port.writable.getWriter()
      try {
        const encoder = new TextEncoder()
        await writer.write(new Uint8Array([3, 3])) // Enter the MicroPython prompt.
        await new Promise(resolve => setTimeout(resolve, 350))
        await writer.write(encoder.encode(REPL_COMMAND))
      } finally {
        writer.releaseLock()
      }

      timeout = setTimeout(() => { reader.cancel().catch(() => {}) }, 95_000)
      const decoder = new TextDecoder()
      let pending = ''
      while (true) {
        const { value, done } = await reader.read()
        if (done) throw new Error('The watch stopped responding. Check USB and the showcase files.')
        const lines = (pending + decoder.decode(value, { stream: true })).split('\n')
        pending = lines.pop()
        for (const line of lines) {
          if (line.startsWith('WRISTLY_STEPS ERROR ')) {
            throw new Error(line.slice('WRISTLY_STEPS ERROR '.length).trim())
          }
          if (line.includes('Traceback (most recent call last)')) {
            throw new Error('The watch script could not start. Check that both showcase files were copied.')
          }
          const match = /^WRISTLY_STEPS (START|UPDATE|DONE) (\d+)$/.exec(line.trim())
          if (!match) continue
          setSteps(Number(match[2]))
          if (match[1] === 'DONE') {
            setMessage('Showcase complete')
            return
          }
          setMessage('Counting on the watch · updates every 30 detected steps')
        }
      }
    } catch (error) {
      setMessage(error.name === 'NotFoundError' ? 'Select the watch’s USB port to start.' : error.message)
    } finally {
      clearTimeout(timeout)
      if (reader) reader.releaseLock()
      if (port?.readable) await port.close().catch(() => {})
      setActive(false)
    }
  }

  const displaySteps = steps ?? savedSteps
  return (
    <div>
      <strong>{displaySteps == null ? '—' : Number(displaySteps).toLocaleString()}</strong>
      <span>{steps == null ? 'Steps' : 'Showcase steps'}</span>
      {navigator.serial && <button type="button" onClick={start} disabled={active}>Start USB steps</button>}
      {message && <span role="status">{message}</span>}
    </div>
  )
}

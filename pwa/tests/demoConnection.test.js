import assert from 'node:assert/strict'
import test from 'node:test'
import { checkDemoConnection, OFFLINE_MESSAGE } from '../src/components/demoConnection.js'

const api = 'http://wristly.test'
const check = onWaiting => checkDemoConnection(api, new AbortController().signal, onWaiting)
const batch = receivedAt => Response.json({
  device_id: 'test-watch',
  received_at: new Date(receivedAt).toISOString(),
  heart_rate_bpm: 72,
  steps: 0,
})

test('reports an offline browser without contacting the server', async t => {
  Object.defineProperty(navigator, 'onLine', { configurable: true, value: false })
  t.after(() => { delete navigator.onLine })
  const fetch = t.mock.method(globalThis, 'fetch')
  await assert.rejects(check(), { message: OFFLINE_MESSAGE })
  assert.equal(fetch.mock.callCount(), 0)
})

test('reports server and sign-in problems', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('Failed to fetch') })
  await assert.rejects(check(), /couldn’t reach the server/)
  fetch.mock.mockImplementation(async () => new Response(null, { status: 401 }))
  await assert.rejects(check(), /Connect Google in Profile/)
  fetch.mock.mockImplementation(async () => new Response(null, { status: 503 }))
  await assert.rejects(check(), /server couldn’t load watch readings/)
})

test('an old batch with no live heart rate cannot start the demo', async t => {
  t.mock.method(globalThis, 'fetch', async url => (
    url.endsWith('/latest') ? batch(Date.now() - 100_000) : new Response(null, { status: 204 })
  ))
  await assert.rejects(check(), /powered on and connected to Wi-Fi/)
})

test('a recent cached batch is insufficient until the watch sends an update', async t => {
  const initialTime = Date.now()
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: initialTime })
  let receivedAt = initialTime - 2_000
  t.mock.method(globalThis, 'fetch', async url => (
    url.endsWith('/latest') ? batch(receivedAt) : new Response(null, { status: 204 })
  ))

  let ready = false
  let startWaiting
  const waiting = new Promise(resolve => { startWaiting = resolve })
  const result = check(startWaiting).then(reading => { ready = true; return reading })
  await waiting
  t.mock.timers.tick(5_000)
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(ready, false)

  receivedAt = Date.now() + 1_000
  t.mock.timers.tick(5_000)
  const reading = await result
  assert.equal(reading.snapshot.uploadAt, receivedAt)
  assert.equal(reading.snapshot.steps, 0)
})

test('a watch that just disconnected times out without starting', async t => {
  const initialTime = Date.now()
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: initialTime })
  t.mock.method(globalThis, 'fetch', async url => (
    url.endsWith('/latest') ? batch(initialTime - 2_000) : new Response(null, { status: 204 })
  ))
  let startWaiting
  const waiting = new Promise(resolve => { startWaiting = resolve })
  const result = assert.rejects(check(startWaiting), /No new readings from the watch/)
  await waiting
  for (let i = 0; i < 15; i++) {
    t.mock.timers.tick(5_000)
    await new Promise(resolve => setImmediate(resolve))
  }
  await result
})

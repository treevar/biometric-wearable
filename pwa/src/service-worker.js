/* eslint-disable no-restricted-globals */

let cacheName = 'biometric-pwa-v1'
let filesToCacheWhitelist = [
  '/',
  '/index.html',
  '/manifest.json',
  '/favicon.ico'
]

self.addEventListener('install', (event) => {
  console.log('[ServiceWorker] Installing', event.timeStamp)
})

self.addEventListener('activate', (event) => {
  console.log('[ServiceWorker] Activated', event.timeStamp)
})

self.addEventListener('fetch', (event) => {
  // No interception - just respond normally
})

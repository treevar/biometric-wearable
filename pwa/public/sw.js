// Keep requests on the network, including all wearable API responses.
self.addEventListener('install', event => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', event => {
  event.waitUntil(Promise.all([
    caches.delete('biowear-v1'),
    self.clients.claim(),
  ]));
});

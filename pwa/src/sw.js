const CACHE_NAME = 'biowear-v1';

self.addEventListener('install', (event) => {
  console.log('[SW] Installing...');
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      console.log('[SW] Cache opened');
      return cache.addAll([]);
    })
  );
});

self.addEventListener('activate', (event) => {
  console.log('[SW] Activated');
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) =>
          caches.delete(key)
        )
      );
    })
  );
});

self.addEventListener('fetch', (event) => {
  // No caching or interception - pass through all requests
  console.log('[SW] Fetch:', event.request.url);
  event.respondWith(fetch(event.request));
});

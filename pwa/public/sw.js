const CACHE_NAME = 'biowear-v1';

self.addEventListener('install', (event) => {
  console.log('[SW] Installing...');
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      console.log('[SW] Caching essential assets');
      return cache.addAll([
        '/',
        '/index.html',
        '/src/main.jsx',
        '/src/App.jsx',
      ]);
    })
  );
});

self.addEventListener('activate', (event) => {
  console.log('[SW] Activated!');
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => 
          caches.delete(key)
        )
      );
    }).then(() => {
      console.log('[SW] Old caches cleared');
    })
  );
});

// Default: return network response without interception
self.addEventListener('fetch', (event) => {
  // Don't intercept - let requests go to the network
  // This prevents white screen issues from caching problems
});

// 바로가기로 열었는데 Codespace가 꺼져 있으면, 켜는 방법을 안내하는 화면을 대신 보여 준다.
const CACHE = 'asleep-1';

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.add('asleep.html')).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
    .then(() => self.clients.claim()));
});

async function open(request) {
  try {
    const response = await fetch(request);
    // GitHub 로그인 페이지로 보내는 응답(opaqueredirect)은 그대로 따라간다.
    if (response.ok || response.type === 'opaqueredirect') return response;
  } catch { /* 연결되지 않음 */ }
  return (await caches.match('asleep.html')) || Response.error();
}

self.addEventListener('fetch', (event) => {
  const { pathname } = new URL(event.request.url);
  if (event.request.mode === 'navigate' && (pathname === '/' || pathname === '/index.html')) event.respondWith(open(event.request));
});

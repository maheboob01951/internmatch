/* InternMatch service worker.
   Its job is to make the site installable ("Add to Home screen" / "Install app").
   It does NOT cache pages: every page comes fresh from the server, so logins, saved
   internships and match scores are never stale or shown to the wrong person.
   The only thing it adds is a friendly message if the phone is offline. */
var OFFLINE_HTML = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
  '<title>Offline | InternMatch</title>' +
  '<body style="font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;background:#f2f8ff;color:#0f1b33;text-align:center;padding:24px">' +
  '<div><div style="font-size:48px">✦</div><h1 style="margin:8px 0">You are offline</h1>' +
  '<p style="color:#5a6b87">InternMatch needs an internet connection. Check your connection and try again.</p>' +
  '<button onclick="location.reload()" style="font:inherit;font-weight:700;padding:12px 22px;border:0;border-radius:12px;background:#2563eb;color:#fff">Try again</button></div></body>';

self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.mode !== 'navigate') return;          /* only page loads; forms, images, CSS and scripts go straight to the network */
  e.respondWith(
    fetch(req).catch(function () {
      return new Response(OFFLINE_HTML, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
    })
  );
});

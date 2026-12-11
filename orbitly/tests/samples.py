"""Representative Orbitly API payloads for the bridge tests."""

SNAPSHOT = {
    "moonPhaseName": "Waxing Gibbous",
    "moonIlluminationPercent": 78,
    "moonAgeDays": 12,
    "daysUntilFullMoon": 3,
    "nextNewMoon": "2026-12-20T01:43:00Z",
    "nextFullMoon": "2026-12-15T08:12:00Z",
    "nextMoonrise": "2026-12-12T16:01:00Z",
    "nextMoonset": "2026-12-13T07:11:00Z",
    "moonDistanceKm": 378412.4,
    "auroraKpIndex": 3.33,
    "totalPeopleInSpace": 12,
    "issCrew": 7,
    "craftOccupancy": {"ISS": 7, "Tiangong": 3},
    "issAltitudeKm": 418.2,
    "tiangongAltitudeKm": 390.5,
    "hubbleAltitudeKm": 520.0,
    "starlinkSatelliteCount": 6500,
    "kuiperSatelliteCount": 100,
    "totalSatellitesInOrbit": 12000,
    "sunriseTime": "06:32",
    "sunsetTime": "18:04",
    "lastUpdated": "2026-12-12T12:00:00Z",
}

SKY_EVENTS = [
    {
        "kind": "lunar_eclipse",
        "key": "lunar_total",
        "name": "Total lunar eclipse",
        "date": "2026-03-03",
        "daysFromToday": 0,
        "detail": "Pacific, Americas, East Asia, Australia",
    },
    {
        "kind": "meteor_shower",
        "key": "geminids",
        "name": "Geminids",
        "date": "2026-12-14",
        "daysFromToday": 3,
        "detail": "up to ~150/hr · Moon 20% lit (dark skies)",
        "zhr": 150,
        "moonLitPercent": 20,
    },
    {
        "kind": "solar_eclipse",
        "key": "solar_total",
        "name": "Total solar eclipse",
        "date": "2026-08-12",
        "daysFromToday": 10,
        "detail": "Greenland, Iceland, Spain; partial in Europe",
    },
]

METEOR_TODAY = {
    "kind": "meteor_shower",
    "key": "perseids",
    "name": "Perseids",
    "date": "2026-08-12",
    "daysFromToday": 0,
    "detail": "up to ~100/hr · Moon 10% lit (dark skies)",
    "zhr": 100,
    "moonLitPercent": 10,
}

INDEX_HTML = """
<link rel="icon" href="/favicon.ico">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/manifest.json">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/chart.umd.min.js"></script>
<meta property="og:image" content="https://getorbitly.app/icon-512.png">
"""

APP_JS = """
fetch('/api/data')
sseSource = new EventSource('/api/events');
fetch('/api/history/monthly?metric=' + encodeURIComponent(metric))
fetch('/api/history?metric=' + encodeURIComponent(metric) + '&limit=' + limit)
navigator.serviceWorker.register('/service-worker.js')
fetch('/api/sky-events?count=8')
icon: '/icon-192.png',
var url = '/api/history/export?metric=' + encodeURIComponent(metric) + '&limit=' + limit;
fetch('/api/sky-events?count=40&from=' + localDay(from))
adminFetch('/api/refresh', { method: 'POST' })
fetch('/api/hello', { method: 'POST', headers: { 'Content-Type': 'application/json' },
"""

SERVICE_WORKER = """
var PRECACHE = [
  '/',
  '/index.html',
  '/style.css',
  '/app.js',
  '/favicon.ico',
  '/icon-192.png'
];
if (url.includes('/api/')) {
"""

MANIFEST = """
{
  "start_url": "/",
  "icons": [{ "src": "/icon-512.png" }]
}
"""

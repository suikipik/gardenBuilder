// Garde l'interface disponible sans réseau, pour ouvrir le relevé au fond du terrain.
// Les données du jardin ne passent jamais par ce cache.
const CACHE = "garden-shell-v1";
const NETWORK_TIMEOUT_MS = 4000;
// Tout vient de notre propre site : la réponse ne dépend pas de l'en-tête Origin.
const MATCH = { ignoreVary: true };

/** Garde la page et les fichiers qu'elle cite ; retire ceux des versions précédentes. */
async function store(page) {
  const cache = await caches.open(CACHE);
  const html = await page.clone().text();
  // Sans doublon : `addAll` les refuse, et l'icône est citée deux fois.
  const files = [
    ...new Set([...html.matchAll(/(?:src|href)="(\/[^"]+)"/g)].map((match) => match[1])),
  ];
  const missing = [];
  for (const file of files) if (!(await cache.match(file, MATCH))) missing.push(file);
  await cache.addAll(missing);
  await cache.put("/", page);
  for (const request of await cache.keys()) {
    const { pathname } = new URL(request.url);
    if (pathname.startsWith("/assets/") && !files.includes(pathname)) await cache.delete(request, MATCH);
  }
}

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(fetch("/", { cache: "no-store" }).then(store));
});

self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

async function openPage(event) {
  const network = fetch("/", { cache: "no-store" }).then((page) => {
    if (!page.ok) throw new Error(`HTTP ${page.status}`);
    event.waitUntil(store(page.clone()).catch(() => undefined));
    return page;
  });
  const saved = await caches.match("/", MATCH);
  if (!saved) return network;
  // Un réseau très faible ne doit pas laisser l'écran vide.
  const late = new Promise((resolve) => setTimeout(resolve, NETWORK_TIMEOUT_MS, saved));
  return Promise.race([network.catch(() => saved), late]);
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/")) return;
  if (request.mode === "navigate") event.respondWith(openPage(event));
  else event.respondWith(caches.match(request, MATCH).then((saved) => saved ?? fetch(request)));
});

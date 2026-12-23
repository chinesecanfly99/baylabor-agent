// Only public, versioned presentation assets. Never store personal pages, responses or requests.
const version = 'baylabor-agent-shell-v3';
const common = ['/app/brand.svg','/app/xiaowan.svg','/app/bay-wordmark.woff2','/app/offline.html','/app/icon-192.png','/app/icon-512.png','/app/icon-maskable.png','/app/icon-180.png','/app/manifest.webmanifest'];
self.addEventListener('install', event => event.waitUntil(
  caches.open(version).then(cache => cache.addAll(common)).then(() => self.skipWaiting())
));
self.addEventListener('activate', event => event.waitUntil((async()=>{
  const keys = await caches.keys();
  await Promise.all(keys.filter(k => k.startsWith('baylabor-agent-shell-') && k !== version).map(k => caches.delete(k)));
  await self.clients.claim();
})()));
self.addEventListener('fetch', event => {
  const req=event.request, url=new URL(req.url);
  if(req.method!=='GET'||url.origin!==self.location.origin)return;
  if(!url.search&&common.includes(url.pathname)){
    event.respondWith(caches.open(version).then(cache=>cache.match(req)).then(hit=>hit||fetch(req)));
  }else if(req.mode==='navigate'&&['/','/guides','/guides/'].includes(url.pathname)){
    event.respondWith(fetch(req).catch(()=>caches.open(version).then(cache=>cache.match('/app/offline.html'))));
  }
});

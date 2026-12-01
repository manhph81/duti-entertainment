// deploy/vercel-ui/api/proxy.js (the Vercel copy of the UI → gateway through the 8080 tunnel), with fetch stubbed.
const root = process.argv[2];
const assert = (c, m) => { if (!c) { console.error('FAIL', m); process.exit(1); } };
const { default: handler } = await import(`${root}/deploy/vercel-ui/api/proxy.js`);
let seen = null;
globalThis.fetch = async (url, init) => {
  seen = { url, init };
  const h = new Headers({ 'content-type': 'application/json', location: '/ui/' });
  h.append('set-cookie', 'studio_remote=abc; HttpOnly; Secure; SameSite=strict; Path=/');
  h.append('set-cookie', 'studio_token=t; HttpOnly; Path=/');
  return new Response(null, { status: 303, headers: h });
};
delete process.env.STUDIO_BACKEND_URL;
assert((await handler(new Request('https://ui.vercel.app/api/proxy?__p=/api/status'))).status === 503, 'no backend: 503');
process.env.STUDIO_BACKEND_URL = 'https://abc-8080.asse.devtunnels.ms/';
assert((await handler(new Request('https://ui.vercel.app/api/proxy?__p=/etc/passwd'))).status === 404 && !seen, 'only /api and /remote');
const r = await handler(new Request('https://ui.vercel.app/api/proxy?__p=/remote/login&x=1', {
  method: 'POST', body: 'password=p', headers: { origin: 'https://ui.vercel.app', cookie: 'a=b', host: 'ui.vercel.app' } }));
assert(seen.url === 'https://abc-8080.asse.devtunnels.ms/remote/login?x=1', `target ${seen.url}`);
assert(seen.init.redirect === 'manual' && seen.init.method === 'POST', 'manual redirect, method kept');
const h = seen.init.headers;
assert(h.get('x-forwarded-host') === 'ui.vercel.app' && h.get('x-tunnel-skip-antiphishing-page') === 'true'
  && h.get('origin') === 'https://ui.vercel.app' && h.get('cookie') === 'a=b' && !h.get('host'), 'headers forwarded');
assert(r.status === 303 && r.headers.get('location') === '/ui/' && r.headers.getSetCookie().length === 2, 'redirect + both cookies back');
console.log('proxy OK');

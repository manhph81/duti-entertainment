// Hash router: #/videos, #/videos/0003, #/videos?view=done&q=ngủ.
// Each view module exports mount(el, ctx) → optional cleanup function. ctx = {route, params, query, navigate}.

import { DEFAULT_PATH, findRoute } from './routes.js';

export function parseHash(hash = location.hash) {
  const raw = hash.replace(/^#/, '') || DEFAULT_PATH;
  const [path, qs = ''] = raw.split('?');
  const route = findRoute(path);
  const rest = route ? path.slice(route.path.length).split('/').filter(Boolean) : [];
  return { path, route, params: rest.map(decodeURIComponent), query: Object.fromEntries(new URLSearchParams(qs)) };
}

export function navigate(path, query = {}) {
  const q = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== ''));
  const next = `#${path}${q.toString() ? `?${q}` : ''}`;
  if (location.hash === next) window.dispatchEvent(new HashChangeEvent('hashchange'));
  else location.hash = next;
}

export function startRouter(onRoute) {
  let cleanup = null;
  let token = 0;
  async function handle() {
    const mine = ++token;                       // ignore a slow import if the user already navigated again
    const ctx = parseHash();
    if (!ctx.route) { navigate(DEFAULT_PATH); return; }
    const mod = await import(`./views/${ctx.route.view}.js`);
    if (mine !== token) return;
    if (typeof cleanup === 'function') cleanup();
    cleanup = await onRoute(ctx, mod);
  }
  window.addEventListener('hashchange', handle);
  handle();
}

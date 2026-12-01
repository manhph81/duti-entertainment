// Tiny shared state with subscribe(). Views keep their own local data; the store holds what the shell
// (Sidebar, Topbar) and several views need: system status, job counts, theme.

const state = {
  status: null,        // GET /api/status
  statusError: null,   // message when the gateway is unreachable
  counts: null,        // job counts per tab (from GET /api/jobs)
  theme: readTheme(),
};

function readTheme() {
  try { return localStorage.getItem('studio-theme') || 'dark'; } catch { return 'dark'; }   // private mode / blocked storage
}

export function saveTheme(theme) {
  try { localStorage.setItem('studio-theme', theme); } catch { /* not persisted, still applied */ }
}

const listeners = new Set();

export function getState() {
  return state;
}

export function setState(patch) {
  Object.assign(state, patch);
  listeners.forEach((fn) => fn(state));
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

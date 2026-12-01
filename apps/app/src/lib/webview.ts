// The phone's WebView of a studio page (ADR-0045): where it may go, and the scripts that drive an episode's page.

export function originOf(url: string): string {
  const m = /^(https?:\/\/[^/?#]+)/i.exec(url.trim());
  return m ? m[1]!.toLowerCase() : '';
}

/** absolute URL of a studio path (`/remote/device?t=…`) on the paired gateway */
export function onGateway(gateway: string, path: string): string {
  return `${gateway.replace(/\/+$/, '')}${path.startsWith('/') ? path : `/${path}`}`;
}

/** the WebView stays on the studio: a link to another site (or another scheme) is not opened inside it */
export function staysOnStudio(gateway: string, url: string): boolean {
  if (url === 'about:blank') return true;
  const o = originOf(gateway);
  return !!o && originOf(url) === o;
}

/** relative path of an episode's page (the ticket's `next`, services/bff/api.py web_next_ok) */
export function animPagePath(job: string, v?: number | null): string {
  return `/api/anim/jobs/${encodeURIComponent(job)}/page/index.html?preview=1${v ? `&v=${v}` : ''}`;
}

/** before the page loads: lay it out at its own width (1080 / 1920) and let the WebView scale it into the box */
export const viewportScript = (width: number) =>
  `(function(){var m=document.createElement('meta');m.name='viewport';m.content='width=${Math.round(width)}';` +
  `(document.head||document.documentElement).appendChild(m);})();true;`;

/** after load: post {now, len, playing} of window.__preview (services/media/puppet.py) every 250 ms */
export const stateScript =
  `(function(){setInterval(function(){var p=window.__preview;if(p&&window.ReactNativeWebView){` +
  `window.ReactNativeWebView.postMessage(JSON.stringify({now:p.time(),len:p.duration(),playing:p.playing()}));}},250);})();true;`;

export const toggleScript = `(function(){var p=window.__preview;if(p){if(p.playing())p.pause();else p.play();}})();true;`;

export const seekScript = (t: number) =>
  `(function(){var p=window.__preview;if(p){p.pause();p.seek(${Number.isFinite(t) ? t : 0});}})();true;`;

/** "xem từ câu này": the line's anchor s<scene>a<line> carries its start time (same as EpisodeStage.web.tsx) */
export const seekLineScript = (scene: number | null, line: number | null) =>
  `(function(){var p=window.__preview;var a=document.getElementById('s${Number(scene) || 0}a${Number(line) || 0}');` +
  `if(p&&a){p.seek(Number(a.dataset.start));p.play();}})();true;`;

export interface PreviewState { now: number; len: number; playing: boolean }

export function parseState(raw: string): PreviewState | null {
  try {
    const d = JSON.parse(raw) as Partial<PreviewState>;
    if (typeof d.now !== 'number' || typeof d.len !== 'number') return null;
    return { now: d.now, len: d.len, playing: !!d.playing };
  } catch {
    return null;
  }
}

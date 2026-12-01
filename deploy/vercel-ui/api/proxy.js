// AI Film Studio UI on Vercel (scripts/ui_deploy.sh): /api/* and /remote/* go to the gateway on your machine, through the
// dev tunnel of its UI port (STUDIO_BACKEND_URL = https://xxxx-8080.asse.devtunnels.ms, set at deploy).
// Same origin for the browser: the gateway's cookies (remote login, token) live on this Vercel domain.
// The gateway still asks for STUDIO_REMOTE_PASSWORD (gateway/remote.py) and checks Origin against STUDIO_UI_ORIGINS.
export const config = { runtime: 'edge' };

const HOP = ['host', 'connection', 'content-length', 'transfer-encoding', 'x-vercel-id', 'x-real-ip', 'forwarded'];

export default async function handler(req) {
  const backend = (process.env.STUDIO_BACKEND_URL || '').replace(/\/+$/, '');
  if (!/^https:\/\/[A-Za-z0-9.-]+(:\d+)?$/.test(backend)) {
    return new Response('STUDIO_BACKEND_URL chưa đặt (scripts/ui_deploy.sh --backend https://…-8080…)', { status: 503 });
  }
  const url = new URL(req.url);
  const path = url.searchParams.get('__p') || '/';
  if (!/^\/(api|remote)(\/|$)/.test(path)) return new Response('Not Found', { status: 404 });
  url.searchParams.delete('__p');
  const target = `${backend}${path}${url.searchParams.toString() ? `?${url.searchParams}` : ''}`;

  const headers = new Headers();
  for (const [k, v] of req.headers) if (!HOP.includes(k.toLowerCase())) headers.set(k, v);
  headers.set('x-forwarded-host', url.host);
  headers.set('x-forwarded-proto', 'https');
  headers.set('x-tunnel-skip-antiphishing-page', 'true');        // a Public dev tunnel shows browsers a warning page

  const res = await fetch(target, {
    method: req.method,
    headers,
    body: ['GET', 'HEAD'].includes(req.method) ? undefined : req.body,
    redirect: 'manual',                                          // 303 /ui/ after login: the browser follows it here
    duplex: 'half',
  });
  const out = new Headers(res.headers);
  out.delete('content-encoding');                                // fetch already decoded the body
  out.delete('content-length');
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers: out });
}

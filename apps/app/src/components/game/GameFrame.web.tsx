// Web: the game in a sandboxed iframe (no allow-same-origin): its CDN scripts get an opaque origin — no access to the
// app's cookie, /api, or this page. The gateway sends the page with CSP sandbox too (services/bff/api.py SANDBOX_PAGE).
import { GAME_PAGE } from '@/api/game';
import { GAME_SANDBOX } from '@/lib/game';

export function GameFrame() {
  return (
    <iframe src={GAME_PAGE} title="Duti Paint" sandbox={GAME_SANDBOX} allow="fullscreen; autoplay" allowFullScreen referrerPolicy="no-referrer"
      data-testid="game-frame"
      style={{ flex: 1, minHeight: 480, width: '100%', borderRadius: 12, border: '1px solid rgba(100,116,139,0.35)', background: '#fff' }} />
  );
}

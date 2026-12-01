// Game tab (#/game): ui/duti_pain.html — bé học chữ cái, chữ số & tô màu. It loads Tailwind / fonts from CDNs, so it runs
// in a sandboxed iframe (no allow-same-origin) and the server sends it with CSP sandbox too (gateway/api.SANDBOX_PAGE):
// its scripts get an opaque origin — no access to the UI's token cookie, /api, or this page.
// Voice: the game plays the studio's AI voice (VieNeu) when ./scripts/game_voice.sh (task game_voice) made it.

import { html } from '../util/html.js';
import { setHTML } from '../util/dom.js';
import { EquivalentCommand, TaskButton } from '../components/TaskButton.js';

export const GAME_SRC = 'duti_pain.html';
export const GAME_SANDBOX = 'allow-scripts allow-pointer-lock allow-modals';
export const VOICE_MANIFEST = 'games/duti_pain/voice/manifest.js';

// how many phrases have the studio's AI voice (manifest.js = "window.DUTI_VOICE = {…};", studio/tools/game_voice.py)
export function voiceInfo(js) {
  const m = /window\.DUTI_VOICE\s*=\s*(\{[\s\S]*\})\s*;?\s*$/.exec(String(js || ''));
  if (!m) return null;
  try {
    const d = JSON.parse(m[1]);
    return { voice: d.voice || '', count: Object.keys(d.files || {}).length };
  } catch { return null; }
}

export function VoiceBar(info) {
  return html`
    <div class="flex flex-wrap items-center gap-2 text-xs">
      <span class="${info ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}">${info
        ? `🎙 Giọng AI: ${info.voice} · ${info.count} câu`
        : '🎙 Chưa có giọng AI — game đang dùng giọng của trình duyệt (hay đọc sai tiếng Việt)'}</span>
      ${TaskButton({ kind: 'game_voice', label: info ? 'Tạo câu còn thiếu' : 'Tạo giọng đọc AI', icon: 'audio-lines', style: info ? 'ghost' : 'primary',
        title: 'Đọc mọi câu của game bằng VieNeu (giọng tts.voice) — lần đầu vài phút, dùng GPU. Xong: tải lại trang.' })}
      ${info ? TaskButton({ kind: 'game_voice', params: { force: '1' }, label: 'Đọc lại tất cả', icon: 'rotate-ccw',
        confirm: 'Đọc lại mọi câu của game bằng VieNeu (vài phút, dùng GPU).' }) : ''}
      ${EquivalentCommand('./scripts/game_voice.sh   · câu đọc sai: ghi cách đọc vào ui/games/duti_pain/voice/say.json rồi chạy lại')}
    </div>`;
}

export function GamePage(src = GAME_SRC, info = null) {
  return html`
    <div class="h-full flex flex-col gap-2 p-3 lg:p-4">
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div class="space-y-1">
          <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">Duti Paint</h2>
          <p class="text-xs text-gray-500">Bé học chữ cái, chữ số & tô màu. Game chạy tách riêng (sandbox), không đụng tới dữ liệu studio.</p>
          <div data-part="game-voice">${VoiceBar(info)}</div>
        </div>
        <a href="${src}" target="_blank" rel="noopener noreferrer"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800">
          <i data-lucide="external-link" class="w-4 h-4"></i>Mở tab riêng</a>
      </div>
      <iframe src="${src}" title="Duti Paint" sandbox="${GAME_SANDBOX}" allow="fullscreen; autoplay" allowfullscreen referrerpolicy="no-referrer"
        class="flex-1 min-h-[480px] w-full rounded-xl border border-gray-200 dark:border-gray-800 bg-white"></iframe>
    </div>`;
}

export function mount(el) {
  let alive = true;
  setHTML(el, GamePage());
  (async () => {                                   // a static file of the UI (not /api): which phrases have the AI voice
    let info = null;
    try {
      const r = await fetch(VOICE_MANIFEST, { cache: 'no-store' });
      if (r.ok) info = voiceInfo(await r.text());
    } catch { /* no voice yet */ }
    const bar = alive && el.querySelector('[data-part="game-voice"]');
    if (bar) setHTML(bar, VoiceBar(info));
  })();
  return () => { alive = false; };
}

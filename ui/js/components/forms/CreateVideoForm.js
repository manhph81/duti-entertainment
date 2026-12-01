// New video form → POST /api/jobs (same as LINE "video <chủ đề> | <đối tượng> | <giây>").
// Fields: chủ đề · đối tượng · độ dài · nhân vật (library/characters) · nhạc nền (bài trong thư viện / hỏi sau / AI) · tự duyệt.

import { ChannelField } from '../channel/ChannelForm.js';
import { html, cls } from '../../util/html.js';
import { musicFileUrl } from '../../api.js';
import { duration as mmss, quotaFull, quotaText } from '../../util/format.js';
import { EngineFields } from '../EnginePicker.js';
import { VoiceOptions } from '../VoiceSelect.js';

const MODE = {
  claude: ['Claude CLI', 'Runner gọi claude -p cho các bước sáng tạo — chạy tự động.'],
  local: ['Model local', 'Runner gọi ~/local-ai-agent/chat.sh (Ollama). Chậm hơn, nên đọc lại research và kịch bản.'],
  chat: ['Chat', 'Runner dừng ở mỗi bước sáng tạo, chờ agent trong cửa sổ chat ("làm tiếp job <id>").'],
};
const input = 'w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';

const Label = (text, hint, body) => html`
  <label class="block space-y-1.5">
    <span class="text-sm font-medium text-gray-800 dark:text-gray-200">${text}</span>
    ${body}
    ${hint ? html`<span class="block text-xs text-gray-500">${hint}</span>` : ''}
  </label>`;

// Who does the creative steps + today's quota; re-rendered alone when /api/status arrives (keeps typed values).
export function ModeInfo(status) {
  const [modeName, modeText] = MODE[status?.creative_mode] || ['…', 'Đang đọc trạng thái gateway…'];
  const quota = status?.quota;
  const full = quotaFull(quota);
  return html`
    <div class="rounded-lg border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-900/60 p-3 text-xs text-gray-600 dark:text-gray-400 space-y-1">
      <div>Bước sáng tạo (Brief, Research, Góc video, Kịch bản, Cảnh, Caption): <b>${modeName}</b> — ${modeText}</div>
      <div>Giọng · ảnh · nhạc, Dựng, Render: chạy trên máy (VieNeu-TTS, Z-Image, ACE-Step/thư viện, FFmpeg) — không dùng AI chat.</div>
      ${quota ? html`<div class="${cls(full && 'text-amber-600 dark:text-amber-400')}">Hôm nay: ${quotaText(quota)} video${quota.limit == null ? ' (không giới hạn)' : ''}${full ? ' — đã đủ, job mới xếp hàng chạy sáng mai.' : ''}</div>` : ''}
      <div>Cổng duyệt: ${(status?.gates || []).join(', ') || '—'} · duyệt ngay trong UI hoặc trên LINE.</div>
    </div>`;
}

// Nhạc nền: a library track (only the TRACK is chosen now — the best cut is found at the asset step, when the
// script tells how long the video is), ask at the music step, or AI music.
export function MusicChoice(tracks = [], values = {}) {
  const mode = values.music_mode ?? (tracks.length ? 'track' : (values.music === 'ai' ? 'ai' : ''));   // music_mode = radio the user picked
  const pick = values.music_track || tracks[0]?.name || '';
  const opts = [
    ...(tracks.length ? [['track', 'Chọn bài trong thư viện', 'Tới bước nhạc (đã có kịch bản → biết video dài bao nhiêu) tự cắt đoạn hay nhất của bài. Đổi đoạn/bài ở bước duyệt contact sheet.']] : []),
    ['', 'Hỏi khi tới bước nhạc', 'Bot gửi danh sách nhạc trong thư viện + gợi ý đoạn cắt (LINE), không chọn thì AI tạo.'],
    ['ai', 'AI tạo nhạc (ACE-Step)', 'Không hỏi. Lần đầu tải model ~10 GB, tạo nhạc mất lâu.'],
  ];
  return html`
    <fieldset class="space-y-2">
      <legend class="text-sm font-medium text-gray-800 dark:text-gray-200">Nhạc nền</legend>
      ${opts.map(([v, t, h]) => html`
        <label class="flex items-start gap-2 text-sm cursor-pointer">
          <input type="radio" name="music" value="${v}" ${mode === v ? 'checked' : ''} class="mt-1">
          <span><b>${t}</b><span class="block text-xs text-gray-500">${h}</span></span>
        </label>
        ${v === 'track' ? html`
          <div data-part="track" class="${cls('ml-6 space-y-2', mode !== 'track' && 'hidden')}">
            <select name="music_track" class="${input}">
              ${tracks.map((t) => html`<option value="${t.name}" ${t.name === pick ? 'selected' : ''}>${t.name}${t.duration_s ? ` · ${mmss(t.duration_s)}` : ''}</option>`)}
            </select>
            <audio data-part="track-preview" src="${pick ? musicFileUrl(pick) : ''}" controls preload="none" class="w-full h-9"></audio>
          </div>` : ''}`)}
      ${tracks.length ? '' : html`<p class="text-xs text-gray-500">Thư viện nhạc trống — thêm bài ở trang <a href="#/music" class="text-indigo-500 hover:underline">Thư viện nhạc</a> để chọn ngay ở đây.</p>`}
    </fieldset>`;
}

// Tự duyệt (studio/auto_approve.py): the runner opens every approval gate itself, following the recommendation + QA
export function AutoApprove(on = false) {
  return html`
    <label class="flex items-start gap-3 p-3 rounded-lg border border-indigo-500/30 bg-indigo-500/5 cursor-pointer">
      <input type="checkbox" name="auto_approve" value="1" ${on ? 'checked' : ''} class="mt-1">
      <span class="text-sm">
        <b class="text-gray-800 dark:text-gray-100">🤖 Tự duyệt — ra video luôn, không dừng chờ duyệt</b>
        <span class="block text-xs text-gray-500 mt-1 space-y-0.5">
          <span class="block">• Góc video: tự chọn góc model đề xuất.</span>
          <span class="block">• Kịch bản, Cảnh: tự qua khi QA đạt (chưa đạt thì model tự sửa lại).</span>
          <span class="block">• Nhạc nền: bài đã chọn ở trên; “Hỏi khi tới bước nhạc” thì theo config (thư viện: bài + đoạn được gợi ý đầu tiên).</span>
          <span class="block">• Giọng · ảnh · nhạc, Render: tự qua khi đủ asset / QA video đạt.</span>
          <span class="block">Lịch sử ghi “tự duyệt” (không phải người duyệt). Bước nào cũng sửa / làm lại được sau; tắt ở trang chi tiết video.</span>
        </span>
      </span>
    </label>`;
}

// Giọng đọc của job (projects/<job>/voice.json — studio/voice_choice.py): trống = giọng của nhân vật, không có thì config
export function VoiceField(voices = [], tts = null, characters = [], values = {}) {
  const ch = characters.find((c) => c.id === values.character);
  const fallback = ch?.voice ? `giọng của nhân vật ${ch.name || ch.id}: ${ch.voice}` : `mặc định: ${tts?.voice || 'config'}`;
  return Label('Giọng đọc', voices.length ? html`Nghe thử ở <a href="#/voices" class="text-indigo-500 hover:underline">Kho giọng</a>. Đổi sau được ở bước Giọng · ảnh · nhạc.`
    : html`Chưa có danh sách giọng — mở <a href="#/voices" class="text-indigo-500 hover:underline">Kho giọng</a> → Tải danh sách giọng.`, html`
    <select name="voice" class="${input}">${VoiceOptions(voices, values.voice || '', { blank: `Theo ${fallback}` })}</select>`);
}

export function CreateVideoForm({ characters = [], tracks = [], engines = null, status = null, busy = false, values = {}, voices = [], tts = null, channels = null }) {
  return html`
    <form data-action="create" class="space-y-5">
      ${ChannelField(channels, values.channel || '')}
      ${Label('Chủ đề', 'Cụ thể, có góc nhìn — ví dụ "Thức trắng 1 đêm, não mất gì?"', html`
        <input name="topic" required minlength="3" maxlength="200" value="${values.topic || ''}" autofocus
          placeholder="Đêm nay khi bạn ngủ, não bạn làm gì?" class="${input}">`)}
      <div class="grid sm:grid-cols-[1fr_10rem] gap-4">
        ${Label('Đối tượng người xem', 'Để trống = mặc định trong config (jobs.default_audience).', html`
          <input name="audience" maxlength="200" value="${values.audience || ''}" placeholder="Gen Z Việt Nam 18–25" class="${input}">`)}
        ${Label('Độ dài (giây)', '15–180', html`
          <input name="duration" type="number" min="15" max="180" step="1" value="${values.duration || 60}" class="${input}">`)}
      </div>
      ${Label('Nhân vật cố định', characters.length ? 'Mọi cảnh có người sẽ là nhân vật này (mô tả + seed, LoRA nếu đã train).' : 'Chưa có nhân vật nào trong library/characters/.', html`
        <select name="character" class="${input}" ${characters.length ? '' : 'disabled'}>
          <option value="">— Không dùng —</option>
          ${characters.map((c) => html`<option value="${c.id}" ${values.character === c.id ? 'selected' : ''}>${c.name || c.id}${c.lora ? ' · có LoRA' : ''}</option>`)}
        </select>`)}
      ${VoiceField(voices, tts, characters, values)}
      ${MusicChoice(tracks, values)}
      ${engines ? Label('Engine & model cho job này', 'Trống = theo mặc định ở trang Trạng thái. Bước nào dùng AI chat: Brief, Research, Góc video, Kịch bản, Cảnh, Caption.',
        EngineFields(engines, { prefix: 'job_', value: { engine: values.engine, model: values.model, claude_model: values.claude_model },
          inherit: { engine: engines.default?.engine, model: engines.default?.creative?.model || engines.default?.local_model } })) : ''}
      ${AutoApprove(values.auto_approve)}
      <div data-part="mode-info">${ModeInfo(status)}</div>
      <div class="flex items-center gap-3">
        <button type="submit" ${busy ? 'disabled' : ''}
          class="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold text-white bg-gradient-to-r from-orange-500 to-amber-500 hover:from-orange-600 hover:to-amber-600 disabled:opacity-50">
          <i data-lucide="${busy ? 'loader-circle' : 'wand-sparkles'}" class="${cls('w-4 h-4', busy && 'animate-spin')}"></i>${busy ? 'Đang tạo…' : 'Tạo video'}
        </button>
        <a href="#/videos" class="text-sm text-gray-500 hover:underline">Huỷ</a>
      </div>
    </form>`;
}

export function readForm(form) {
  const f = new FormData(form);
  const s = (k) => (f.get(k) || '').toString().trim();
  const duration = Number(s('duration'));
  return {
    topic: s('topic'),
    audience: s('audience') || null,
    duration: Number.isFinite(duration) && duration ? duration : null,
    character: s('character') || null,
    channel: s('channel') || null,
    music: s('music') === 'ai' ? 'ai' : null,
    music_track: s('music') === 'track' ? (s('music_track') || null) : null,
    engine: s('job_engine') || null,
    model: s('job_model') || null,
    claude_model: s('job_claude_model') || null,
    voice: s('voice') || null,
    auto_approve: f.get('auto_approve') === '1',
  };
}

// Series (docs/SERIES-PLAN.md S1): create form, list card, plan editor (episodes), research pool.
// Pure renders; views/SeriesView.js wires events (data-sa = series action) and talks to /api/series.

import { ChannelField } from '../channel/ChannelForm.js';
import { html, cls } from '../../util/html.js';
import { STAGES, costLine, span, tokens, timeAgo } from '../../util/format.js';
import { fileUrl } from '../../api.js';
import { progressLine } from '../job/AssetStatus.js';
import { ENGINE_LABEL, EngineFields, FallbackBox, FallbackFields, readFallbacks, usesFallbacks } from '../EnginePicker.js';
import { VoiceOptions } from '../VoiceSelect.js';

const input = 'w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const small = 'w-full px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const BTN = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-50';
const PRIMARY = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white disabled:opacity-50';

export const SERIES_STATE = {
  draft: ['Mới tạo', 'bg-gray-500/15 text-gray-500'],
  planning: ['Đang lập kế hoạch', 'bg-indigo-500/15 text-indigo-500'],
  plan_failed: ['Kế hoạch chưa đạt', 'bg-red-500/15 text-red-500'],
  review: ['Chờ duyệt kế hoạch', 'bg-amber-500/15 text-amber-600'],
  approved: ['Đã duyệt — chờ chạy', 'bg-emerald-500/15 text-emerald-600'],
  running: ['Đang chạy', 'bg-sky-500/15 text-sky-500'],
  paused: ['Tạm dừng', 'bg-amber-500/15 text-amber-600'],
  done: ['Hoàn tất', 'bg-emerald-500/15 text-emerald-600'],
  cancelled: ['Đã huỷ', 'bg-gray-500/15 text-gray-500'],
};
export const StateBadge = (s) => {
  const [t, c] = SERIES_STATE[s] || [s, 'bg-gray-500/15 text-gray-500'];
  return html`<span class="${cls('text-[11px] px-2 py-0.5 rounded-full font-medium', c)}">${t}</span>`;
};

const Label = (text, hint, body) => html`
  <label class="block space-y-1.5">
    <span class="text-sm font-medium text-gray-800 dark:text-gray-200">${text}</span>${body}
    ${hint ? html`<span class="block text-xs text-gray-500">${hint}</span>` : ''}
  </label>`;

// "5 tập × ~11 phút ≈ 55 phút máy · ~285k token · chạy liền (không giới hạn ngày)" — averages of finished jobs
export function estimateLine(n, est) {
  if (!est || !n) return '';
  const days = est.limit ? Math.ceil(n / est.limit) : 1;
  return `${n} tập × ~${span(est.work_s)} ≈ ${span(n * est.work_s)} máy · ~${tokens(n * est.tokens)} token · `
    + (est.limit ? `${est.limit} video/ngày → ~${days} ngày` : 'chạy liền (không giới hạn video/ngày)')
    + (est.jobs ? ` · trung bình ${est.jobs} video đã làm` : ' · ước tính mặc định');
}

export function SeriesForm({ characters = [], tracks = [], voices = [], tts = null, engines = null, estimate = null, values = {}, busy = false, channels = null } = {}) {
  const n = Number(values.episodes) || 5;
  const story = values.mode === 'story';
  const chat = !!engines && (values.engine || engines.default?.engine) === 'chat';
  const autoOn = values.auto_approve === undefined ? !chat : values.auto_approve !== false;   // chat: each step waits on the agent
  return html`
    <form data-series-form class="space-y-4">
      ${ChannelField(channels, values.channel || '', 'Kênh (mọi tập)')}
      ${Label('Loại series', 'Kiến thức: mỗi tập trả lời 1 câu hỏi, số liệu có nguồn. Truyện: nhân vật + cốt truyện hư cấu, mỗi tập kết bằng cliffhanger.', html`
        <select name="mode" class="${input} sm:w-96">
          <option value="facts" ${story ? '' : 'selected'}>📚 Kiến thức có nguồn</option>
          <option value="story" ${story ? 'selected' : ''}>📖 Truyện nhiều tập (hư cấu)</option></select>`)}
      ${Label(story ? 'Ý tưởng truyện' : 'Chủ đề lớn của series',
        story ? 'Ví dụ "Chàng trai khờ và cơ hội đổi đời vì tiểu thư nhà họ Phạm" — model dựng nhân vật, bối cảnh và diễn biến từng tập.'
          : 'Ví dụ "Giấc ngủ và bộ não Gen Z" — model chia thành các tập, mỗi tập 1 câu hỏi.', html`
        <input name="theme" required minlength="3" maxlength="200" value="${values.theme || ''}" class="${input}" placeholder="${story ? 'Chàng trai khờ và tiểu thư nhà họ Phạm' : 'Giấc ngủ và bộ não Gen Z'}">`)}
      ${OutlineField(story, values.outline || '')}
      <div class="grid sm:grid-cols-3 gap-4">
        ${Label('Số tập', '3–10', html`<input name="episodes" type="number" min="3" max="10" value="${n}" class="${input}">`)}
        ${Label('Độ dài mỗi tập (giây)', '15–180', html`<input name="duration" type="number" min="15" max="180" value="${values.duration || 60}" class="${input}">`)}
        ${Label('Đối tượng', 'Trống = mặc định', html`<input name="audience" maxlength="200" value="${values.audience || ''}" class="${input}" placeholder="Gen Z Việt Nam 18–25">`)}
      </div>
      <div class="grid sm:grid-cols-3 gap-4">
        ${Label('Nhân vật cố định', '', html`<select name="character" class="${input}"><option value="">— Không dùng —</option>
          ${characters.map((c) => html`<option value="${c.id}" ${values.character === c.id ? 'selected' : ''}>${c.name || c.id}</option>`)}</select>`)}
        ${Label('Giọng đọc (cả series)', '', html`<select name="voice" class="${input}">${VoiceOptions(voices, values.voice || '', { blank: `Theo nhân vật / mặc định (${tts?.voice || 'config'})` })}</select>`)}
        ${Label('Nhạc nền (cả series)', 'AI, thư viện (mỗi tập tự chọn bài) hoặc 1 bài chung cho mọi tập. Đổi được sau.', html`<select name="music" class="${input}">
          <option value="">Theo config</option><option value="ai" ${values.music === 'ai' ? 'selected' : ''}>AI tạo (ACE-Step)</option>
          <option value="library" ${values.music === 'library' ? 'selected' : ''}>Thư viện — mỗi tập tự chọn bài</option>
          ${tracks.map((t) => html`<option value="track:${t.name}" ${values.music === `track:${t.name}` || (!values.music && values.music_track === t.name) ? 'selected' : ''}>${t.name}</option>`)}</select>`)}
      </div>
      ${engines ? Label('Engine & model', 'Dùng cho lập kế hoạch và các bước sáng tạo của mọi tập.',
        EngineFields(engines, { prefix: 'series_', value: { engine: values.engine, model: values.model, claude_model: values.claude_model },
          inherit: { engine: engines.default?.engine, model: engines.default?.creative?.model || engines.default?.local_model } })) : ''}
      ${engines ? ChatWarning((values.engine || engines.default?.engine) === 'chat') : ''}
      ${engines ? FallbackBox(usesFallbacks(values.engine, engines.default?.engine), Label('Model dự phòng', 'Model chính lỗi 503 / quá tải / hết quota → tự chuyển sang model này (lần lượt), không dừng series. Chỉ dùng khi engine là Local-AI; ✓ = model mạnh.',
        FallbackFields(engines, { prefix: 'series_', value: values.fallback_models || [], inherit: engines.default?.creative?.fallback_models || [] }))) : ''}
      <div class="grid sm:grid-cols-2 gap-4">
        ${Label('Tập lỗi: tự chạy lại', 'Lỗi thoáng qua (model viết sai, QA chưa đạt, render lỗi) → chờ 1 phút rồi tự “Chạy tiếp”.', html`
          <select name="auto_retry" class="${input}">${[0, 1, 2, 3].map((k) => html`<option value="${k}" ${Number(values.auto_retry ?? 2) === k ? 'selected' : ''}>${k ? `${k} lần` : 'Không'}</option>`)}</select>`)}
        ${Label('Vẫn lỗi sau các lần đó', '', html`<select name="on_fail" class="${input}">
          <option value="pause" ${values.on_fail === 'skip' ? '' : 'selected'}>Tạm dừng series, chờ tôi</option>
          <option value="skip" ${values.on_fail === 'skip' ? 'selected' : ''}>Bỏ qua tập đó, chạy tập sau</option></select>`)}
      </div>
      ${Label('Giới hạn token cả series', 'Trống = không giới hạn. Hết → series tạm dừng trước tập kế tiếp (dùng khi model trả phí).',
        html`<input name="max_tokens" type="number" min="1000" step="1000" value="${values.max_tokens || ''}" class="${input} sm:w-60" placeholder="vd 500000">`)}
      <div class="grid sm:grid-cols-2 gap-3">
        <label class="flex items-start gap-2 text-sm"><input type="checkbox" name="auto_approve" value="1" ${autoOn ? 'checked' : ''} class="mt-1">
          <span><b>🤖 Tự duyệt các tập</b><span class="block text-xs text-gray-500">Mỗi tập chạy thẳng tới video (góc theo kế hoạch, QA đạt thì qua).</span></span></label>
        <label class="flex items-start gap-2 text-sm"><input type="checkbox" name="review_plan" value="1" ${values.review_plan === false ? '' : 'checked'} class="mt-1">
          <span><b>Duyệt kế hoạch trước khi chạy</b><span class="block text-xs text-gray-500">Xem / sửa danh sách tập 1 lần (khuyên dùng). Bỏ tick = chạy thẳng.</span></span></label>
      </div>
      <p data-series-estimate class="text-xs text-indigo-600 dark:text-indigo-300">${estimateLine(n, estimate)}</p>
      <button type="submit" ${busy ? 'disabled' : ''} class="${PRIMARY}"><i data-lucide="${busy ? 'loader-circle' : 'list-video'}" class="${cls('w-4 h-4', busy && 'animate-spin')}"></i>${busy ? 'Đang tạo…' : 'Tạo series + lập kế hoạch'}</button>
    </form>`;
}

// engine chat: no model plans — the series is made and its page gives the prompt for the agent chat (ChatPlanBox)
export const ChatWarning = (shown) => html`<p data-series-chat-warn ${shown ? '' : 'hidden'} class="text-xs text-amber-700 dark:text-amber-300">
  💬 Engine <b>Agent chat</b> (mặc định của máy khi không thấy Claude CLI / local-ai-agent): không có model tự lập kế hoạch —
  bấm Tạo xong, trang series có <b>prompt để dán vào agent chat</b> (Claude Code / Codex mở thư mục dự án); agent lập kế hoạch,
  nộp và tự sửa tới khi đạt QA. Bước sáng tạo của từng tập cũng chờ agent chat làm, nên <b>Tự duyệt các tập</b> được bỏ tick (bật lại được).
  Muốn tự động: chọn <b>Claude</b> hoặc <b>Local-AI</b> + model ở trên, hoặc đặt mặc định ở <a href="#/system" class="underline">Trạng thái &amp; cấu hình → Engine &amp; model</a>.</p>`;

// engine chat, plan approved: one prompt for the agent to make every episode's creative steps (gateway/agent_work.py)
export function ChatRunBox(d) {
  const c = d.agent_chat;
  if (!c) return '';
  const w = c.waiting || [];
  return html`
    <div data-chat-run class="space-y-2">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <b class="text-sm text-gray-900 dark:text-gray-100">💬 Làm các tập bằng Agent chat</b>
        <button data-copy="${c.prompt}" class="${BTN} !text-xs"><i data-lucide="copy" class="w-3.5 h-3.5"></i>Chép prompt</button></div>
      ${w.length ? html`<p class="text-sm text-amber-700 dark:text-amber-300">⏳ Đang chờ agent: ${w.map((x, i) => html`${i ? ', ' : ''}<a href="#/videos/${x.job}" class="underline">#${x.job}</a> · ${STAGES[x.stage] || x.stage}`)}</p>`
        : html`<p class="text-xs text-gray-500">Chưa có bước nào chờ agent${d.series.state === 'approved' ? ' — gateway tạo tập 1 trong vài giây' : ' — runner đang làm asset / render, hoặc chờ bạn duyệt'}. Dán prompt trước cũng được: agent tự chờ rồi làm.</p>`}
      <pre class="whitespace-pre-wrap text-xs rounded-lg bg-gray-100 dark:bg-gray-950 p-3 text-gray-700 dark:text-gray-300">${c.prompt}</pre>
      <p class="text-xs text-gray-500">Dán 1 lần vào agent chat (Claude Code / Codex mở thư mục dự án): agent làm các bước sáng tạo của từng tập (Brief → Caption),
        runner tự làm asset / render; bước có cổng duyệt thì agent dừng, bạn duyệt trên trang video. Agent bị ngắt giữa chừng → dán lại prompt này.</p>
    </div>`;
}

// engine chat: plan through the agent chat (GET /api/series/<id> → plan_chat). Way 1: the agent runs the CLI itself
// (gateway.series_plan --print-prompt / --answer). Way 2: an agent without this repo — copy the full task, paste its answer.
export function ChatPlanBox(d) {
  const c = d.plan_chat;
  if (!c) return '';
  const s = d.series;
  const open = ['draft', 'plan_failed'].includes(s.state);
  return html`
    <details data-chat-plan class="space-y-3" ${open ? 'open' : ''}>
      <summary class="cursor-pointer font-semibold text-gray-900 dark:text-gray-100">💬 ${s.episodes?.length ? 'Lập lại kế hoạch bằng Agent chat' : 'Lập kế hoạch bằng Agent chat'}
        <span class="text-xs font-normal text-gray-500">engine của series là Agent chat — không có model tự lập</span></summary>
      <div class="space-y-1.5 pt-2">
        <div class="flex flex-wrap items-center justify-between gap-2"><b class="text-sm">1. Dán prompt này vào agent chat</b>
          <button data-copy="${c.agent_prompt}" class="${BTN} !text-xs"><i data-lucide="copy" class="w-3.5 h-3.5"></i>Chép prompt</button></div>
        <pre class="whitespace-pre-wrap text-xs rounded-lg bg-gray-100 dark:bg-gray-950 p-3 text-gray-700 dark:text-gray-300">${c.agent_prompt}</pre>
        <p class="text-xs text-gray-500">Agent (Claude Code / Codex… mở thư mục dự án) tự lấy đề bài, viết kế hoạch vào <code>${c.answer_file}</code>, nộp bằng
          <code>--answer</code> — chưa đạt QA thì lỗi hiện ở trên và agent sửa, nộp lại. Đạt → trang này hiện kế hoạch để duyệt
          (góp ý bằng <b>Lập lại kế hoạch</b> sẽ có trong đề bài lần sau).</p>
      </div>
      <details class="space-y-2">
        <summary class="cursor-pointer text-sm font-medium text-gray-800 dark:text-gray-200">2. Agent không chạy được lệnh trong dự án (vd chat trên web)? Chép đề bài, dán câu trả lời</summary>
        <div class="space-y-2 pt-1">
          <div class="flex flex-wrap gap-2">
            <button data-chat-plan-load class="${BTN} !text-xs"><i data-lucide="file-text" class="w-3.5 h-3.5"></i>Hiện đề bài đầy đủ</button>
            <button data-chat-plan-copy class="${BTN} !text-xs" hidden><i data-lucide="copy" class="w-3.5 h-3.5"></i>Chép đề bài</button>
          </div>
          <textarea data-chat-plan-prompt readonly rows="6" hidden class="${input} font-mono !text-xs"></textarea>
          <form data-chat-plan-form class="space-y-2">
            <textarea name="answer" rows="6" class="${input} font-mono !text-xs" placeholder="Dán câu trả lời của agent: <<<FILE series_plan.json>>> … <<<END>>>"></textarea>
            <button type="submit" class="${PRIMARY}"><i data-lucide="upload" class="w-4 h-4"></i>Nộp kế hoạch (QA)</button>
          </form>
        </div>
      </details>
    </details>`;
}

const OUTLINE_EXAMPLE = `Nhân vật:
- Tùng (24 tuổi): bán bánh mì đầu hẻm, thật thà, hay hiểu sai ý người khác. Tóc rối, áo polo xanh bạc màu.
- Vy (22 tuổi): tiểu thư nhà họ Phạm, lanh lợi, bướng. Tóc dài gợn sóng, áo lụa kem.
- Bà Phạm: mẹ Vy, khó tính, muốn gả Vy cho Khôi.
Bối cảnh: Sài Gòn bây giờ, biệt thự nhà họ Phạm và con hẻm nhỏ.
Tập 1: Vy chọn Tùng làm bạn trai giả để thoát hôn nhân sắp đặt.
Tập 2: Bữa cơm ra mắt — Tùng làm đổ ly rượu lên váy bà Phạm.
…
Kết: Tùng đổi đời nhờ chính tiệm bánh mì; Vy chọn anh thật.`;

// Nhân vật & phác thảo (series.outline, ≤ 12000 chars): what the person already has — the plan follows it. Typed, or
// read from a file (.txt / .md / .docx → PUT /api/outline/extract; SeriesView fills the textarea). Not a <label>: the
// file button inside would focus the textarea.
export const OUTLINE_MAX = 12000;   // owner 2026-12-09 (SPEC; was 6000)
// n / 12000 ký tự · ≈ syllables · how long the voice reads it (tts.syllables_per_s 4.75 — = apps/app readingEstimate)
export function outlineCount(text) {
  const n = (text.match(/[\p{L}\p{N}]+/gu) || []).length;
  const s = n / 4.75;
  const time = s < 60 ? `${Math.max(1, Math.round(s))} giây` : `${(Math.round(s / 6) / 10).toString().replace('.', ',')} phút`;
  return `${text.length}/${OUTLINE_MAX} ký tự` + (n ? ` · ≈ ${n} âm tiết · đọc ≈ ${time}` : '');
}
export function OutlineField(story, value = '', name = 'outline') {
  const hint = story ? 'Mô tả nhân vật (tên, vai, tính cách, ngoại hình), bối cảnh, diễn biến / từng tập, kết truyện — viết tự do hoặc chọn file. Model GIỮ ĐÚNG những gì bạn viết, chỉ tự nghĩ phần còn trống. Liệt kê nhân vật mỗi người 1 dòng “Tên: …” để studio kiểm tên.'
    : 'Các ý / câu hỏi muốn có, thứ tự tập… — viết hoặc chọn file. Model bám theo, chỉ thêm phần còn trống.';
  return html`
    <div data-outline class="space-y-1.5">
      <span class="block text-sm font-medium text-gray-800 dark:text-gray-200">${story ? 'Nhân vật & phác thảo (tuỳ chọn)' : 'Dàn ý / ghi chú (tuỳ chọn)'}</span>
      <textarea name="${name}" rows="${value ? 10 : 5}" maxlength="${OUTLINE_MAX}" class="${input} font-normal" placeholder="${story ? OUTLINE_EXAMPLE : 'vd: Tập 1 về cà phê buổi sáng, tập 2 về ngủ trưa…'}">${value}</textarea>
      <div class="flex flex-wrap items-center gap-2 text-xs text-gray-500">
        <label class="${BTN} !text-xs cursor-pointer"><i data-lucide="file-text" class="w-3.5 h-3.5"></i>Chọn file (.txt, .md, .docx)
          <input type="file" accept=".txt,.md,.docx,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document" data-outline-file class="hidden"></label>
        <span data-outline-count>${outlineCount(value)}</span>
      </div>
      <span class="block text-xs text-gray-500">${hint}</span>
    </div>`;
}

// detail page: the outline the plan follows — read, edit, save (and plan again while no episode is made)
export function OutlineBox(s, running = false) {
  const story = s.settings?.mode === 'story';
  const can = !['done', 'cancelled'].includes(s.state);
  const replan = modeSwitchable(s, running);
  return html`
    <details data-outline-box class="space-y-2" ${s.outline ? '' : 'open'}>
      <summary class="cursor-pointer font-semibold text-gray-900 dark:text-gray-100">${story ? 'Nhân vật & phác thảo của bạn' : 'Dàn ý / ghi chú của bạn'}
        <span class="text-xs font-normal text-gray-500">${s.outline ? `${s.outline.length} ký tự — kế hoạch bám theo` : 'chưa có — model tự nghĩ toàn bộ'}</span></summary>
      ${can ? html`<form data-outline-form class="space-y-2 pt-2">
        ${OutlineField(story, s.outline || '', 'outline_text')}
        <div class="flex flex-wrap gap-2">
          ${replan ? html`<button type="submit" value="replan" class="${PRIMARY}"><i data-lucide="refresh-cw" class="w-4 h-4"></i>Lưu & lập lại kế hoạch</button>` : ''}
          <button type="submit" value="save" class="${BTN}"><i data-lucide="save" class="w-4 h-4"></i>Lưu</button>
          ${replan ? '' : html`<span class="text-xs text-gray-500">Đã có tập được làm — phác thảo dùng khi sửa / lập các tập chưa làm.</span>`}
        </div></form>`
        : html`<pre class="whitespace-pre-wrap text-sm text-gray-700 dark:text-gray-300 pt-2">${s.outline || '—'}</pre>`}
    </details>`;
}

export function readSeriesForm(form) {
  const f = new FormData(form);
  const s = (k) => String(f.get(k) || '').trim();
  const music = s('music');
  return {
    theme: s('theme'), outline: s('outline') || null, mode: s('mode') === 'story' ? 'story' : 'facts', episodes: Number(s('episodes')) || 5, duration: Number(s('duration')) || 60, audience: s('audience') || null,
    character: s('character') || null, voice: s('voice') || null, channel: s('channel') || null,
    music: music === 'ai' || music === 'library' ? music : null, music_track: music.startsWith('track:') ? music.slice(6) : null,
    engine: s('series_engine') || null, model: s('series_model') || null, claude_model: s('series_claude_model') || null,
    fallback_models: readFallbacks(s, 'series_'),
    auto_approve: f.get('auto_approve') === '1', review_plan: f.get('review_plan') === '1',
    max_tokens: Number(s('max_tokens')) || null,
    auto_retry: f.get('auto_retry') == null ? 2 : Number(s('auto_retry')), on_fail: s('on_fail') || 'pause',
  };
}

// Trang Series (#/series): the list first; the create form only after "Tạo series" (or #/series?new=1, e.g. from a
// channel page). form = the SeriesForm html, drawn by the view (it keeps the typed values).
export function SeriesListPage({ list = null, showForm = false, channel = '', form = '', box = '' } = {}) {
  const empty = list !== null && !list.length;
  return html`
    <div class="p-4 lg:p-6 max-w-5xl mx-auto space-y-5">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div class="min-w-0 flex-1">
          <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">Series video</h2>
          <p class="text-sm text-gray-500">1 chủ đề lớn → N tập nối nhau (tập trước kết bằng câu hỏi của tập sau). Model lập kế hoạch: research chung + danh sách tập (series truyện: nhân vật, bối cảnh + diễn biến từng tập); bạn duyệt 1 lần rồi các tập chạy như video thường.</p>
        </div>
        ${showForm ? '' : html`<button data-action="series-new" class="${PRIMARY} !py-2"><i data-lucide="plus" class="w-4 h-4"></i>Tạo series</button>`}
      </div>
      ${showForm ? html`<div class="${box}" data-part="series-new">
        <div class="flex items-center justify-between gap-2 mb-3"><b class="text-sm text-gray-900 dark:text-gray-100">Tạo series mới</b>
          <button data-action="series-new-close" class="${BTN} !text-xs"><i data-lucide="x" class="w-3.5 h-3.5"></i>Đóng</button></div>
        ${form}</div>` : ''}
      ${channel ? html`<div class="flex items-center gap-3 rounded-lg border border-indigo-500/30 bg-indigo-500/5 px-3 py-2 text-sm">
        <span>📺 Series của kênh <a href="#/channels/${channel}" class="text-indigo-500 hover:underline font-medium">${channel}</a></span>
        <a href="#/series" class="ml-auto text-xs text-gray-500 hover:underline">Xem tất cả</a></div>` : ''}
      <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        ${list === null ? html`<p class="text-sm text-gray-500">Đang tải…</p>` : list.map(SeriesCard)}
      </div>
      ${empty ? html`<div class="text-center space-y-3 py-8">
        <p class="text-sm text-gray-500">${channel ? 'Kênh này chưa có series nào.' : 'Chưa có series nào.'}</p>
        ${showForm ? '' : html`<button data-action="series-new" class="${PRIMARY}"><i data-lucide="plus" class="w-4 h-4"></i>Tạo series đầu tiên</button>`}</div>` : ''}
    </div>`;
}

export function SeriesCard(c) {
  return html`
    <a href="#/series/${c.id}" class="block rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 hover:border-indigo-500/50 space-y-2">
      <div class="flex items-center gap-2 flex-wrap"><span class="font-mono text-xs text-gray-500">${c.id}</span>${StateBadge(c.state)}
        ${c.settings?.mode === 'story' ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-fuchsia-500/15 text-fuchsia-600 dark:text-fuchsia-300">📖 Truyện</span>` : ''}
        ${c.settings?.auto_approve ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500 text-white">🤖 Tự duyệt</span>` : ''}
        ${c.settings?.channel ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300">📺 ${c.settings.channel}</span>` : ''}</div>
      <div class="font-semibold text-gray-900 dark:text-gray-100">${c.title || c.theme}</div>
      ${c.title ? html`<div class="text-xs text-gray-500">${c.theme}</div>` : ''}
      <div class="text-xs text-gray-500">${c.done}/${c.episodes} tập · ${c.settings?.duration_s}s/tập${c.hashtag ? ` · ${c.hashtag}` : ''} · ${timeAgo(Date.parse(c.created) / 1000)}</div>
      ${c.issues ? html`<div class="text-xs text-red-500">${c.issues} lỗi kế hoạch</div>` : ''}
    </a>`;
}

// ---- plan: episodes (editable while review / approved / plan_failed) + research pool
const EP_STATE = { planned: ['chưa tạo', 'bg-gray-500/15 text-gray-500'], created: ['đã tạo', 'bg-sky-500/15 text-sky-500'],
  running: ['đang làm', 'bg-indigo-500/15 text-indigo-500'], done: ['xong', 'bg-emerald-500/15 text-emerald-600'],
  failed: ['lỗi / bị huỷ', 'bg-red-500/15 text-red-500'], skipped: ['bỏ qua', 'bg-gray-500/15 text-gray-500'] };

export function EpisodeStatus(e, job) {
  const [t, c] = EP_STATE[e.status || 'planned'] || EP_STATE.planned;
  const step = job && e.status !== 'done' ? `${job.done}/${job.total} · ${STAGES[job.stage] || job.stage || ''}${job.progress ? ` · ${progressLine(job.progress)}` : ''}` : '';
  return html`<span class="${cls('text-[11px] px-2 py-0.5 rounded-full font-medium', c)}">${t}</span>${e.retries ? html`<span class="text-[11px] text-amber-500" title="Runner đã tự chạy lại job này sau lỗi">🔁 ${e.retries}</span>` : ''}${step ? html`<span class="text-[11px] text-gray-500">${step}</span>` : ''}`;
}

export const lockedCount = (eps) => (eps || []).filter((e) => e.status && e.status !== 'planned').length;

// label + hint of an episode's fields. The 1st episode has no "previous" line, the last no line to the next one (QA: empty):
// those inputs are not shown — saving sends '' for them.
const EP_TEXT = {
  facts: {
    question: ['Câu hỏi chính của tập', 'Video trả lời đúng câu hỏi này.'],
    angle: ['Góc kể', 'vd bóc mẽ huyền thoại, thí nghiệm, mẹo áp dụng ngay'],
    recap: ['Câu nhắc tập trước (tuỳ chọn)', '1 câu ≤ 2 giây ngay sau câu mở đầu — không mở video bằng “ở phần trước”.'],
    loop: (k) => [`Câu hỏi dẫn sang tập ${k}`, `Cuối video hỏi lại ý câu hỏi của tập ${k} để người xem mở tiếp.`],
  },
  story: {
    question: ['Điều người xem muốn biết (tuỳ chọn)', 'Giúp tập xoay quanh 1 xung đột — không hiện trên video.'],
    angle: ['Cách kể / cảm xúc', 'vd hài tình huống, kể qua mắt quản gia, căng thẳng nhịp nhanh'],
    recap: ['Câu nối tập trước (tuỳ chọn)', '1 câu ngắn ngay sau cảnh mở đầu để người mới xem bắt kịp. Trống = model tự viết từ cliffhanger tập trước.'],
    loop: (k) => [`Cliffhanger → tập ${k}`, 'Tiết lộ, tình huống treo hoặc thoại bỏ lửng — không cần là câu hỏi.'],
  },
};

export function PlanEditor(s, research, { editable = true, jobs = {} } = {}) {
  const facts = Object.fromEntries((research?.facts || []).map((f) => [f.id, f]));
  const story = s.settings?.mode === 'story';       // truyện: diễn biến (beats) thay cho fact
  const T = EP_TEXT[story ? 'story' : 'facts'];
  const eps = s.episodes || [];
  const locked = lockedCount(eps);                  // running / paused: the episodes already made stay as they are
  return html`
    <form data-plan-form class="space-y-3">
      <div class="grid sm:grid-cols-[minmax(0,1fr)_16rem] gap-3">
        ${Label('Tên series', '', html`<input name="title" maxlength="120" value="${s.title || ''}" class="${small}" ${editable ? '' : 'disabled'}>`)}
        ${Label('Hashtag series', 'không dấu, chữ thường', html`<input name="hashtag" maxlength="41" value="${s.hashtag || ''}" class="${small}" ${editable ? '' : 'disabled'}>`)}
      </div>
      ${eps.map((e, i) => html`
        <fieldset data-ep="${i}" class="${cls('rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2', i < locked && 'opacity-75')}" ${editable && i >= locked ? '' : 'disabled'}>
          <div class="flex items-center gap-2">
            <b class="text-sm text-gray-800 dark:text-gray-100">Tập ${i + 1}/${eps.length}</b>
            ${EpisodeStatus(e, e.job ? jobs[e.job] : null)}
            ${e.job ? html`<a href="#/videos/${e.job}" class="text-xs text-indigo-500 hover:underline">#${e.job} →</a>` : ''}
            <span class="flex-1"></span>
            ${editable && i >= locked ? html`
              <button type="button" data-sa="up" data-i="${i}" class="p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800" title="Lên" ${i > locked ? '' : 'disabled'}><i data-lucide="arrow-up" class="w-4 h-4"></i></button>
              <button type="button" data-sa="down" data-i="${i}" class="p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800" title="Xuống" ${i < eps.length - 1 ? '' : 'disabled'}><i data-lucide="arrow-down" class="w-4 h-4"></i></button>
              <button type="button" data-sa="remove" data-i="${i}" class="p-1 rounded hover:bg-red-500/10 text-red-500" title="Bỏ tập" ${eps.length > 3 ? '' : 'disabled'}><i data-lucide="trash-2" class="w-4 h-4"></i></button>`
              : editable ? html`<span class="text-[11px] text-gray-500">đã làm — giữ nguyên</span>` : ''}
          </div>
          <div class="grid sm:grid-cols-2 gap-2">
            ${Label('Tiêu đề (≤ 60 ký tự)', '', html`<input name="title_${i}" maxlength="120" value="${e.title}" class="${small}">`)}
            ${Label(T.question[0], T.question[1],
              html`<input name="question_${i}" maxlength="300" value="${e.question || ''}" class="${small}" placeholder="${story ? 'trống = model tự suy từ diễn biến' : ''}">`)}
          </div>
          ${Label(T.angle[0], T.angle[1], html`<input name="angle_${i}" maxlength="500" value="${e.angle}" class="${small}">`)}
          ${story ? Label('Diễn biến (mỗi dòng 1 beat, 3–6 dòng)', 'Chuyện gì xảy ra trong tập, theo thứ tự, có tên nhân vật.',
            html`<textarea name="beats_${i}" rows="4" class="${small}">${(e.beats || []).join('\n')}</textarea>`) : ''}
          ${i > 0 || i < eps.length - 1 ? html`<div class="grid sm:grid-cols-2 gap-2">
            ${i > 0 ? Label(T.recap[0], T.recap[1], html`<input name="recap_${i}" maxlength="300" value="${e.recap || ''}" class="${small}">`) : ''}
            ${i < eps.length - 1 ? Label(T.loop(i + 2)[0], T.loop(i + 2)[1],
              html`<input name="open_loop_${i}" maxlength="300" value="${e.open_loop || ''}" class="${small}">`) : ''}
          </div>` : ''}
          ${story ? '' : Label('Fact của tập (mã, cách nhau dấu phẩy)', html`${(e.fact_ids || []).map((id) => html`<span class="block">${id}: ${facts[id]?.claim_vi || '— không có trong research'}</span>`)}`,
            html`<input name="facts_${i}" value="${(e.fact_ids || []).join(', ')}" class="${small} font-mono">`)}
        </fieldset>`)}
      ${editable ? html`
        <div class="flex flex-wrap gap-2">
          <button type="button" data-sa="add" class="${BTN}" ${eps.length >= 10 ? 'disabled' : ''}><i data-lucide="plus" class="w-4 h-4"></i>Thêm tập</button>
          <button type="submit" class="${BTN}"><i data-lucide="save" class="w-4 h-4"></i>Lưu & kiểm tra kế hoạch</button>
        </div>` : ''}
    </form>`;
}

// from = first editable index (running series: the made episodes before it are not in the form / not sent)
export function readPlan(form, count, from = 0) {
  const f = new FormData(form);
  const s = (k) => String(f.get(k) || '').trim();
  return {
    title: s('title'), hashtag: s('hashtag'),
    episodes: Array.from({ length: count - from }, (_, k) => k + from).map((i) => ({
      title: s(`title_${i}`), question: s(`question_${i}`), angle: s(`angle_${i}`), recap: s(`recap_${i}`), open_loop: s(`open_loop_${i}`),
      fact_ids: s(`facts_${i}`).split(/[\s,;]+/).filter(Boolean),
      beats: s(`beats_${i}`).split('\n').map((x) => x.trim()).filter(Boolean),
    })),
  };
}

export const blankEpisode = () => ({ title: 'Tập mới', question: 'Câu hỏi của tập?', angle: 'góc kể', fact_ids: [], beats: [], recap: '', open_loop: '' });

// story series: characters, setting, logline (the ending stays folded: it spoils the last episode)
export function StoryBible(b) {
  if (!b) return html`<p class="text-sm text-gray-500">Chưa có bối cảnh truyện.</p>`;
  return html`
    <div class="space-y-3 text-sm">
      <p class="text-gray-800 dark:text-gray-200">${b.logline}</p>
      <p class="text-xs text-gray-500">${b.genre} · ${b.tone}</p>
      <p class="text-gray-700 dark:text-gray-300"><b>Bối cảnh:</b> ${b.setting}</p>
      <ul class="grid sm:grid-cols-2 gap-2">
        ${(b.characters || []).map((c) => html`<li class="rounded-lg border border-gray-200 dark:border-gray-800 p-2.5 space-y-0.5">
          <div><b class="text-gray-900 dark:text-gray-100">${c.name}</b> <span class="text-xs text-gray-500">— ${c.role}</span></div>
          <div class="text-xs text-gray-600 dark:text-gray-400">${c.traits}${c.want ? ` · muốn: ${c.want}` : ''}</div>
          <div class="text-[11px] text-gray-500 italic">Mặt: ${c.look}</div>
          ${c.outfit ? html`<div class="text-[11px] text-gray-500 italic">Đồ thường ngày: ${c.outfit} (cảnh có dịp riêng tự đổi)</div>` : ''}</li>`)}
      </ul>
      ${(b.rules || []).length ? html`<ul class="text-xs text-gray-500 list-disc pl-4">${b.rules.map((r) => html`<li>${r}</li>`)}</ul>` : ''}
      <details class="text-sm"><summary class="cursor-pointer text-gray-500">Kết truyện (tập cuối)</summary><p class="pt-1 text-gray-700 dark:text-gray-300">${b.ending}</p></details>
    </div>`;
}

// whole series: machine time, tokens (episodes + planning), minutes left
export function TotalsLine(t) {
  if (!t) return '';
  const parts = [`${t.done}/${t.episodes} tập xong`];
  if (t.work_s) parts.push(`⏱ máy ${span(t.work_s)}${t.total_s > t.work_s + 60 ? ` (tính cả chờ: ${span(t.total_s)})` : ''}`);
  if (t.tokens) parts.push(`🔤 ${tokens(t.tokens)} token${t.cost_usd ? ` · $${t.cost_usd.toFixed(2)}` : ''}`);
  if (t.left_s) parts.push(`còn ~${span(t.left_s)} (ước tính)`);
  return parts.join(' · ');
}

// the episodes as videos, in order: thumbnail, Phần k/N, status, time + tokens, link to the job
export function Timeline(d) {
  const eps = d.series.episodes || [];
  if (!eps.length) return '';
  const n = eps.length;
  return html`
    <div class="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-5">
      ${eps.map((e) => {
        const j = e.job ? (d.jobs || {})[e.job] : null;
        const body = html`
          <div class="relative aspect-[9/16] rounded-lg overflow-hidden bg-gradient-to-br from-indigo-900/60 to-gray-900">
            ${j?.thumbnail ? html`<img src="${fileUrl(e.job, j.thumbnail, j.files_v)}" alt="" loading="lazy" class="absolute inset-0 w-full h-full object-cover">` : ''}
            <span class="absolute top-1.5 left-1.5 text-[10px] px-1.5 py-0.5 rounded bg-black/60 text-white font-semibold">Phần ${e.n}/${n}</span>
            <div class="absolute inset-x-0 bottom-0 p-2 bg-gradient-to-t from-black/90 to-transparent space-y-1">
              <div class="text-xs text-white font-medium leading-snug">${e.title}</div>
              <div class="flex flex-wrap items-center gap-1">${EpisodeStatus(e, j)}</div>
              ${j && costLine(j) ? html`<div class="text-[10px] text-gray-300">${costLine(j)}</div>` : ''}
            </div>
          </div>`;
        return e.job ? html`<a href="#/videos/${e.job}" class="block hover:opacity-90">${body}</a>` : html`<div class="opacity-80">${body}</div>`;
      })}
    </div>`;
}

export function ResearchPool(research) {
  if (!research?.facts?.length) return html`<p class="text-sm text-gray-500">Chưa có research chung.</p>`;
  return html`
    <ul class="space-y-1.5 text-sm">
      ${research.facts.map((f) => html`<li><span class="font-mono text-xs text-gray-500">${f.id}</span> ${f.claim_vi}
        <span class="text-xs text-gray-500">— ${f.source?.citation}${/^https?:\/\//.test(f.source?.url || '') ? html` · <a href="${f.source.url}" target="_blank" rel="noopener" class="text-indigo-500 hover:underline">nguồn</a>` : ''}</span></li>`)}
    </ul>`;
}

// "Local-AI · gemini-3.1-flash-lite" (api:<account>:<model> → the model), or the default the series falls back to
export function engineLine(st = {}) {
  if (!st.engine) return 'theo mặc định (Trạng thái & cấu hình)';
  const model = st.engine === 'claude' ? st.claude_model : st.engine === 'local' ? st.model : '';
  const fb = st.engine === 'local' && (st.fallback_models || []).length ? ` · dự phòng: ${st.fallback_models.map((m) => m.split(':').pop()).join(', ')}` : '';
  return `${ENGINE_LABEL[st.engine] || st.engine}${model ? ` · ${String(model).split(':').pop()}` : ''}${fb}`;
}

// warnings of the plan: each with a recommended fix (plan_advice) gets a card — what is wrong, what we propose, and
// “Đồng ý sửa theo đề xuất” (the model edits only that, the plan comes back for review). Others: one line as before.
// The button needs a plan no episode was made from (studio/series.replan_blocker); otherwise the proposal is for a hand edit.
export function Advice(s, running = false) {
  const advice = s.plan_advice || [];
  const texts = new Set(advice.map((a) => a.text));
  const plain = (s.plan_warnings || []).filter((w) => !texts.has(w));
  const can = modeSwitchable(s, running);
  if (!advice.length && !plain.length) return '';
  return html`
    <div class="space-y-2">
      ${advice.length ? html`<div class="flex flex-wrap items-center gap-2"><b class="text-xs text-amber-600 dark:text-amber-400">Lưu ý kèm đề xuất (${advice.length})</b>
        ${can && advice.length > 1 ? html`<button data-sa="fix" data-id="" class="${PRIMARY} !py-1 !text-xs"><i data-lucide="wand-sparkles" class="w-3.5 h-3.5"></i>Đồng ý tất cả đề xuất</button>` : ''}</div>` : ''}
      ${advice.map((a) => html`
        <div class="rounded-lg border border-amber-500/30 bg-amber-500/5 p-2.5 text-xs space-y-1.5">
          <div class="text-amber-700 dark:text-amber-300">⚠ ${a.text}</div>
          <div class="text-gray-700 dark:text-gray-200"><b>💡 Đề xuất:</b> ${a.fix}</div>
          ${can ? html`<div class="flex flex-wrap items-center gap-2 pt-0.5">
              <button data-sa="fix" data-id="${a.id}" class="${PRIMARY} !py-1 !text-xs"><i data-lucide="check" class="w-3.5 h-3.5"></i>Đồng ý sửa theo đề xuất</button>
              <span class="text-gray-500">model chỉ sửa chỗ này, phần khác giữ nguyên — xong bạn duyệt lại · hoặc tự sửa ở kế hoạch bên dưới</span></div>`
            : html`<div class="text-gray-500">Đã có tập được làm — sửa tay các tập chưa làm ở kế hoạch bên dưới.</div>`}
        </div>`)}
      ${plain.length ? html`<div class="text-xs text-amber-600 dark:text-amber-400">${plain.map((w) => html`<div>⚠ ${w}</div>`)}</div>` : ''}
    </div>`;
}

// the plan failed because of the model / provider (503, timeout…), not because of QA → offer to change the model there
export const modelFailed = (s) => (s.plan_issues || []).some((i) => i.startsWith('Model lỗi'));

// facts ⇄ story (studio/series.set_mode): only before any episode is made — made videos would not follow the new plan
export const modeSwitchable = (s, running = false) => !running && ['draft', 'review', 'approved', 'plan_failed'].includes(s.state)
  && !(s.episodes || []).some((e) => e.job);
export const MODE_LABEL = { facts: 'kiến thức có nguồn', story: 'truyện nhiều tập' };

// 📺 Kênh của series (CHANNEL-PLAN P1): its own (settings.channel), else the default one — "Đổi kênh" opens the picker
export function ChannelRow(d) {
  const c = d.channel || {};
  const s = d.series;
  const name = c.id ? html`<a href="#/channels/${c.id}" class="font-medium text-gray-800 dark:text-gray-200 hover:underline">${c.name || c.id}</a>` : '';
  return html`<p class="text-xs text-gray-500">📺 Kênh: ${c.own ? name
    : c.id ? html`theo kênh mặc định — ${name}` : html`chưa có kênh <a href="#/channels" class="text-indigo-500 hover:underline">(tạo kênh)</a>`}
    <button data-sa="channel" class="${BTN} !py-0.5 !px-2 !text-xs ml-1"><i data-lucide="tv" class="w-3.5 h-3.5"></i>${c.own ? 'Đổi kênh' : 'Chọn kênh'}</button></p>`;
}

export function SeriesHeader(d) {
  const s = d.series;
  const st = s.settings;
  const running = (d.tasks || []).length > 0;
  const u = d.usage;
  return html`
    <div class="space-y-2">
      <div class="flex items-center gap-2 flex-wrap"><a href="#/series" class="text-sm text-indigo-500 hover:underline">← Series</a>
        <span class="font-mono text-xs text-gray-500">${s.id}</span>${StateBadge(running ? 'planning' : s.state)}
        ${st.mode === 'story' ? html`<span class="text-[11px] px-2 py-0.5 rounded-full bg-fuchsia-500/15 text-fuchsia-600 dark:text-fuchsia-300">📖 Truyện nhiều tập</span>` : ''}
        ${st.pipeline === 'animation' ? html`<span class="text-[11px] px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-600 dark:text-indigo-300"
          title="Mỗi tập là một tập hoạt hình rối (docs/ANIMATION-PLAN.md)">🎭 Hoạt hình · ${(st.cast || []).join(', ')} · ${st.aspect || '9:16'}</span>` : ''}</div>
      <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">${s.title || s.theme}</h2>
      ${s.state === 'approved' && !(s.episodes || []).some((e) => e.job) ? html`<p class="text-sm text-emerald-700 dark:text-emerald-300">${d.runner_busy
        ? html`⏳ Chờ chạy: runner đang bận <a href="#/videos/${d.runner_busy.job}" class="underline">#${d.runner_busy.job}</a>${d.runner_busy.stage ? ` · ${STAGES[d.runner_busy.stage] || d.runner_busy.stage}` : ''} — runner làm 1 việc một lúc, xong bước đó là tạo tập 1.`
        : '⏳ Runner tạo tập 1 trong vài giây.'}</p>` : ''}
      <p class="text-sm text-gray-500">${s.theme} · ${st.episodes} tập × ${st.duration_s}s · ${st.audience}${st.channel ? html` · <a href="#/channels/${st.channel}" class="hover:underline">📺 ${st.channel}</a>` : ''}${st.character ? ` · 👤 ${st.character}` : ''}${st.voice ? ` · 🎙 ${st.voice}` : ''}
        · ${st.auto_approve ? '🤖 tự duyệt các tập' : 'duyệt từng tập'}</p>
      ${d.totals && ['running', 'paused', 'done'].includes(s.state) ? html`<p class="text-sm text-gray-700 dark:text-gray-300">${TotalsLine(d.totals)}</p>` : ''}
      <p class="text-xs text-gray-500">${['running', 'paused', 'done'].includes(s.state) ? '' : estimateLine(st.episodes, d.estimate)}${u ? `${['running', 'paused', 'done'].includes(s.state) ? '' : ' · '}lập kế hoạch: ${u.calls} lần gọi, ${tokens(u.tokens)} token` : ''}</p>
      ${(s.plan_issues || []).length ? html`<div class="rounded-lg border border-red-500/30 bg-red-500/5 p-2.5 text-xs space-y-0.5">
        <b class="text-red-600 dark:text-red-400">Kế hoạch chưa đạt (${s.plan_issues.length})</b>${s.plan_issues.map((i) => html`<div class="text-red-600 dark:text-red-400">✘ ${i}</div>`)}
        ${modelFailed(s) ? html`<div class="pt-1.5 flex flex-wrap items-center gap-2"><span class="text-gray-600 dark:text-gray-300">Lỗi từ model / provider (${engineLine(st)}) — đổi sang model khác rồi lập lại:</span>
          <button data-sa="engine" class="${PRIMARY}"><i data-lucide="brain" class="w-4 h-4"></i>Đổi model & lập lại</button></div>` : ''}</div>` : ''}
      ${Advice(s, running)}
      ${(d.link_warnings || []).length ? html`<div class="rounded-lg border border-amber-500/30 bg-amber-500/5 p-2.5 text-xs space-y-0.5">
        <b class="text-amber-600 dark:text-amber-400">Tập đã sửa có thể lệch với tập kề (${d.link_warnings.length})</b>
        ${d.link_warnings.map((w) => html`<div class="text-amber-700 dark:text-amber-300">⚠ ${w.text} <a href="#/videos/${w.job}" class="underline">#${w.job}</a></div>`)}</div>` : ''}
      <p class="text-xs text-gray-500">🔁 Tập lỗi tự chạy lại ${(st.auto_retry ?? 2) ? `${st.auto_retry ?? 2} lần` : 'không'} · vẫn lỗi: ${st.on_fail === 'skip' ? 'bỏ qua tập, chạy tiếp' : 'tạm dừng series'}
        <button data-sa="retry" class="ml-1 text-indigo-500 hover:underline">đổi</button></p>
      ${ChannelRow(d)}
      <p class="text-xs text-gray-500">🎵 Nhạc nền: ${d.music_label || 'theo config'}
        ${['done', 'cancelled'].includes(s.state) ? '' : html`<button data-sa="music" class="ml-1 text-indigo-500 hover:underline">đổi</button>`}</p>
      <p class="text-xs text-gray-500">🧠 Engine & model: ${engineLine(st)}
        ${['done', 'cancelled'].includes(s.state) ? '' : html`<button data-sa="engine" class="ml-1 px-1.5 py-0.5 rounded border border-indigo-500/40 text-indigo-500 hover:bg-indigo-500/10">đổi model</button>`}</p>
      ${d.budget ? html`<p class="text-xs text-gray-500">🔤 Ngân sách: ${d.budget.max_tokens ? `${tokens(d.budget.used)} / ${tokens(d.budget.max_tokens)} token${d.budget.left <= 0 ? ' — đã hết' : ''}` : `${tokens(d.budget.used)} token · không giới hạn`}
        <button data-sa="budget" class="ml-1 text-indigo-500 hover:underline">đổi</button></p>` : ''}
      <div class="flex flex-wrap gap-2 pt-1">
        ${running ? html`<button data-sa="log" data-task="${d.tasks[0].id}" class="${BTN}"><i data-lucide="loader-circle" class="w-4 h-4 animate-spin"></i>Đang lập kế hoạch — xem nhật ký</button>` : ''}
        ${!running && s.state === 'review' ? html`<button data-sa="approve" class="${PRIMARY}" ${(s.plan_issues || []).length ? 'disabled' : ''}>
          <i data-lucide="play" class="w-4 h-4"></i>Duyệt kế hoạch & chạy</button>` : ''}
        ${s.state === 'running' || s.state === 'approved' ? html`<button data-sa="pause" class="${BTN}"><i data-lucide="pause" class="w-4 h-4"></i>Tạm dừng series</button>` : ''}
        ${s.state === 'paused' ? html`<button data-sa="resume" class="${PRIMARY}" ${(s.episodes || []).some((e) => e.status === 'failed') ? 'disabled title="Tập lỗi: chạy tiếp job đó hoặc Bỏ qua tập lỗi"' : ''}>
          <i data-lucide="play" class="w-4 h-4"></i>Chạy tiếp</button>` : ''}
        ${['paused', 'running'].includes(s.state) && (s.episodes || []).some((e) => ['failed', 'created', 'running'].includes(e.status)) ? html`<button data-sa="skip" class="${BTN}">
          <i data-lucide="skip-forward" class="w-4 h-4"></i>${(s.episodes || []).some((e) => e.status === 'failed') ? 'Bỏ qua tập lỗi' : 'Bỏ qua tập đang làm'}</button>` : ''}
        ${!running && !['running', 'done', 'cancelled'].includes(s.state) ? html`<button data-sa="replan" class="${BTN}"><i data-lucide="refresh-cw" class="w-4 h-4"></i>${s.state === 'draft' ? 'Lập kế hoạch' : 'Lập lại kế hoạch'}</button>` : ''}
        ${modeSwitchable(s, running) && st.pipeline !== 'animation' ? html`<button data-sa="mode" data-mode="${st.mode === 'story' ? 'facts' : 'story'}" class="${BTN}" title="Chỉ đổi được khi chưa có tập nào được làm — kế hoạch hiện tại được cất lại, model lập kế hoạch mới">
          <i data-lucide="${st.mode === 'story' ? 'book-open-check' : 'book-open'}" class="w-4 h-4"></i>${st.mode === 'story' ? 'Đổi sang series kiến thức' : 'Đổi sang series truyện'}</button>` : ''}
        ${(s.episodes || []).some((e) => e.status === 'done') ? html`<button data-sa="copy-captions" class="${BTN}"><i data-lucide="copy" class="w-4 h-4"></i>Sao chép caption cả bộ</button>
          <a href="#/videos?series=${s.id}" class="${BTN}"><i data-lucide="clapperboard" class="w-4 h-4"></i>Xem ở Video của tôi</a>` : ''}
        ${!['done', 'cancelled'].includes(s.state) ? html`<button data-sa="cancel" class="${BTN} text-red-500"><i data-lucide="x" class="w-4 h-4"></i>Huỷ series</button>` : ''}
      </div>
      ${s.state === 'approved' ? html`<p class="text-xs text-gray-500">Đã duyệt — runner đang tạo tập 1 (vài giây).</p>` : ''}
      ${['running', 'paused', 'done'].includes(s.state) ? html`<p class="text-xs text-gray-500">${(s.episodes || []).filter((e) => e.status === 'done').length}/${(s.episodes || []).length} tập xong · mỗi tập là 1 video thường (bấm #job để mở).</p>` : ''}
    </div>`;
}

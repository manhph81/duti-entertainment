// Kênh: list card, "new channel" modal form and the profile form (library/channels/<id>/channel.json, studio/channel.py).
// Lists (cụm quen, từ cấm, không khẳng định) are one item per line; hashtags are space separated (#khongdau).

import { html, cls } from '../../util/html.js';
import { Field, Submit, input } from '../character/style.js';
import { VoiceOptions } from '../VoiceSelect.js';

export const STAGE_LABEL = { intake: 'Brief', proposal: 'Góc video', script: 'Kịch bản', scene_plan: 'Cảnh', package: 'Caption' };

const lines = (list) => (list || []).join('\n');

export function ChannelCard(c, defaultId) {
  const v = c.voice || {};
  return html`
    <a href="#/channels/${c.id}" class="block rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 hover:border-indigo-500/60 transition p-4 space-y-2">
      <div class="flex items-center justify-between gap-2">
        <div class="min-w-0">
          <div class="font-semibold text-gray-900 dark:text-gray-100 truncate">📺 ${c.name || c.id} ${c.handle ? html`<span class="text-xs font-normal text-gray-500">${c.handle}</span>` : ''}</div>
          <div class="text-[11px] text-gray-500">library/channels/${c.id}</div>
        </div>
        <div class="flex gap-1">
          ${c.draft ? html`<span class="text-[11px] px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-600" title="Nội dung mẫu — chưa áp dụng cho job nào">nháp</span>` : ''}
          ${c.id === defaultId ? html`<span class="text-[11px] px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-500">mặc định</span>` : ''}</div>
      </div>
      ${c.error ? html`<p class="text-xs text-red-500">⚠ ${c.error}</p>` : html`
        <p class="text-xs text-gray-600 dark:text-gray-300 line-clamp-2">👤 ${c.audience || ''}</p>
        <p class="text-xs text-gray-500 line-clamp-1">🎙 ${v.tone || ''}</p>
        <div class="flex flex-wrap gap-1">${(c.hashtags || []).map((h) => html`<span class="text-[11px] px-1.5 py-0.5 rounded bg-gray-100 dark:bg-gray-800">${h}</span>`)}
          ${(v.words_never || []).length ? html`<span class="text-[11px] text-gray-500">· ${v.words_never.length} từ cấm</span>` : ''}</div>`}
    </a>`;
}

export function NewChannelForm() {
  return html`
    <form data-channel-form="new" class="space-y-3">
      <div class="grid gap-3 sm:grid-cols-2">
        ${Field('Mã kênh (a-z, 0-9, - _)', html`<input name="id" required pattern="[a-z0-9][a-z0-9_\\-]{0,39}" placeholder="vd: main, congnghe" class="w-full ${input}">`,
          'Tên thư mục: library/channels/<mã>. Kênh mặc định là “main” (config channel.default).')}
        ${Field('Tên kênh', html`<input name="name" required maxlength="80" placeholder="vd: Ngủ Ngon Mỗi Ngày" class="w-full ${input}">`)}
      </div>
      <p class="text-[11px] text-gray-500">Kênh mới có sẵn nội dung mẫu và ở trạng thái <b>nháp</b> (chưa áp dụng cho job nào) — sửa cho đúng kênh của bạn rồi bấm Lưu.</p>
    </form>`;
}

// Mặc định khi tạo video / series của kênh (channel.defaults — docs/CHANNEL-PLAN.md P1)
export function DefaultsFields(d = {}, { characters = [], tracks = [] } = {}) {
  const music = d.music_track ? `track:${d.music_track}` : d.music || '';
  const opt = (v, label) => html`<option value="${v}" ${music === v ? 'selected' : ''}>${label}</option>`;
  return html`
    <fieldset class="space-y-3 rounded-lg border border-gray-200 dark:border-gray-800 p-3">
      <legend class="px-1 text-sm font-medium text-gray-800 dark:text-gray-200">Điền sẵn khi tạo video / series của kênh</legend>
      <div class="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        ${Field('Đối tượng người xem (ngắn, ghi vào brief)', html`<input name="d_audience" maxlength="200" value="${d.audience || ''}" placeholder="vd Bố mẹ có con 3–6 tuổi" class="w-full ${input}">`)}
        ${Field('Độ dài (giây)', html`<input name="d_duration_s" type="number" min="15" max="180" value="${d.duration_s || ''}" placeholder="60" class="w-full ${input}">`)}
      </div>
      <div class="grid gap-3 sm:grid-cols-2">
        ${Field('Nhân vật cố định', html`<select name="d_character" class="block w-full ${input}"><option value="">— Không —</option>
          ${characters.map((x) => html`<option value="${x.id}" ${d.character === x.id ? 'selected' : ''}>${x.name || x.id}</option>`)}</select>`)}
        ${Field('Nhạc nền', html`<select name="d_music" class="block w-full ${input}">${opt('', 'Theo config / hỏi ở bước nhạc')}${opt('ai', 'AI tạo (ACE-Step)')}
          ${opt('library', 'Thư viện — mỗi video tự chọn bài')}${tracks.map((t) => opt(`track:${t.name}`, `Thư viện: ${t.name}`))}</select>`)}
      </div>
      <label class="flex items-center gap-2 text-sm"><input type="checkbox" name="d_auto_approve" value="1" ${d.auto_approve ? 'checked' : ''}> 🤖 Tự duyệt (ra video luôn, không dừng chờ duyệt)</label>
      <p class="text-[11px] text-gray-500">Giọng đọc lấy từ ô “Giọng đọc của kênh” ở trên. Ô nào để trống thì form tạo dùng mặc định như cũ; người tạo vẫn sửa được từng ô.</p>
    </fieldset>`;
}

export function ChannelProfileForm(c, voices = [], lists = {}) {
  const v = c.voice || {};
  const vis = c.visual || {};
  const ta = (name, value, rows, extra = '') => html`<textarea name="${name}" rows="${rows}" ${extra} class="w-full ${input}">${value || ''}</textarea>`;
  return html`
    <form data-channel-form="edit" data-keep="channel" class="space-y-4">
      <div class="grid gap-3 sm:grid-cols-2">
        ${Field('Tên kênh', html`<input name="name" required maxlength="80" value="${c.name || ''}" class="w-full ${input}">`)}
        ${Field('Handle', html`<input name="handle" maxlength="60" value="${c.handle || ''}" placeholder="@tenkenh" class="w-full ${input}">`)}
      </div>
      ${Field('Khán giả — nói với đúng MỘT người', ta('audience', c.audience, 2, 'required minlength="3" maxlength="600"'),
        'Cụ thể: tuổi, hoàn cảnh, muốn gì. Không viết “mọi người” hay “creator”.')}
      ${Field('Giọng điệu', ta('tone', v.tone, 2, 'required minlength="3" maxlength="400"'))}
      <div class="grid gap-3 lg:grid-cols-3">
        ${Field('Cụm quen của kênh (mỗi dòng 1 cụm)', ta('words_use', lines(v.words_use), 4), 'Dùng tự nhiên, không nhồi.')}
        ${Field('Từ KHÔNG BAO GIỜ dùng (mỗi dòng 1 từ)', ta('words_never', lines(v.words_never), 4), 'QA kịch bản / caption cảnh báo từng chữ.')}
        ${Field('Không bao giờ khẳng định / hứa (mỗi dòng 1 ý)', ta('never_claim', lines(v.never_claim), 4))}
      </div>
      ${Field('Kiểu kêu gọi (CTA)', html`<input name="cta" maxlength="200" value="${v.cta || ''}" class="w-full ${input}">`)}
      <div class="grid gap-3 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        ${Field('Look ảnh AI (tiếng Anh, gắn vào mọi ảnh)', ta('look', vis.look, 3, 'maxlength="400"'),
          'Thành style_bible.look của bước Cảnh. Series: tập 2 trở đi giữ style tập 1.')}
        ${Field('Bảng màu', ta('palette', vis.palette, 3, 'maxlength="200"'), 'Kèm mã màu, vd teal #0E3B43, amber #F2A541.')}
      </div>
      <div class="grid gap-3 sm:grid-cols-2">
        ${Field('Giọng đọc của kênh', html`<select name="tts_voice" class="block w-full ${input}">${VoiceOptions(voices, c.tts_voice || '', { blank: 'Theo nhân vật / config' })}</select>`,
          'Thứ tự: giọng riêng job > nhân vật > kênh > config.')}
        ${Field('Hashtag kênh (tối đa 3, cách nhau bằng dấu cách)', html`<input name="hashtags" value="${(c.hashtags || []).join(' ')}" placeholder="vd #ngungonmoingay" class="w-full ${input}">`,
          'Chữ thường không dấu. Caption bắt buộc có trên mọi dòng Hashtags.')}
      </div>
      ${Field('Ghi chú cho Góc video / Kịch bản', ta('notes', c.notes, 2, 'maxlength="1500"'))}
      ${DefaultsFields(c.defaults || {}, lists)}
      ${Submit(c.draft ? 'Lưu & áp dụng cho các job' : 'Lưu hồ sơ kênh', 'save')}
    </form>`;
}

// FormData of the profile form → channel.json (the API trims + validates against schemas/channel.schema.json)
export function profileFromForm(f) {
  const list = (s) => String(s || '').split('\n').map((x) => x.trim()).filter(Boolean);
  const tags = String(f.hashtags || '').split(/[\s,]+/).map((x) => x.trim()).filter(Boolean).map((x) => `#${x.replace(/^#+/, '').toLowerCase()}`);
  return {
    name: f.name, handle: f.handle || '', audience: f.audience,
    voice: { tone: f.tone, words_use: list(f.words_use), words_never: list(f.words_never), never_claim: list(f.never_claim), cta: f.cta || '' },
    visual: { look: f.look || '', palette: f.palette || '' },
    tts_voice: f.tts_voice || null, hashtags: tags, notes: f.notes || '', defaults: defaultsFromForm(f),
  };
}

export function defaultsFromForm(f) {
  const d = {};
  if (String(f.d_audience || '').trim()) d.audience = String(f.d_audience).trim();
  const n = Number(f.d_duration_s);
  if (Number.isInteger(n) && n >= 15 && n <= 180) d.duration_s = n;
  if (f.d_character) d.character = f.d_character;
  const m = String(f.d_music || '');
  if (m.startsWith('track:')) { d.music = 'library'; d.music_track = m.slice(6); } else if (m === 'ai' || m === 'library') d.music = m;
  if (f.d_auto_approve === '1') d.auto_approve = true;
  return d;
}

// Bài học của kênh (CHANNEL-PLAN P2): entries "## date · #job · title\n- …" from GET /api/channels/<id>/learnings
export function ChannelLearnings(l) {
  if (!l) return html`<p class="text-xs text-gray-500">Đang tải…</p>`;
  const cmd = 'uv run python -m studio.tools.retention <job> retention.csv';
  return html`<div class="space-y-2">
    ${l.entries.length ? l.entries.map((e) => { const [head, ...rest] = e.split('\n'); return html`
      <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-2.5"><div class="text-xs font-semibold text-gray-700 dark:text-gray-200">${head.replace(/^##\s*/, '')}</div>
        <ul class="mt-1 text-xs text-gray-600 dark:text-gray-400 space-y-0.5">${rest.filter((x) => x.trim()).map((x) => html`<li>${x.replace(/^-\s*/, '')}</li>`)}</ul></div>`; })
      : html`<p class="text-xs text-gray-500">Chưa có bài học. Sau khi video của kênh đăng được vài ngày: tải file retention (YouTube Studio → Analytics) rồi chạy <code>${cmd}</code> — bài học ghi vào ${l.file}.</p>`}
    <p class="text-[11px] text-gray-500">Bước Góc · Kịch bản · Caption của video thuộc kênh đọc bài học của kênh trước, rồi ${l.shared} bài học chung (library/learnings.md).</p></div>`;
}

// Trang của 1 kênh: tạo video / series cho kênh, các series + video gần đây của kênh
export function ChannelWork(c, { series = null, jobs = null, isDefault = false } = {}) {
  const btn = 'inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium';
  const ok = ready(c);
  return html`
    <div class="space-y-4">
      <div class="flex flex-wrap items-center gap-2">
        ${ok ? html`
          <a href="#/create?channel=${c.id}" class="${btn} bg-gradient-to-r from-orange-500 to-amber-500 text-white"><i data-lucide="wand-sparkles" class="w-4 h-4"></i>Tạo video cho kênh này</a>
          <a href="#/series?channel=${c.id}&new=1" class="${btn} bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="list-video" class="w-4 h-4"></i>Tạo series cho kênh này</a>
          ${isDefault ? html`<span class="text-xs text-gray-500">⭐ Kênh mặc định — video không chọn kênh cũng theo kênh này</span>`
            : html`<button data-channel-act="default" class="${btn} border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800"><i data-lucide="star" class="w-4 h-4"></i>Đặt làm mặc định</button>`}`
          : html`<p class="text-sm text-amber-600">Kênh còn là nháp: sửa hồ sơ bên dưới rồi bấm Lưu để tạo video / series cho kênh.</p>`}
      </div>
      <div class="grid gap-4 lg:grid-cols-2">
        <div class="space-y-1.5"><div class="text-xs font-semibold text-gray-600 dark:text-gray-300">Series của kênh ${series ? `(${series.length})` : ''}</div>
          ${series === null ? html`<p class="text-xs text-gray-500">Đang tải…</p>` : series.length ? html`<ul class="space-y-1">${series.map((s) => html`
            <li class="text-sm"><a href="#/series/${s.id}" class="text-indigo-500 hover:underline">${s.id}</a> ${s.title || s.theme}
              <span class="text-xs text-gray-500">· ${s.done}/${s.episodes} tập · ${s.state}</span></li>`)}</ul>`
            : html`<p class="text-xs text-gray-500">Chưa có series nào của kênh.</p>`}</div>
        <div class="space-y-1.5"><div class="text-xs font-semibold text-gray-600 dark:text-gray-300">Video của kênh ${jobs ? `(${jobs.total})` : ''}
          ${jobs?.total ? html`<a href="#/videos?channel=${c.id}" class="ml-2 font-normal text-indigo-500 hover:underline">xem tất cả</a>` : ''}</div>
          ${jobs === null ? html`<p class="text-xs text-gray-500">Đang tải…</p>` : jobs.items.length ? html`<ul class="space-y-1">${jobs.items.map((j) => html`
            <li class="text-sm"><a href="#/videos/${j.id}" class="text-indigo-500 hover:underline">#${j.id}</a> ${j.topic}
              <span class="text-xs text-gray-500">· ${j.done}/${j.total} bước</span></li>`)}</ul>`
            : html`<p class="text-xs text-gray-500">Chưa có video nào của kênh. Video cũ (tạo trước khi có kênh) đổi kênh ở trang chi tiết video → “đổi”.</p>`}</div>
      </div>
    </div>`;
}

export function PromptPreview(preview) {
  if (!preview) return html`<p class="text-xs text-gray-500">Bấm “Xem prompt” để thấy đúng đoạn mỗi bước sáng tạo nhận được.</p>`;
  return html`<div class="space-y-3">${Object.entries(preview).map(([st, text]) => html`
    <div><div class="text-xs font-semibold text-gray-600 dark:text-gray-300 mb-1">${STAGE_LABEL[st] || st}</div>
      <pre class="${cls('text-[11px] whitespace-pre-wrap rounded-lg p-2.5 bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800')}">${text || '(không dùng)'}</pre></div>`)}</div>`;
}

// Create forms (Tạo video, Series — docs/CHANNEL-PLAN.md P1): the channel comes FIRST and is always shown. A draft is
// listed but cannot be picked (it applies to no job until saved once); '' = the default channel.
export const ready = (c) => c && !c.error && !c.draft;

export function ChannelSelect(data, value = '') {
  const all = (data?.channels || []).filter((c) => !c.error);
  const list = all.filter(ready);
  const def = list.find((c) => c.id === data?.default);
  return html`<select name="channel" class="${input}">
    <option value="">${def ? `Mặc định (${def.name || def.id})` : 'Không theo kênh nào'}</option>
    ${list.map((c) => html`<option value="${c.id}" ${value === c.id ? 'selected' : ''}>${c.name || c.id}</option>`)}
    ${all.filter((c) => c.draft).map((c) => html`<option value="${c.id}" disabled>${c.name || c.id} — nháp, chưa dùng được</option>`)}</select>`;
}

// The channel picked on a form ('' = the default one) when it is usable, else null.
export function channelOf(data, cid = '') {
  const id = cid || data?.default;
  return (data?.channels || []).find((c) => c.id === id && ready(c)) || null;
}

// What a channel pre-fills: {audience, duration, character, music: 'ai'|'library'|'track', music_track, auto_approve}.
// Not the voice: the channel's tts_voice already applies to every job made for it (studio/voice_choice.py).
export function channelPrefill(c) {
  if (!ready(c)) return {};
  const d = c.defaults || {};
  const out = {};
  if (d.audience) out.audience = d.audience;
  if (d.duration_s) out.duration = d.duration_s;
  if (d.character) out.character = d.character;
  if (d.music_track) { out.music = 'track'; out.music_track = d.music_track; } else if (d.music) out.music = d.music;
  if (typeof d.auto_approve === 'boolean') out.auto_approve = d.auto_approve;
  return out;
}

// values + the channel's pre-fill, except the fields the person changed by hand (touched: Set of names)
export function applyPrefill(values, prefill, touched = new Set()) {
  const out = { ...values };
  for (const [k, v] of Object.entries(prefill)) if (!touched.has(k)) out[k] = v;
  return out;
}

export function ChannelField(data, value = '', label = 'Kênh') {
  const all = (data?.channels || []).filter((c) => !c.error);
  const drafts = all.filter((c) => c.draft);
  const picked = channelOf(data, value);
  const hint = !data ? 'Đang tải danh sách kênh…'
    : !all.length ? html`Chưa có kênh nào — <a href="#/channels" class="text-indigo-500 hover:underline">tạo kênh</a> để mọi video dùng chung khán giả, giọng điệu, look, hashtag.`
    : picked ? html`Theo hồ sơ kênh <a href="#/channels/${picked.id}" class="text-indigo-500 hover:underline">${picked.name || picked.id}</a>: đã điền sẵn các ô bên dưới (sửa được).`
    : drafts.length ? html`Kênh nháp chưa chọn được: ${drafts.map((c, i) => html`${i ? ', ' : ''}<a href="#/channels/${c.id}" class="text-indigo-500 hover:underline">${c.name || c.id}</a>`)} — mở hồ sơ, sửa cho đúng rồi bấm Lưu.`
    : '';
  return html`
    <label class="block space-y-1.5">
      <span class="text-sm font-medium text-gray-800 dark:text-gray-200">📺 ${label}</span>
      ${ChannelSelect(data, value)}
      ${hint ? html`<span class="block text-xs text-gray-500">${hint}</span>` : ''}
    </label>`;
}

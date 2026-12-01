// One panel per artifact of a job (GET /api/jobs/<id>). Pure: detail → html. Missing artifacts show a hint
// saying which stage produces them.

import { html, cls } from '../../util/html.js';
import { duration, STAGES, timeAgo } from '../../util/format.js';
import { fileUrl, musicFileUrl } from '../../api.js';
import { StateChip, sceneState, voiceState } from './AssetStatus.js';

const Box = (title, body, extra = '') => html`
  <section class="${cls('rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900', extra)}">
    ${title ? html`<h4 class="px-4 py-2.5 border-b border-gray-200 dark:border-gray-800 text-xs font-semibold uppercase tracking-wide text-gray-500">${title}</h4>` : ''}
    <div class="p-4 text-sm text-gray-700 dark:text-gray-300 space-y-3">${body}</div>
  </section>`;

// research URLs come from model output: only http(s), never javascript:/data:
export const safeUrl = (u) => (typeof u === 'string' && /^https?:\/\//i.test(u.trim()) ? u.trim() : '');

const Missing = (stage) => html`
  <p class="text-sm text-gray-500 italic">Chưa có — được tạo ở bước <b>${STAGES[stage] || stage}</b>.</p>`;

const Field = (label, value) => (value === undefined || value === null || value === '' ? '' : html`
  <div class="grid grid-cols-[8rem_1fr] gap-2"><span class="text-gray-500">${label}</span><span class="min-w-0 break-words">${value}</span></div>`);

// ---------------------------------------------------------------- Brief · Research · Góc video · Render (one per step)
export function BriefPanel(d) {
  const b = d.brief || {};
  return Box('Brief', d.brief ? html`
    ${Field('Chủ đề', b.topic)}${Field('Đối tượng', b.audience)}${Field('Độ dài', b.duration_s ? `${b.duration_s}s` : '')}
    ${Field('Mục tiêu', b.goal)}${Field('Giọng điệu', b.tone)}
    ${Field('Nền tảng', (b.platforms || []).join(' · '))}
    ${d.character ? Field('Nhân vật', html`👤 <b>${d.character.name}</b> <span class="text-xs text-gray-500">${d.character.description}</span>`) : ''}` : Missing('intake'));
}

export function ProposalPanel(d) {
  const p = d.proposal;
  return Box('Góc video (proposal)', p ? html`
    <div class="grid sm:grid-cols-3 gap-2">
      ${(p.concept_options || []).map((o) => html`
        <div class="${cls('rounded-lg border p-3 space-y-1', o.id === p.selected_concept ? 'border-indigo-500 bg-indigo-500/10' : 'border-gray-200 dark:border-gray-800')}">
          <div class="flex items-center justify-between text-xs"><b>${o.id} · ${o.title}</b>${o.id === p.selected_concept ? html`<span class="text-indigo-500">✓ đã chọn</span>` : ''}</div>
          <p class="text-xs text-gray-600 dark:text-gray-400">“${o.hook}”</p>
        </div>`)}
    </div>
    ${p.approval ? html`<p class="text-xs text-gray-500">Duyệt: ${p.approval.status}${p.approval.notes ? ` · ${p.approval.notes}` : ''}</p>` : ''}` : Missing('proposal'));
}

export function ResearchPanel(d) {
  const r = d.research;
  return Box(`Research${r ? ` · ${(r.facts || []).length} fact` : ''}`, r ? html`
    <ul class="space-y-2">
      ${(r.facts || []).map((f) => html`
        <li class="text-xs">
          <span class="font-mono text-gray-400">${f.id}</span> ${f.claim_vi}
          <span class="text-gray-500">— ${f.caveats || ''}</span>
          ${safeUrl(f.source?.url) ? html` <a href="${safeUrl(f.source.url)}" target="_blank" rel="noopener noreferrer" class="text-indigo-500 hover:underline">${f.source.citation || 'nguồn'}</a>` : ''}
        </li>`)}
    </ul>
    ${(r.avoid || []).length ? html`<p class="text-xs text-gray-500">Tránh: ${r.avoid.map((a) => a.claim).join(' · ')}</p>` : ''}` : Missing('research'));
}

// Render step: the video itself + automatic QA of the render
export function RenderPanel(d) {
  const f = d.files || {};
  const rr = d.render;
  if (!f.final && !rr) return Box('', Missing('compose'));
  return html`
    <div class="space-y-4">
      ${f.final ? Box('Video', html`
        <video src="${fileUrl(d.card.id, f.final, d.files_v)}" controls preload="metadata" class="mx-auto max-h-[60vh] aspect-[9/16] rounded-lg bg-black"></video>`) : ''}
      ${rr ? Box(`QA render · ${rr.passed ? 'đạt' : 'chưa đạt'}`, html`
        <ul class="grid sm:grid-cols-2 gap-1.5">
          ${(rr.checks || []).map((c) => html`<li class="text-xs"><span class="${c.warn ? 'text-amber-500' : c.pass ? 'text-emerald-500' : 'text-red-500'}">${c.warn ? '⚠' : c.pass ? '✔' : '✘'}</span> ${c.name}: <span class="text-gray-500">${c.value}</span></li>`)}
        </ul>`) : ''}
    </div>`;
}

// old "Tổng quan" tab (kept for links / tests): brief · góc video · research · render QA
export function OverviewPanel(d) {
  const rr = d.render;
  return html`
    <div class="space-y-4">
      ${BriefPanel(d)}${ProposalPanel(d)}${ResearchPanel(d)}
      ${rr ? Box(`Render · ${rr.passed ? 'QA đạt' : 'QA chưa đạt'}`, html`
        <ul class="grid sm:grid-cols-2 gap-1.5">
          ${(rr.checks || []).map((c) => html`<li class="text-xs"><span class="${c.warn ? 'text-amber-500' : c.pass ? 'text-emerald-500' : 'text-red-500'}">${c.warn ? '⚠' : c.pass ? '✔' : '✘'}</span> ${c.name}: <span class="text-gray-500">${c.value}</span></li>`)}
        </ul>`) : ''}
    </div>`;
}

// ---------------------------------------------------------------- Kịch bản
export function ScriptPanel(d) {
  const s = d.script;
  if (!s) return Box('', Missing('script'));
  const qa = d.qa_script;
  return html`
    <div class="space-y-4">
      ${qa ? Box(`QA kịch bản · ${qa.score}/100 (cần ≥ ${qa.min_score ?? 85}) · ${qa.passed ? '✔ đạt' : '✘ chưa đạt'}`, qa.issues.length ? html`
        <ul class="space-y-1 text-xs">${qa.issues.map((i) => html`<li><b class="${i.level === 'BLOCK' ? 'text-red-500' : 'text-amber-500'}">${i.level}</b> ${i.message}</li>`)}</ul>`
        : html`<p class="text-xs text-emerald-500">Không có lỗi.</p>`) : ''}
      ${Box(`${s.title || 'Kịch bản'} · ${duration(s.duration_s)}`, html`
        ${s.voice_direction ? html`<p class="text-xs text-gray-500">Giọng đọc: ${s.voice_direction}</p>` : ''}
        <div class="overflow-x-auto -mx-4">
          <table class="w-full text-xs">
            <thead class="text-gray-500"><tr class="text-left">
              <th class="px-4 py-1.5 font-medium">Giây</th><th class="py-1.5 font-medium">Đoạn</th><th class="py-1.5 font-medium">Lời đọc / phụ đề</th><th class="px-4 py-1.5 font-medium">Chữ trên hình</th>
            </tr></thead>
            <tbody>
              ${s.sections.map((x) => html`
                <tr class="border-t border-gray-100 dark:border-gray-800 align-top">
                  <td class="px-4 py-2 font-mono whitespace-nowrap text-gray-500">${duration(x.start_s)}–${duration(x.end_s)}</td>
                  <td class="py-2 pr-2 whitespace-nowrap"><b>${x.id}</b><div class="text-gray-500">${x.kind}${x.curiosity_beat ? ' · ⚡' : ''}</div></td>
                  <td class="py-2 pr-2"><div>${x.narration}</div>${x.subtitle_text && x.subtitle_text !== x.narration ? html`<div class="text-gray-500 mt-1">📝 ${x.subtitle_text}</div>` : ''}</td>
                  <td class="px-4 py-2 text-gray-600 dark:text-gray-400">${x.on_screen_text || ''}</td>
                </tr>`)}
            </tbody>
          </table>
        </div>`)}
    </div>`;
}

// ---------------------------------------------------------------- Cảnh
export function ScenesPanel(d) {
  const sp = d.scene_plan;
  if (!sp) return Box('', Missing('scene_plan'));
  const sb = sp.style_bible || {};
  const pick = d.card.via !== 'line' && sp.scenes.some((x) => x.visual_type === 'ai_image');   // redo images (local jobs)
  return html`
    <div class="space-y-4">
      ${Box('Style bible', html`
        ${Field('Look', sb.look)}${Field('Bảng màu', sb.palette)}
        ${(sb.characters || []).map((c) => Field(`👤 ${c.name}`, c.description))}`)}
      ${pick ? html`
        <form data-task-form="assets" data-task-require="redo" data-task-require-msg="Tick ít nhất một cảnh ảnh AI." class="space-y-3">
          <input type="hidden" name="job" value="${d.card.id}"><input type="hidden" name="only" value="images">
          <div class="flex flex-wrap items-center gap-3 text-sm">
            <span class="text-gray-600 dark:text-gray-300">Tick cảnh muốn làm lại ảnh rồi bấm</span>
            <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white">
              <i data-lucide="refresh-cw" class="w-4 h-4"></i>Làm lại ảnh đã chọn</button>
          </div>` : ''}
      <div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
        ${sp.scenes.map((sc) => html`
          <figure class="rounded-lg overflow-hidden border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
            <div class="relative ratio-9-16 bg-gray-100 dark:bg-gray-950">
              ${sc.image ? html`<img src="${fileUrl(d.card.id, sc.image, d.files_v)}" alt="${sc.id}" loading="lazy" class="absolute inset-0 w-full h-full object-cover">`
                : html`<div class="absolute inset-0 flex items-center justify-center text-gray-400 text-xs">${sc.visual_type === 'text_card' ? 'Thẻ chữ (vẽ lúc render)' : 'Chưa có ảnh'}</div>`}
              <span class="absolute top-1.5 left-1.5 text-[10px] px-1.5 py-0.5 rounded bg-black/60 text-white font-mono">${sc.id} · ${duration(sc.start_s)}–${duration(sc.end_s)}</span>
              <span class="absolute top-1.5 right-1.5 text-[10px] px-1.5 py-0.5 rounded bg-black/60 text-white">${sc.visual_type}</span>
              ${sc.visual_type === 'ai_image' && sceneState(d.asset_status, sc.id) ? html`<span class="absolute bottom-1.5 left-1.5">${StateChip(sceneState(d.asset_status, sc.id))}</span>` : ''}
              ${pick && sc.visual_type === 'ai_image' ? html`
                <label class="absolute bottom-1.5 right-1.5 inline-flex items-center gap-1 text-[11px] px-1.5 py-1 rounded bg-black/70 text-white cursor-pointer">
                  <input type="checkbox" name="redo" value="${sc.id}"> làm lại</label>` : ''}
            </div>
            <figcaption class="p-2 space-y-1">
              <p class="text-xs text-gray-700 dark:text-gray-300">${sc.description}</p>
              ${sc.prompt ? html`<details class="text-[11px] text-gray-500"><summary class="cursor-pointer">Prompt</summary><p class="mt-1 break-words">${sc.prompt}</p></details>` : ''}
            </figcaption>
          </figure>`)}
      </div>
      ${pick ? html`</form>` : ''}
    </div>`;
}

// Engine Agent chat: the runner handed a creative step to the agent in the chat window (state waiting_agent) — the prompt
// to paste there (GET /api/jobs/<id> → agent, gateway/agent_work.job_prompt). The job goes on by itself once it is done.
export function AgentWait(d) {
  const a = d.agent;
  if (!a) return '';
  return html`
    <section class="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 space-y-2">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <b class="text-sm text-amber-700 dark:text-amber-300">💬 Chờ agent chat làm bước ${STAGES[a.stage] || a.stage}</b>
        <button data-copy="${a.prompt}" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800">
          <i data-lucide="copy" class="w-3.5 h-3.5"></i>Chép prompt</button>
      </div>
      <pre class="whitespace-pre-wrap text-xs rounded-lg bg-white/70 dark:bg-gray-950 p-3 text-gray-700 dark:text-gray-300">${a.prompt}</pre>
      <p class="text-xs text-gray-500">Dán vào agent chat (Claude Code / Codex mở thư mục dự án). Agent ghi checkpoint xong là gateway tự chạy tiếp
        (vài giây) — tới bước sáng tạo kế tiếp lại chờ agent; asset / render runner tự làm.</p>
    </section>`;
}

// Pick the music of a job: every library track — listen, length vs what the video needs, a suggested cut (filled in
// when a track is picked, can be changed) → “Dùng bài này”. mode switch (AI music running): stops it first.
// d.music_library = GET /api/music (JobDrawer loads it once); d.music_pick = {mode, need_s} (gateway/api._music_pick).
export function MusicPicker(d) {
  const mp = d.music_pick;
  const lib = d.music_library || [];
  if (!mp) return '';
  const need = mp.need_s;
  const input = 'w-24 px-2 py-1 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800';
  const fit = (s) => (!need || !s ? '' : s + 0.5 >= need ? html`<span class="text-[11px] text-emerald-600 dark:text-emerald-400">đủ dài</span>`
    : html`<span class="text-[11px] text-amber-600 dark:text-amber-400" title="Bài ngắn hơn video: studio tự lặp lại đoạn cắt, nối mờ 2 giây ở chỗ nối">ngắn hơn video ~${Math.round(need - s)}s · tự lặp lại</span>`);
  if (!lib.length) return html`<p class="text-xs text-amber-600 dark:text-amber-400">Thư viện nhạc trống — thêm bài ở <a href="#/music" class="underline">Thư viện nhạc</a>.</p>`;
  return html`
    <div data-music-picker class="space-y-2">
      <p class="text-xs text-gray-500">Chọn bài${need ? ` — video cần ~${Math.round(need)}s nhạc` : ''}. Nghe thử bằng nút ▶; chọn bài là có gợi ý đoạn cắt, sửa được.</p>
      <ul class="divide-y divide-gray-100 dark:divide-gray-800 rounded-lg border border-gray-200 dark:border-gray-800">
        ${mp.mode === 'switch' ? html`<li class="flex items-center gap-2 px-2.5 py-2 text-sm"><label class="flex items-center gap-2 flex-1 min-w-0">
          <input type="radio" name="music_track" value="" checked> <span>Tự chọn bài hợp nhất + đoạn cắt</span></label></li>` : ''}
        ${lib.map((m, i) => html`<li class="flex flex-wrap items-center gap-2 px-2.5 py-2 text-sm">
          <label class="flex items-center gap-2 flex-1 min-w-0"><input type="radio" name="music_track" value="${m.name}" ${mp.mode !== 'switch' && !i ? 'checked' : ''}>
            <span class="truncate" title="${m.note || m.name}">${m.name}</span>
            <span class="text-[11px] text-gray-500">${m.duration_s ? duration(m.duration_s) : ''}</span>${fit(m.duration_s)}</label>
          <audio src="${musicFileUrl(m.name)}" controls preload="none" class="h-8 w-full sm:w-56"></audio></li>`)}
      </ul>
      <div class="flex flex-wrap items-center gap-2 text-sm">
        <label class="flex items-center gap-1">Từ <input name="music_from" placeholder="0:30" maxlength="10" class="${input}"></label>
        <label class="flex items-center gap-1">dài <input name="music_length" placeholder="${need ? Math.round(need) : ''}s" maxlength="10" class="${input}"></label>
        <span data-music-hint class="text-[11px] text-gray-500"></span>
      </div>
      <button data-action="job-act" data-act="${mp.mode === 'switch' ? 'music_switch' : 'music'}" data-pick="track"
        class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white">
        <i data-lucide="${mp.mode === 'switch' ? 'square' : 'music'}" class="w-4 h-4"></i>${mp.mode === 'switch' ? 'Dừng nhạc AI → dùng bài này' : 'Dùng bài này'}</button>
      ${mp.mode === 'choose' && d.files?.music ? html`<p class="text-[11px] text-gray-500">Video đã làm: mở lại job, chỉ làm lại nhạc (giọng + ảnh giữ nguyên), rồi dựng + render lại.</p>` : ''}
    </div>`;
}

// AI music running (ACE-Step can take very long on a small GPU): stop it and use the library — voice + pictures stay
export function MusicAiStop(d) {
  const running = d.asset_status?.progress?.steps?.music === 'running';
  return Box('Nhạc nền · AI đang tạo', html`
    <div class="space-y-2 text-sm">
      <p class="text-gray-600 dark:text-gray-300">🤖 ${running ? 'ACE-Step đang tạo nhạc' : 'Sẽ tạo nhạc bằng AI (ACE-Step) sau giọng đọc + ảnh'} — trên máy GPU nhỏ có thể rất lâu.
        Dừng và dùng nhạc thư viện: giọng đọc + ảnh đã làm giữ nguyên, chỉ làm lại phần nhạc.</p>
      ${MusicPicker(d)}
    </div>`);
}

// ---------------------------------------------------------------- Giọng · ảnh · nhạc · video
export function MediaPanel(d, { video = true } = {}) {
  const f = d.files || {};
  const a = d.assets;
  const id = d.card.id;
  return html`
    <div class="space-y-4">
      ${video && f.final ? Box('Video', html`
        <video src="${fileUrl(id, f.final, d.files_v)}" controls preload="metadata" class="mx-auto max-h-[60vh] aspect-[9/16] rounded-lg bg-black"></video>`) : ''}
      ${f.contact_sheet ? Box('Contact sheet', html`
        <a href="${fileUrl(id, f.contact_sheet, d.files_v)}" target="_blank" rel="noopener"><img src="${fileUrl(id, f.contact_sheet, d.files_v)}" alt="contact sheet" class="w-full rounded-lg"></a>`) : ''}
      ${d.music_ai ? MusicAiStop(d) : ''}
      ${Box('Nhạc nền', html`${f.music ? html`
        <audio src="${fileUrl(id, f.music, d.files_v)}" controls preload="none" class="w-full"></audio>
        ${a?.music ? html`<p class="text-xs text-gray-500">${a.music.source || ''} · ${duration(a.music.duration_s)}</p>` : ''}` : Missing('assets')}
        ${d.music_pick?.mode === 'choose' ? html`<details class="pt-2" ${f.music ? '' : 'open'}><summary class="cursor-pointer text-sm text-indigo-600 dark:text-indigo-300">🎵 ${f.music ? 'Đổi nhạc' : 'Chọn nhạc'} — chọn bài trong thư viện</summary>
          <div class="pt-2">${MusicPicker(d)}</div></details>` : ''}`)}
      ${a?.voice ? Box(`Giọng đọc · ${a.voice.provider} · ${a.voice.voice}`, html`
        <ul class="space-y-1.5">
          ${a.voice.sections.map((v) => html`
            <li class="flex items-center gap-3 text-xs">
              <span class="w-20 font-mono text-gray-500">${v.section_id}</span>
              <audio src="${fileUrl(id, v.file, d.files_v)}" controls preload="none" class="h-8 flex-1"></audio>
              <span class="w-24 text-right text-gray-500" title="thực tế / ước tính">${v.duration_s}s / ${v.estimated_s}s</span>
              ${StateChip(voiceState(d.asset_status, v.section_id))}
            </li>`)}
        </ul>`) : ''}
      ${a && !a.complete ? Box('Còn thiếu', html`<p class="text-xs text-amber-500">${(a.missing || []).join(', ')}</p>`) : ''}
    </div>`;
}

// ---------------------------------------------------------------- Caption
export function CaptionPanel(d) {
  if (!d.captions) return Box('', Missing('package'));
  const qa = d.qa_captions;                       // qa/captions_review.json (studio/captions.py) — after a model run
  const qaBox = qa ? html`
    <div class="${cls('rounded-lg border p-2.5 text-xs space-y-1 mb-3', qa.passed ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-red-500/30 bg-red-500/5')}">
      <div class="font-semibold ${qa.passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400'}">
        QA caption: ${qa.passed ? 'đạt' : `chưa đạt (${qa.issues.length} lỗi)`}${qa.warnings?.length ? ` · ${qa.warnings.length} lưu ý` : ''}</div>
      ${qa.issues.map((i) => html`<div class="text-red-600 dark:text-red-400">✘ ${i}</div>`)}
      ${(qa.warnings || []).map((w) => html`<div class="text-amber-600 dark:text-amber-400">⚠ ${w}</div>`)}
    </div>` : '';
  return Box(html`Caption <button data-action="copy-captions" class="ml-2 normal-case font-normal text-indigo-500 hover:underline">sao chép</button>`,
    html`${qaBox}<pre class="whitespace-pre-wrap break-words font-sans text-sm leading-relaxed">${d.captions}</pre>`);
}

// ---------------------------------------------------------------- Nhật ký: LINE summaries + runner events
export function LogPanel(d) {
  const sums = Object.entries(d.summaries || {}).filter(([k]) => !k.startsWith('local_'));
  return html`
    <div class="space-y-4">
      ${sums.length ? Box('Tóm tắt từng bước', html`
        <dl class="space-y-2">${sums.map(([k, v]) => html`<div><dt class="text-xs font-semibold text-gray-500">${STAGES[k] || k}</dt><dd class="text-xs whitespace-pre-line">${v}</dd></div>`)}</dl>`) : ''}
      ${Box(`Sự kiện runner${d.events?.length ? ` · ${d.events.length}` : ''}`, d.events?.length ? html`
        <ul class="space-y-1 font-mono text-[11px]">
          ${d.events.map((e) => html`<li><span class="text-gray-400">${new Date(e.ts * 1000).toLocaleString('vi-VN')}</span> <b>${e.kind}</b> ${e.detail || ''}</li>`)}
        </ul>` : html`<p class="text-xs text-gray-500">Job làm ngoài runner (stage.sh / chat) — không có sự kiện. Log model: <code>projects/${d.card.id}/line/local_*.log</code></p>`)}
      ${d.store ? html`<p class="text-[11px] text-gray-500">Runner: ${d.store.state}${d.store.reason ? ` · ${d.store.reason}` : ''} · cập nhật ${timeAgo(d.store.updated)}</p>` : ''}
    </div>`;
}

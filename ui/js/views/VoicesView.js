// Kho giọng: everything by button. Current tts config (config/studio.yaml) · Đọc thử (voice + your own sentence →
// task tts_try → listen) · voice list per engine (task tts_voices, cached in projects/_tts_ab/voices-<engine>.json)
// · "Dùng giọng này" (PUT /api/config/tts, comments in the yaml kept) · the voice of the latest finished video.

import { html, cls } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { duration, timeAgo } from '../util/format.js';
import { fileUrl, voiceSampleUrl } from '../api.js';
import { Card, KeyValue, PageHeader } from '../components/common.js';
import { EmptyState, Spinner } from '../components/EmptyState.js';
import { runTask } from '../components/TaskLog.js';
import { EquivalentCommand, TaskButton } from '../components/TaskButton.js';
import { VramButton } from '../components/VramButton.js';

export const ENGINES = { vieneu: 'VieNeu-TTS', zerotts: 'ZeroTTS' };
const input = 'px-3 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const btn = 'inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40';
const isCurrent = (tts, provider, voice) => (tts.provider || 'vieneu') === provider && tts.voice === voice;

const InUse = () => html`<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[11px] font-semibold bg-emerald-500/15 text-emerald-500 border-emerald-500/30"><i data-lucide="check" class="w-3 h-3"></i>đang dùng</span>`;

const UseButton = (tts, provider, voice) => (isCurrent(tts, provider, voice) ? InUse() : html`
  <button data-voice-act="use" data-provider="${provider}" data-voice="${voice}" class="${btn} !border-indigo-500/50 text-indigo-600 dark:text-indigo-300">
    <i data-lucide="check-circle" class="w-3.5 h-3.5"></i>Dùng giọng này</button>`);

export function CurrentVoice(tts) {
  return html`
    ${KeyValue([
      ['Engine', ENGINES[tts.provider] || tts.provider], ['Dự phòng', ENGINES[tts.fallback] || tts.fallback], ['Giọng', tts.voice],
      ['Sample rate', tts.sample_rate ? `${tts.sample_rate} Hz` : ''],
      ['Tốc độ đọc', tts.syllables_per_s ? `${tts.syllables_per_s} âm tiết/giây (ước độ dài kịch bản)` : ''],
    ])}
    <p class="text-[11px] text-gray-500 mt-3">Đổi giọng áp dụng cho lần tạo giọng tiếp theo (job mới, hoặc <b>Công cụ → Giọng · ảnh · nhạc → Phần: chỉ giọng</b> + “làm lại”).
      Tốc độ đọc đo với Trúc Ly — giọng khác đọc nhanh/chậm hơn thì kịch bản có thể lệch vài giây.</p>`;
}

export function TryForm(tts, lists) {
  const provider = tts.provider || 'vieneu';
  const opts = (lists[provider]?.voices || []);
  return html`
    <form data-voice-form="try" class="space-y-3">
      <div class="grid gap-3 sm:grid-cols-[10rem_minmax(0,1fr)]">
        <label class="block space-y-1"><span class="text-xs text-gray-500">Engine</span>
          <select name="provider" class="w-full ${input}">
            ${Object.entries(ENGINES).map(([k, v]) => html`<option value="${k}" ${k === provider ? 'selected' : ''}>${v}</option>`)}
          </select></label>
        <label class="block space-y-1"><span class="text-xs text-gray-500">Giọng (gõ hoặc chọn trong danh sách)</span>
          <input name="voice" required maxlength="40" value="${tts.voice || ''}" list="voice-options" autocomplete="off" class="w-full ${input}">
          <datalist id="voice-options">${opts.map((v) => html`<option value="${v.id}">${v.label}</option>`)}</datalist></label>
      </div>
      <label class="block space-y-1"><span class="text-xs text-gray-500">Câu đọc thử (trống = đoạn mẫu context/tts_sample_vi.txt · tối đa 600 ký tự)</span>
        <textarea name="text" rows="3" maxlength="600" placeholder="vd: Thức trắng một đêm, não bạn mất gì? Câu trả lời sẽ khiến bạn bất ngờ." class="w-full ${input}"></textarea></label>
      <div class="flex flex-wrap items-center gap-2">
        <button type="submit" class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="play" class="w-4 h-4"></i>Đọc thử</button>
        <button type="button" data-voice-act="use-form" class="${btn}"><i data-lucide="check-circle" class="w-3.5 h-3.5"></i>Dùng giọng này</button>
        ${VramButton({ small: true })}
      </div>
      <p class="text-[11px] text-gray-500">Lần đầu mỗi engine tải model (5–15 phút) — xem tiến độ trong khung log. Sau đó vài giây/câu.</p>
      ${EquivalentCommand('./scripts/tts_test.sh vieneu --voice "<giọng>" [--text-file cau.txt]')}
    </form>`;
}

export function VoiceList(provider, list, tts) {
  const refresh = TaskButton({ kind: 'tts_voices', params: { provider }, label: list ? 'Tải lại danh sách' : 'Lấy danh sách giọng', icon: 'list-restart', style: list ? 'ghost' : 'primary' });
  if (!list) {
    return html`<div class="space-y-3">${EmptyState({ icon: 'mic-off', title: `Chưa có danh sách giọng ${ENGINES[provider]}`, text: 'Bấm nút để engine liệt kê giọng có sẵn (lần đầu tải model).' })}
      <div class="flex justify-center">${refresh}</div></div>`;
  }
  return html`
    <div class="flex items-center justify-between gap-2 mb-2 text-xs text-gray-500">
      <span>${list.voices.length} giọng${list.listed ? ` · cập nhật ${timeAgo(list.listed)}` : ''}</span>${refresh}
    </div>
    <ol class="divide-y divide-gray-100 dark:divide-gray-800">
      ${list.voices.map((v) => html`
        <li class="${cls('py-2 flex flex-wrap items-center gap-2', isCurrent(tts, provider, v.id) && 'bg-emerald-500/5 -mx-2 px-2 rounded-lg')}">
          <div class="min-w-0 flex-1">
            <div class="text-sm font-medium text-gray-900 dark:text-gray-100">${v.id}</div>
            ${v.label && v.label !== v.id ? html`<div class="text-xs text-gray-500">${v.label}</div>` : ''}
          </div>
          <button data-voice-act="try" data-provider="${provider}" data-voice="${v.id}" class="${btn}" title="Đọc câu trong khung Đọc thử (trống = đoạn mẫu)"><i data-lucide="play" class="w-3.5 h-3.5"></i>Đọc thử</button>
          ${UseButton(tts, provider, v.id)}
        </li>`)}
    </ol>`;
}

export function SampleList(samples, tts) {
  if (!samples.length) return html`<p class="text-sm text-gray-500">Chưa có bản đọc thử nào. Bấm <b>Đọc thử</b> ở trên.</p>`;
  return html`
    <ul class="divide-y divide-gray-100 dark:divide-gray-800 -my-2">
      ${samples.map((s) => html`
        <li class="py-3 grid gap-2 md:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_auto] items-center">
          <div class="min-w-0">
            <div class="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">${s.voice}</div>
            <div class="text-xs text-gray-500">${ENGINES[s.provider] || s.provider} · ${s.audio_s ? duration(s.audio_s) : '?'}${s.rtf ? ` · RTF ${s.rtf}` : ''} · ${timeAgo(s.mtime)}</div>
          </div>
          <audio src="${voiceSampleUrl(s.name, s.mtime)}" controls preload="none" class="w-full h-9"></audio>
          <div class="flex justify-end">${UseButton(tts, s.provider, s.voice)}</div>
        </li>`)}
    </ul>`;
}

export function VoiceSamples(detail) {
  const v = detail?.assets?.voice;
  if (!v) return html`<p class="text-sm text-gray-500">Chưa có video nào có giọng đọc để nghe thử.</p>`;
  return html`
    <p class="text-xs text-gray-500 mb-3">Từ job <a href="#/videos/${detail.card.id}" class="text-indigo-500 hover:underline">#${detail.card.id}</a> · ${v.provider} · ${v.voice}</p>
    <ul class="space-y-2">
      ${v.sections.slice(0, 4).map((s) => html`
        <li class="flex items-center gap-3 text-xs">
          <span class="w-20 font-mono text-gray-500">${s.section_id}</span>
          <audio src="${fileUrl(detail.card.id, s.file, detail.files_v)}" controls preload="none" class="h-8 flex-1"></audio>
          <span class="w-14 text-right text-gray-500">${s.duration_s}s</span>
        </li>`)}
    </ul>`;
}

export function mount(el, ctx) {
  let data = null;
  let detail;                                                      // undefined = loading, null = none
  let tab = null;

  function render() {
    if (!data) { setHTML(el, html`<div class="p-4 lg:p-6">${Spinner()}</div>`); return; }
    const tts = data.tts || {};
    tab = tab || tts.provider || 'vieneu';
    const form = el.querySelector('[data-voice-form="try"]');
    const keep = form ? Object.fromEntries(new FormData(form)) : null;   // a refresh must not wipe what the user typed
    setHTML(el, html`
      <div class="p-4 lg:p-6 space-y-5">
        ${PageHeader('Kho giọng', 'Giọng đọc tiếng Việt chạy local (VieNeu-TTS, dự phòng ZeroTTS).')}
        <div class="grid gap-5 xl:grid-cols-2">
          ${Card('Đang dùng (config/studio.yaml → tts)', CurrentVoice(tts), { icon: 'mic' })}
          ${Card('Đọc thử', TryForm(tts, data.lists), { icon: 'audio-lines' })}
        </div>
        ${Card(`Bản đọc thử · ${data.samples.length}`, SampleList(data.samples, tts), { icon: 'headphones' })}
        ${Card('Danh sách giọng', html`
          <div class="flex gap-1 mb-3">
            ${Object.entries(ENGINES).map(([k, v]) => html`<button data-voice-act="tab" data-provider="${k}"
              class="${cls('px-3 py-1.5 rounded-lg text-sm border', k === tab ? 'bg-indigo-600 text-white border-indigo-600' : 'border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800')}">${v}</button>`)}
          </div>
          ${VoiceList(tab, data.lists[tab], tts)}`, { icon: 'list' })}
        ${Card('Giọng trong video gần nhất', detail === undefined ? Spinner() : VoiceSamples(detail), { icon: 'volume-2' })}
      </div>`);
    if (keep) {
      const f = el.querySelector('[data-voice-form="try"]');
      for (const [k, v] of Object.entries(keep)) if (f.elements[k]) f.elements[k].value = v;
    }
  }

  async function load() {
    try {
      data = await ctx.api.voices();
      render();
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'wifi-off', title: 'Không tải được kho giọng', text: e.message }));
    }
  }

  async function loadLatestVideo() {
    detail = null;
    try {
      for (const j of (await ctx.api.jobs({ view: 'done', size: 5 })).items) {   // newest finished job that kept its voice
        const d = await ctx.api.job(j.id);
        if (d.assets?.voice) { detail = d; break; }
      }
    } catch { /* optional card */ }
    if (data) render();
  }

  const formOf = () => el.querySelector('[data-voice-form="try"]');
  async function useVoice(provider, voice) {
    voice = String(voice || '').trim();
    if (!voice) { ctx.toast('Nhập tên giọng trước.', { type: 'warn' }); return; }
    try {
      await ctx.api.setTtsVoice(voice, provider);
      ctx.toast(`Đã chọn giọng ${voice} (${ENGINES[provider] || provider}) — áp dụng cho lần tạo giọng tiếp theo.`, { type: 'success', ms: 6000 });
      load();
    } catch (e) { ctx.toast(e.message, { type: 'error', ms: 8000 }); }
  }
  function tryVoice(provider, voice) {
    const text = String(new FormData(formOf()).get('text') || '').trim();
    return runTask('tts_try', { provider, voice, text }, { api: ctx.api, toast: ctx.toast, onDone: load });
  }

  const offs = [
    on(el, 'click', '[data-voice-act]', (e, b) => {
      const act = b.dataset.voiceAct;
      if (act === 'tab') { tab = b.dataset.provider; render(); }
      else if (act === 'use') useVoice(b.dataset.provider, b.dataset.voice);
      else if (act === 'try') tryVoice(b.dataset.provider, b.dataset.voice);
      else if (act === 'use-form') { const f = new FormData(formOf()); useVoice(f.get('provider'), f.get('voice')); }
    }),
    on(el, 'change', '[data-voice-form="try"] select[name="provider"]', (e, sel) => {   // datalist follows the engine
      setHTML(el.querySelector('#voice-options'), html`${(data.lists[sel.value]?.voices || []).map((v) => html`<option value="${v.id}">${v.label}</option>`)}`);
    }),
    on(el, 'submit', '[data-voice-form="try"]', async (e, form) => {
      e.preventDefault();
      const f = new FormData(form);
      const b = form.querySelector('[type="submit"]');
      b.disabled = true;
      await tryVoice(f.get('provider'), String(f.get('voice') || '').trim());
      b.disabled = false;
    }),
  ];

  render();
  load();
  loadLatestVideo();
  const unregister = ctx.registerRefresh(load);
  return () => { offs.forEach((off) => off()); unregister(); };
}

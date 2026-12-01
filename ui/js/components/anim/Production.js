// Làm hoạt hình 2D · Phông + Sản xuất (docs/ANIMATION-PLAN.md A6).
// Phông: each square background as the 9:16 and the 16:9 video show it (studio/puppet.py: object-fit cover, bottom / 76 %).
// Sản xuất: topic → 1 video (POST /api/jobs, pipeline animation) or a series of N episodes (POST /api/series), the cast
// (approved puppets only), format, length, channel; the list of cartoon jobs (→ #/anim/job/<id>) and cartoon series.

import { html } from '../../util/html.js';
import { animBackgroundUrl, animPuppetImg } from '../../api.js';
import { EmptyState } from '../EmptyState.js';
import { btn, input, primary } from './Characters.js';

const BG_LABEL = { room: 'Căn phòng', burrow: 'Hang đất', library: 'Thư viện', park: 'Công viên', snowfield: 'Đồng tuyết' };

export function BackgroundsTab(d) {
  return html`
    <div class="space-y-3">
      <p class="text-xs text-gray-500">Mỗi phông là 1 file vuông 1920×1920 dùng cho cả 2 khổ: dọc 9:16 lấy cột giữa, ngang 16:9 lấy dải giữa–dưới.
        Vẽ lại: <code>python3 scripts/anim_backgrounds.py library/animation/backgrounds</code></p>
      <ul class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        ${d.backgrounds.map((bg) => html`
          <li class="p-3 rounded-xl border border-gray-200 dark:border-gray-800 space-y-2">
            <div class="font-medium text-sm">${BG_LABEL[bg] || bg} <code class="text-[11px] text-gray-500">${bg}</code></div>
            <div class="flex items-end gap-2">
              <img src="${animBackgroundUrl(bg)}" alt="${bg} 9:16" loading="lazy" class="w-[27%] aspect-[9/16] object-cover object-bottom rounded">
              <img src="${animBackgroundUrl(bg)}" alt="${bg} 16:9" loading="lazy" class="flex-1 min-w-0 aspect-[16/9] object-cover rounded" style="object-position:50% 76%">
            </div>
          </li>`)}
      </ul>
    </div>`;
}

export function CastPicker(puppets) {
  return html`<fieldset class="space-y-1"><legend class="text-xs text-gray-500">Dàn nhân vật (2–4, chỉ nhân vật đã duyệt — bấm vào ảnh để chọn)</legend>
    <div class="grid gap-2 grid-cols-3 sm:grid-cols-5 lg:grid-cols-8">
      ${puppets.filter((p) => !p.error).map((p) => {
        const off = p.status === 'draft' || !p.voice;
        return html`<label class="relative block rounded-xl border-2 border-gray-200 dark:border-gray-800 overflow-hidden cursor-pointer
          has-[:checked]:border-indigo-500 has-[:checked]:ring-2 has-[:checked]:ring-indigo-500/30 ${off ? 'opacity-40 cursor-not-allowed' : ''}"
          title="${off ? 'Chưa duyệt / chưa có giọng — duyệt ở tab Nhân vật' : `${p.species || ''} · giọng ${p.voice}`}">
          <input type="checkbox" name="cast" value="${p.id}" ${off ? 'disabled' : ''} class="absolute top-1.5 left-1.5 z-10">
          ${p.avatar_v ? html`<img src="${animPuppetImg(p.id, 'avatar', p.avatar_v)}" alt="${p.name}" loading="lazy" class="w-full aspect-[5/6] object-contain bg-[#fbf6ec]">`
            : html`<div class="w-full aspect-[5/6] grid place-items-center bg-[#fbf6ec] text-gray-400 text-xs">${p.name}</div>`}
          <div class="px-1.5 py-1 text-xs text-center"><b>${p.name}</b>${off ? html`<div class="text-[10px] text-amber-600">nháp</div>`
            : p.species ? html`<div class="text-[10px] text-gray-500 truncate">${p.species}</div>` : ''}</div></label>`;
      })}
    </div></fieldset>`;
}

export function ProductionTab(d, channels = []) {
  const progress = (j) => html`<div class="w-24 h-1.5 rounded bg-gray-200 dark:bg-gray-800 overflow-hidden" title="${j.done}/${j.total} bước">
    <div class="h-full bg-indigo-500" style="width:${Math.round((100 * j.done) / Math.max(1, j.total))}%"></div></div>`;
  return html`
    <div class="space-y-6">
      <form data-anim-form="new" class="p-4 rounded-xl border border-gray-200 dark:border-gray-800 space-y-3">
        <label class="block space-y-1"><span class="text-xs text-gray-500">Chủ đề (một câu hỏi các nhân vật sẽ giải mã)</span>
          <input name="topic" required minlength="3" maxlength="200" placeholder="Vì sao hamster phồng má?" class="w-full ${input}"></label>
        ${CastPicker(d.puppets)}
        <div class="flex flex-wrap items-end gap-3">
          <label class="space-y-1"><span class="block text-xs text-gray-500">Làm</span>
            <select name="kind" class="${input}"><option value="video">1 video</option><option value="series">Series nhiều tập</option></select></label>
          <label data-episodes class="space-y-1 hidden"><span class="block text-xs text-gray-500">Số tập</span>
            <input name="episodes" type="number" min="3" max="10" value="3" class="${input} w-20"></label>
          <label class="space-y-1"><span class="block text-xs text-gray-500">Khổ</span>
            <select name="aspect" class="${input}"><option value="9:16">Dọc 9:16</option><option value="16:9">Ngang 16:9</option></select></label>
          <label class="space-y-1"><span class="block text-xs text-gray-500">Giây / tập</span>
            <input name="duration" type="number" min="15" max="180" value="60" class="${input} w-20"></label>
          <label class="space-y-1"><span class="block text-xs text-gray-500">Kênh</span>
            <select name="channel" class="${input}"><option value="">Kênh mặc định</option>
              ${channels.map((c) => html`<option value="${c.id}" ${c.id === 'hoat-hinh' ? 'selected' : ''}>${c.name || c.id}</option>`)}</select></label>
          <label class="inline-flex items-center gap-1.5 text-sm pb-1.5" title="Bước nào đạt QA thì tự qua (cổng duyệt góc / LINE vẫn theo cấu hình)">
            <input type="checkbox" name="auto" checked>Tự duyệt khi đạt QA</label>
        </div>
        <label class="block space-y-1"><span class="text-xs text-gray-500">Người xem (trống = theo kênh)</span>
          <input name="audience" maxlength="200" class="w-full ${input}"></label>
        <button type="submit" class="${primary}"><i data-lucide="clapperboard" class="w-4 h-4"></i>Tạo</button>
      </form>
      <section class="space-y-2">
        <h2 class="text-sm font-semibold text-gray-700 dark:text-gray-200">Tập hoạt hình (${d.jobs.length})</h2>
        ${d.jobs.length ? html`<ul class="divide-y divide-gray-100 dark:divide-gray-800">
          ${d.jobs.map((j) => html`<li class="py-2 flex flex-wrap items-center gap-3">
            <a href="#/anim/job/${j.id}" class="font-medium hover:text-indigo-500">#${j.id} · ${j.topic}</a>
            <span class="text-xs text-gray-500">${j.cast.join(', ')} · ${j.aspect}${j.episode ? ` · tập ${j.episode}` : ''}</span>
            ${progress(j)}
            <span class="text-xs ${j.next?.status === 'awaiting_human' ? 'text-amber-600 dark:text-amber-400' : 'text-gray-500'}">
              ${j.next ? `${j.next.status === 'awaiting_human' ? 'chờ duyệt' : 'tiếp'}: ${j.next.stage}` : '✓ xong'}${j.state ? ` · ${j.state}` : ''}</span>
            ${j.final ? html`<span class="text-xs text-emerald-600 dark:text-emerald-400">🎬 có video</span>` : ''}
            <a href="#/anim/job/${j.id}" class="${btn} ml-auto"><i data-lucide="pencil" class="w-3.5 h-3.5"></i>Xem + sửa</a>
          </li>`)}</ul>` : EmptyState({ icon: 'clapperboard', title: 'Chưa có tập nào', text: 'Nhập chủ đề, chọn nhân vật rồi bấm Tạo.' })}
      </section>
      ${d.series.length ? html`<section class="space-y-2">
        <h2 class="text-sm font-semibold text-gray-700 dark:text-gray-200">Series hoạt hình (${d.series.length})</h2>
        <ul class="divide-y divide-gray-100 dark:divide-gray-800">${d.series.map((s) => html`<li class="py-2 flex flex-wrap items-center gap-3">
          <a href="#/series/${s.id}" class="font-medium hover:text-indigo-500">${s.id} · ${s.theme}</a>
          <span class="text-xs text-gray-500">${s.cast.join(', ')} · ${s.made}/${s.episodes} tập · ${s.state}</span>
          <a href="#/series/${s.id}" class="${btn} ml-auto"><i data-lucide="list-video" class="w-3.5 h-3.5"></i>Kế hoạch & tiến độ</a></li>`)}</ul>
      </section>` : ''}
    </div>`;
}

// form → the request (1 video: POST /api/jobs · series: POST /api/series)
export function newRequest(form) {
  const f = new FormData(form);
  const cast = f.getAll('cast');
  const common = { audience: (f.get('audience') || '').trim() || null, duration: Number(f.get('duration')) || 60,
    channel: f.get('channel') || null, pipeline: 'animation', cast, aspect: f.get('aspect') || '9:16', auto_approve: !!f.get('auto') };
  if (f.get('kind') === 'series') {
    // start: false — the series page then asks which engine / model plans it before anything runs
    return { kind: 'series', body: { theme: (f.get('topic') || '').trim(), episodes: Number(f.get('episodes')) || 3, review_plan: true, start: false, ...common } };
  }
  return { kind: 'video', body: { topic: (f.get('topic') || '').trim(), ...common } };
}

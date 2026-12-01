// One job as a 9:16 card (layout of the reference screenshot): thumbnail, status badge, ▶, title, chips,
// duration / progress, "Tạo … trước" and Đăng · Tải · Xoá. Events via data-action + data-job (bound by the view).

import { html, cls } from '../util/html.js';
import { costLine, costTitle, duration, STAGES, timeAgo } from '../util/format.js';
import { fileUrl } from '../api.js';
import { StatusBadge } from './StatusBadge.js';
import { progressLine } from './job/AssetStatus.js';

function Thumb(job) {
  if (job.thumbnail) {
    return html`<img src="${fileUrl(job.id, job.thumbnail, job.files_v)}" alt="" loading="lazy"
      class="absolute inset-0 w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300">`;
  }
  return html`
    <div class="absolute inset-0 bg-gradient-to-br from-indigo-900/70 via-gray-900 to-gray-950 flex items-center justify-center">
      <i data-lucide="${job.view === 'done' ? 'film' : 'clapperboard'}" class="w-10 h-10 text-indigo-300/50"></i>
    </div>`;
}

function Progress(job) {
  if (job.view === 'done') return '';
  const pct = job.total ? Math.round((job.done / job.total) * 100) : 0;
  return html`
    <div class="space-y-1">
      <div class="h-1 rounded-full bg-white/15 overflow-hidden"><div class="h-full bg-indigo-400" style="width:${pct}%"></div></div>
      <div class="text-[10px] text-gray-300">${job.done}/${job.total} · ${STAGES[job.stage] || job.stage || ''}${job.progress ? ` · ${progressLine(job.progress)}` : (job.who ? ` · ${job.who}` : '')}</div>
    </div>`;
}

export function VideoCard(job, { selecting = false, selected = false } = {}) {
  const canPlay = job.has_final;
  return html`
    <article data-job="${job.id}"
      class="${cls('group rounded-xl overflow-hidden border bg-white dark:bg-gray-900 shadow-sm hover:shadow-lg transition',
        selected ? 'border-indigo-500 ring-2 ring-indigo-500/40' : 'border-gray-200 dark:border-gray-800 hover:border-indigo-500/40')}">
      <div class="relative ratio-9-16 overflow-hidden cursor-pointer" data-action="${selecting ? 'select' : 'open'}" data-job="${job.id}">
        ${Thumb(job)}
        <div class="absolute top-2 left-2 flex items-center gap-1">${StatusBadge(job.view)}${job.release?.draft
          ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-amber-500 text-gray-900 font-semibold" title="Đang sửa bản nháp; bản phát hành v${job.release.current} vẫn giữ">Nháp v${job.release.draft}</span>`
          : job.release ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-emerald-600/80 text-white font-semibold">v${job.release.current}</span>` : ''}</div>
        <div class="absolute top-2 right-2 text-[10px] font-mono px-1.5 py-0.5 rounded bg-black/50 text-gray-200">#${job.id}</div>
        ${selecting ? html`
          <div class="absolute top-9 right-2 w-5 h-5 rounded border-2 ${selected ? 'bg-indigo-500 border-indigo-500' : 'border-white/80 bg-black/30'} flex items-center justify-center">
            ${selected ? html`<i data-lucide="check" class="w-3.5 h-3.5 text-white"></i>` : ''}
          </div>` : ''}
        ${canPlay && !selecting ? html`
          <button data-action="play" data-job="${job.id}" title="Xem video"
            class="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-12 h-12 rounded-full bg-white/90 hover:bg-white text-gray-900 shadow-lg flex items-center justify-center">
            <i data-lucide="play" class="w-5 h-5 ml-0.5 fill-current"></i>
          </button>` : ''}
        <div class="absolute inset-x-0 bottom-0 p-3 pt-10 bg-gradient-to-t from-black/90 via-black/60 to-transparent space-y-1.5">
          <h3 class="text-[13px] font-semibold text-white leading-snug line-clamp-2" title="${job.topic}">${job.topic}</h3>
          <div class="flex items-center gap-1.5 flex-wrap">
            ${job.character ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-amber-400 text-gray-900 font-semibold">👤 ${job.character}</span>` : ''}
            ${job.auto_approve ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500 text-white font-semibold" title="Tự duyệt">🤖 Tự duyệt</span>` : ''}
            ${job.series ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-fuchsia-500 text-white font-semibold" title="Series ${job.series.title || job.series.id}">🎞 ${job.series.id} · ${job.series.n}/${job.series.total}</span>` : ''}
            ${job.channel ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-sky-500 text-white font-semibold" title="Kênh ${job.channel}">📺 ${job.channel}</span>` : ''}
            <span class="text-[10px] px-1.5 py-0.5 rounded bg-white/15 text-gray-100">${job.via === 'line' ? 'LINE' : 'Local'}</span>
            ${job.duration_s || job.target_s ? html`<span class="text-[10px] text-gray-200">${duration(job.duration_s || job.target_s)}</span>` : ''}
            ${job.qa_passed === false ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-red-500/80 text-white">QA ✘</span>` : ''}
            ${job.state === 'waiting_agent' ? html`<span class="text-[10px] px-1.5 py-0.5 rounded bg-amber-400 text-gray-900 font-semibold" title="Mở video → Chép prompt, dán vào agent chat">💬 Chờ agent chat</span>` : ''}
          </div>
          ${Progress(job)}
          ${costLine(job) ? html`<div class="text-[10px] text-gray-300 truncate" title="${costTitle(job)}">${costLine(job)}</div>` : ''}
        </div>
      </div>
      <footer class="flex items-center gap-1 px-2.5 py-2 text-[11px] text-gray-500 dark:text-gray-400">
        <span class="flex-1 min-w-0 truncate" title="Tạo lúc ${new Date(job.created * 1000).toLocaleString('vi-VN')}">${timeAgo(job.created)}</span>
        <button data-action="publish" data-job="${job.id}" ${job.view === 'done' ? '' : 'disabled'}
          class="inline-flex items-center gap-1 px-1.5 py-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40 disabled:cursor-not-allowed"
          title="Đăng lên YouTube / Facebook / TikTok"><i data-lucide="send" class="w-3.5 h-3.5"></i><span class="hidden 2xl:inline">Đăng</span></button>
        ${canPlay ? html`<a href="${fileUrl(job.id, 'final.mp4', job.files_v)}" download="video-${job.id}.mp4"
          class="inline-flex items-center gap-1 px-1.5 py-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800" title="Tải final.mp4">
          <i data-lucide="download" class="w-3.5 h-3.5"></i><span class="hidden 2xl:inline">Tải</span></a>`
          : html`<span class="inline-flex items-center gap-1 px-1.5 py-1 opacity-40" title="Chưa có video"><i data-lucide="download" class="w-3.5 h-3.5"></i><span class="hidden 2xl:inline">Tải</span></span>`}
        <button data-action="delete" data-job="${job.id}" title="Xoá (chuyển vào projects/_trash/)"
          class="p-1 rounded hover:bg-red-500/10 hover:text-red-500"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>
      </footer>
    </article>`;
}

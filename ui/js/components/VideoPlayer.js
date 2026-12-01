// Play a job's final.mp4 in a modal (9:16, seekable — the API serves HTTP ranges).

import { html } from '../util/html.js';
import { duration } from '../util/format.js';
import { fileUrl } from '../api.js';
import { openModal } from './Modal.js';

export function openVideoPlayer(job, rel = 'final.mp4') {
  const src = fileUrl(job.id, rel, job.files_v);
  return openModal({
    title: `#${job.id} · ${job.topic}`,
    size: 'md',
    body: html`
      <div class="flex flex-col items-center gap-3">
        <video src="${src}" controls autoplay playsinline class="max-h-[70vh] aspect-[9/16] rounded-lg bg-black"></video>
        <div class="text-xs text-gray-500">${job.duration_s ? `Thời lượng ${duration(job.duration_s)}` : ''}</div>
      </div>`,
    actions: [
      { label: 'Tải xuống', kind: 'ghost', onClick: () => { const a = document.createElement('a'); a.href = src; a.download = `video-${job.id}.mp4`; a.click(); } },
      { label: 'Chi tiết job', kind: 'primary', onClick: (close) => { close(); location.hash = `#/videos/${job.id}`; } },
    ],
  });
}

// "Giải phóng VRAM" = ollama stop for every loaded model (POST /api/ollama/unload). app.js handles every
// [data-action="free-vram"] on the page; put one next to anything that needs the 6 GB GPU (images, TTS, train).

import { html, cls } from '../util/html.js';

export function VramButton({ label = 'Giải phóng VRAM', small = false } = {}) {
  return html`
    <button type="button" data-action="free-vram" title="Dỡ model Ollama khỏi GPU (= ollama stop) trước khi tạo ảnh / đọc giọng / train"
      class="${cls('inline-flex items-center gap-1.5 rounded-lg font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40',
        small ? 'px-2.5 py-1 text-xs' : 'px-3 py-1.5 text-sm')}">
      <i data-lucide="memory-stick" class="${small ? 'w-3.5 h-3.5' : 'w-4 h-4'}"></i>${label}</button>`;
}

// toast text for the API answer
export function vramMessage(r) {
  const gpu = r.gpu ? ` · GPU ${r.gpu.mem_used_mb}/${r.gpu.mem_total_mb} MB` : '';
  if (r.freed?.length) return `Đã dỡ ${r.freed.join(', ')} khỏi VRAM${gpu}${r.note ? ` (${r.note})` : ''}`;
  return `${r.note || 'Không có gì để giải phóng'}${gpu}`;
}

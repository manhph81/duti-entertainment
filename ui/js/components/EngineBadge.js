// Who does / did each pipeline step: Claude (claude -p) · Model local (Ollama via chat.sh) · Agent chat · Máy (no chat
// model: TTS / image / music models, ffmpeg). Done creative steps show what really made them (projects/<job>/engines.json);
// the others show what WILL do them: the runner's mode for runner jobs, the local model for jobs made on this machine.

import { html, cls } from '../util/html.js';
import { STAGES } from '../util/format.js';

export const CREATIVE_STAGES = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'package'];
export const ENGINE = {
  claude: { label: 'Claude', icon: 'sparkles', tone: 'text-orange-600 dark:text-orange-400 border-orange-500/40 bg-orange-500/10', text: 'Claude CLI (claude -p) trên máy' },
  local: { label: 'Model local', icon: 'cpu', tone: 'text-emerald-600 dark:text-emerald-400 border-emerald-500/40 bg-emerald-500/10', text: 'Ollama qua ~/local-ai-agent/chat.sh' },
  chat: { label: 'Agent chat', icon: 'message-square', tone: 'text-sky-600 dark:text-sky-400 border-sky-500/40 bg-sky-500/10', text: 'agent trong cửa sổ chat ("làm tiếp job <id>")' },
  human: { label: 'Bạn sửa', icon: 'pencil', tone: 'text-fuchsia-600 dark:text-fuchsia-400 border-fuchsia-500/40 bg-fuchsia-500/10', text: 'bạn (sửa tay trên UI)' },
  tool: { label: 'Máy', icon: 'cog', tone: 'text-gray-500 border-gray-300 dark:border-gray-700', text: 'công cụ chạy trên máy, không dùng AI chat' },
};
export const TOOL_WORK = {
  assets: 'giọng VieNeu-TTS · ảnh Z-Image (mflux) · nhạc ACE-Step / thư viện · video stock Pexels',
  edit: 'ghép cảnh theo thời lượng giọng thật (edit.py)',
  compose: 'render FFmpeg + phụ đề, QA tự động',
};

// {key, label, detail, actual} for one stage. made = engines.json entry; planned = 'claude' | 'local' | 'chat'.
export function stageEngine(stage, made, planned) {
  if (!CREATIVE_STAGES.includes(stage)) return { key: 'tool', detail: TOOL_WORK[stage] || '', actual: false };
  if (made?.engine && ENGINE[made.engine]) return { key: made.engine, detail: made.model || '', actual: true };
  const p = typeof planned === 'object' && planned ? planned : { engine: planned, model: '' };   // server plan or a mode
  return { key: ENGINE[p.engine] ? p.engine : 'claude', detail: p.model || '', actual: false };
}

// "api:<account>:google/gemini-3.5-flash" → "gemini-3.5-flash"; Ollama "qwen3:14b" stays (the tag is the size).
// The badge is tiny; the tooltip has the full id.
export const shortModel = (m) => (m && m.startsWith('api:') ? m.split(':').slice(2).join(':').split('/').pop() : (m || ''));

export function EngineBadge(stage, made, planned, { small = true } = {}) {
  const e = stageEngine(stage, made, planned);
  const meta = ENGINE[e.key];
  const tip = `${STAGES[stage] || stage}: ${e.actual ? 'đã làm bằng' : 'sẽ làm bằng'} ${meta.text}${e.detail ? ` · ${e.detail}` : ''}`;
  const label = e.key !== 'tool' && e.detail ? shortModel(e.detail) : meta.label;
  return html`<span title="${tip}" class="${cls('inline-flex items-center gap-1 rounded border max-w-full', small ? 'px-1 py-px text-[9px]' : 'px-1.5 py-0.5 text-[11px]',
    meta.tone, !e.actual && e.key !== 'tool' && 'border-dashed opacity-80')}"><i data-lucide="${meta.icon}" class="${cls('shrink-0', small ? 'w-2.5 h-2.5' : 'w-3 h-3')}"></i><span class="truncate">${label}</span></span>`;
}

// The whole pipeline in one table (Trạng thái page, Tạo video): runner jobs vs the "Chạy bằng model local" button.
export function EngineTable(mode) {
  const order = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'assets', 'edit', 'compose', 'package'];
  return html`
    <table class="w-full text-sm">
      <thead><tr class="text-left text-xs text-gray-500 border-b border-gray-200 dark:border-gray-800">
        <th class="py-1.5 pr-2 font-medium">Bước</th><th class="py-1.5 pr-2 font-medium">Job giao runner (LINE / Tạo video)</th>
        <th class="py-1.5 font-medium">Nút “Chạy bằng model local”</th></tr></thead>
      <tbody class="divide-y divide-gray-100 dark:divide-gray-800">
        ${order.map((st, i) => html`
          <tr>
            <td class="py-1.5 pr-2 whitespace-nowrap"><span class="text-gray-400 text-xs">${i + 1}.</span> ${STAGES[st]}</td>
            <td class="py-1.5 pr-2">${EngineBadge(st, null, mode, { small: false })}${CREATIVE_STAGES.includes(st) ? '' : html` <span class="text-xs text-gray-500">${TOOL_WORK[st]}</span>`}</td>
            <td class="py-1.5">${CREATIVE_STAGES.includes(st) ? EngineBadge(st, null, 'local', { small: false }) : html`<span class="text-xs text-gray-400">như bên trái</span>`}</td>
          </tr>`)}
      </tbody>
    </table>
    <p class="mt-2 text-[11px] text-gray-500">Chế độ của runner chọn lúc bật <code>./run.sh</code>: Claude CLI đã đăng nhập → <b>Claude</b>; chưa đăng nhập nhưng có Ollama → <b>Model local</b>; không có cả hai → <b>Agent chat</b>.
      Viền nét đứt = sẽ làm; viền liền trên các bước của job = đã làm thật bằng engine đó.</p>`;
}

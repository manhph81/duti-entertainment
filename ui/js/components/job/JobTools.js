// "Công cụ" of a job made on this machine (stage.sh / chat): the long steps as buttons/forms instead of commands.
// Forms use data-task-form="<kind>" (app.js turns the fields into task params); character uses data-action.
// Jobs driven by the runner (LINE / UI "Giao cho runner") are steered from the Hành động panel instead.

import { html, cls } from '../../util/html.js';
import { STAGES } from '../../util/format.js';
import { EquivalentCommand, TaskButton } from '../TaskButton.js';
import { VramButton } from '../VramButton.js';
import { EngineFields } from '../EnginePicker.js';
import { redoConfirm } from './ReleaseBar.js';
import { AssetNow, ImagePick, VoicePick, assetPlan, perImage } from './AssetStatus.js';

export const CREATIVE = ['intake', 'research', 'proposal', 'script', 'scene_plan', 'package'];
const input = 'px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500';
const submit = (label, icon, style = 'primary') => html`
  <button type="submit" class="${cls('inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium border transition',
    style === 'primary' ? 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-600' : 'border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800')}">
    <i data-lucide="${icon}" class="w-4 h-4"></i>${label}</button>`;

const Tool = (title, icon, body) => html`
  <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
    <div class="flex items-center gap-2 text-sm font-semibold text-gray-800 dark:text-gray-100"><i data-lucide="${icon}" class="w-4 h-4 text-gray-400"></i>${title}</div>
    ${body}
  </div>`;

export const RUNNER_NOTE = html`<p class="text-xs text-gray-500">Job do runner điều khiển (LINE / “Giao cho runner”): duyệt / góp ý ở bước đang chờ; các bước dài runner tự chạy.</p>`;

// redo / do ONE creative step with the local-ai model (task stage_run)
export function CreativeTool(d, stage, engines = null) {
  const id = d.card.id;
  const done = (d.stages || []).find((s) => s.stage === stage)?.status === 'completed';
  return Tool(done ? `Làm lại ${STAGES[stage]} bằng model` : `Làm ${STAGES[stage]} bằng model`, 'sparkles', html`
    <form data-task-form="stage_run" data-task-confirm="${redoConfirm(d, stage)}" class="space-y-2">
      <input type="hidden" name="job" value="${id}"><input type="hidden" name="stage" value="${stage}">
      <textarea name="feedback" rows="2" maxlength="2000" placeholder="Góp ý cho model (tuỳ chọn) — vd: hook mạnh hơn, bớt số liệu"
        class="w-full ${input}"></textarea>
      ${engines ? EngineFields(engines, { localOnly: true, value: {}, stage,
        inherit: { engine: 'local', model: (d.engine_plan?.model || engines.default?.creative?.model || engines.default?.local_model) } }) : ''}
      <div class="flex flex-wrap items-center gap-3">
        ${submit(done ? 'Làm lại' : 'Chạy', 'play')}
        <label class="inline-flex items-center gap-1.5 text-xs text-gray-500"><input type="checkbox" name="auto" value="1"> tự duyệt nếu QA đạt</label>
      </div>
      <p class="text-[11px] text-gray-500">Model Ollama cần Ollama chạy; model API cần gateway local-ai-agent (:8888). Vài phút; xem tiến độ trong khung log.</p>
      ${EquivalentCommand(`./scripts/stage.sh run ${id} ${stage} [--feedback "…"] [--auto] [--model qwen3:8b|api:<account>:<model>]`)}
    </form>`);
}

export function AssetsTool(d) {
  const id = d.card.id;
  const hasAssets = !!d.assets;
  const st = d.asset_status;
  return Tool('Tạo / làm lại giọng · ảnh · nhạc', 'clapperboard', html`
    ${AssetNow(st)}
    <form data-task-form="assets" data-assets-form data-released="${d.release?.current && !d.release?.draft ? '1' : ''}" class="space-y-2">
      <input type="hidden" name="job" value="${id}">
      <div class="flex flex-wrap items-center gap-2">
        <select name="only" class="${input}" title="Phần cần làm">
          <option value="">Phần: tất cả</option>
          <option value="tts">Chỉ giọng đọc</option>
          <option value="images">Chỉ ảnh</option>
          <option value="music">Chỉ nhạc</option>
        </select>
        <select name="music" class="${input}" title="Nhạc nền">
          <option value="">Nhạc: theo config (music.default_source)</option>
          <option value="ai">Nhạc: AI tạo (ACE-Step)</option>
          <option value="skip">Nhạc: bỏ qua</option>
        </select>
        <label class="inline-flex items-center gap-1.5 text-xs text-gray-500" title="Giọng / nhạc: làm lại dù đã có. Ảnh: theo danh sách tick bên dưới (tick cảnh ✓ để vẽ lại)."><input type="checkbox" name="force" value="1"> làm lại cả phần đã có</label>
      </div>
      ${st?.voice ? html`<div data-voice-pick class="flex flex-wrap items-center gap-2">${VoicePick(st, d.voice_options)}
        <a href="#/voices" class="text-xs text-indigo-600 dark:text-indigo-300 hover:underline">${(d.voice_options || []).length ? 'Nghe thử ở Kho giọng' : 'Chưa có danh sách giọng — mở Kho giọng'}</a></div>` : ''}
      ${ImagePick(st, d.scene_plan?.scenes)}
      <p data-asset-plan class="text-xs font-medium text-indigo-600 dark:text-indigo-300">${assetPlan(st, { pick: st?.images?.total ? { todo: st.images.missing.length + st.images.stale.length, redo: 0 } : null })}</p>
      <div class="flex flex-wrap items-center gap-2">${submit(hasAssets ? 'Tạo phần còn thiếu' : 'Tạo giọng · ảnh · nhạc', 'wand-sparkles')}${VramButton({ small: true })}</div>
      <p class="text-[11px] text-gray-500">Ảnh AI ${perImage(st)} trên máy này: chọn ảnh vẽ lần này ở danh sách trên (mặc định: cảnh chưa có / đổi prompt), phần còn lại bấm lần sau. Đổi nhạc có sẵn: trang Thư viện nhạc. Đổi giọng: ô “Giọng” (chỉ job này) · giọng mặc định của nhân vật: trang Nhân vật.</p>
      ${EquivalentCommand(`./scripts/assets.sh ${id} [--only tts|images|music] [--scenes s03,s04] [--redo s01] [--skip images] [--voice "<giọng>"|@default] [--music ai|--skip music] [--force]`)}
    </form>`);
}

export function RenderTool(d) {
  const id = d.card.id;
  const hasAssets = !!d.assets;
  return Tool('Render video', 'film', html`
    <div class="flex flex-wrap gap-2">
      ${TaskButton({ kind: 'render', params: { job: id }, label: d.files?.final ? 'Render lại' : 'Render', icon: 'film', style: 'primary', disabled: !hasAssets,
        title: hasAssets ? 'Dựng + render final.mp4, QA tự động' : 'Chưa có asset' })}
      ${TaskButton({ kind: 'render', params: { job: id, preview: 15 }, label: 'Xem thử 15s', icon: 'eye', disabled: !hasAssets })}
    </div>
    <p class="text-[11px] text-gray-500">1–2 phút (Dựng + Render chạy cùng lúc). Xong thì video hiện ngay trên đây.</p>
    ${EquivalentCommand(`./scripts/render.sh ${id} [--preview 15]`)}`);
}

export function CharacterTool(d, characters = []) {
  const current = d.character?.preset ? d.character.preset.split('/').pop() : '';
  return Tool('Nhân vật', 'user-round', html`
    <div class="flex flex-wrap items-center gap-2">
      <select data-action="set-character" class="${input}" ${characters.length ? '' : 'disabled'}>
        <option value="">— Không dùng —</option>
        ${characters.map((ch) => html`<option value="${ch.id}" ${ch.id === current ? 'selected' : ''}>${ch.name || ch.id}${ch.lora ? ' · có LoRA' : ''}</option>`)}
      </select>
      ${d.character ? html`<span class="text-xs text-gray-500">đang dùng: <b>${d.character.name}</b></span>` : ''}
    </div>
    <p class="text-[11px] text-gray-500">Đổi trước bước Cảnh; đã có cảnh thì làm lại Cảnh rồi ảnh.</p>`);
}

// all tools at once (old "Công cụ" block — kept for tests / other callers)
export function JobTools(d, { characters = [], engines = null } = {}) {
  if (d.card.via === 'line') return RUNNER_NOTE;
  const next = CREATIVE.includes(d.card.stage) ? d.card.stage : 'script';
  return html`
    <div class="grid gap-3 lg:grid-cols-2">
      ${CreativeTool(d, next, engines)}${AssetsTool(d)}${RenderTool(d)}${CharacterTool(d, characters)}
    </div>`;
}

// "Hiện tại" of bước Giọng · ảnh · nhạc (GET /api/jobs/<id> → asset_status, studio/asset_status.py): which voice
// sections / AI images / music exist and are still valid, which would be (re)made, and what the button will do for the
// part chosen in the form — so nobody presses "Tạo phần còn thiếu" without knowing it means 55 minutes of images.

import { html, cls } from '../../util/html.js';
import { duration } from '../../util/format.js';
import { VoiceOptions } from '../VoiceSelect.js';

// minutes for n AI pictures: seconds per picture measured on this machine (image_s), else the 5-minute guess
export const imageMinutes = (n, st) => (n ? Math.max(1, Math.round((n * (st?.image_s || (st?.image_min || 5) * 60)) / 60)) : 0);
export const perImage = (st) => (st?.image_s ? (st.image_s < 90 ? `~${Math.round(st.image_s)} giây/ảnh` : `~${Math.round(st.image_s / 60)} phút/ảnh`) : '~5 phút/ảnh');

const list = (ids, max = 6) => (ids.length > max ? `${ids.slice(0, max).join(', ')} +${ids.length - max}` : ids.join(', '));
const MUSIC_CHOICE = { '': 'theo config', ai: 'AI tạo (ACE-Step)', skip: 'bỏ qua' };
const SOURCE = (v) => ({ job: 'giọng riêng job này', character: `giọng của nhân vật ${v.character || ''}`.trim(), channel: 'giọng của kênh', config: 'giọng mặc định (config)' })[v.source] || '';
// the voice that would read the job after the choice in the form ('' = keep, '@default' = drop the job's own voice)
export const targetVoice = (v, choice) => (choice === '@default' ? (v.character_voice || v.config_voice) : (choice || v.voice));

function Row(icon, title, tone, main, sub = '') {
  return html`
    <div class="flex items-start gap-2">
      <i data-lucide="${icon}" class="${cls('w-4 h-4 mt-0.5 shrink-0', tone)}"></i>
      <div class="min-w-0"><div class="text-sm"><b>${title}</b> · ${main}</div>${sub ? html`<div class="text-[11px] text-gray-500">${sub}</div>` : ''}</div>
    </div>`;
}

export function AssetNow(st) {
  if (!st || st.error) return html`<p class="text-xs text-gray-500">Không đọc được trạng thái asset${st?.error ? `: ${st.error}` : ''}.</p>`;
  const v = st.voice;
  const im = st.images;
  const mu = st.music;
  const ok = 'text-emerald-500';
  const warn = 'text-amber-500';
  const voiceRow = !v ? Row('mic', 'Giọng đọc', 'text-gray-400', 'chưa có kịch bản')
    : Row('mic', 'Giọng đọc', v.missing.length || v.stale.length ? warn : ok,
      html`${v.ok.length}/${v.total} đoạn có giọng${v.stale.length ? html` · <span class="text-amber-600 dark:text-amber-400">${v.stale.length} cần đọc lại (${list(v.stale)})</span>` : ''}${v.missing.length ? html` · <span class="text-amber-600 dark:text-amber-400">${v.missing.length} chưa có (${list(v.missing)})</span>` : ''}`,
      `${v.provider} · ${v.voice}${v.source ? ` — ${SOURCE(v)}` : ''}${v.made_with && (v.made_with.voice !== v.voice || v.made_with.provider !== v.provider) ? ` (giọng đã đọc: ${v.made_with.voice} → đoạn nào đọc lại sẽ dùng giọng mới)` : ''}${v.seconds ? ` · tổng ${duration(v.seconds)}` : ''}`);
  const ch = im?.character;
  const imageRow = !im ? Row('image', 'Ảnh AI', 'text-gray-400', 'chưa có kế hoạch cảnh')
    : Row('image', 'Ảnh AI', im.missing.length || im.stale.length ? warn : ok,
      html`${im.ok.length}/${im.total} cảnh có ảnh${im.stale.length ? html` · <span class="text-amber-600 dark:text-amber-400">${im.stale.length} cần vẽ lại (${list(im.stale)})</span>` : ''}${im.missing.length ? html` · <span class="text-amber-600 dark:text-amber-400">${im.missing.length} chưa có (${list(im.missing)})</span>` : ''}`,
      `Z-Image (mflux)${ch ? ` · nhân vật ${ch.name} ở ${ch.scenes.length} cảnh, seed ${ch.seed}${ch.lora ? ', có LoRA' : ', chưa LoRA (mặt chỉ na ná)'}` : ''} · ${im.text_cards} thẻ chữ (vẽ lúc render)`);
  const musicRow = Row('music', 'Nhạc', mu.file ? ok : warn,
    mu.file ? html`có — ${mu.label || 'không rõ nguồn'}${mu.cut ? ` · cắt ${duration(mu.cut.from_s)} → ${duration(mu.cut.from_s + mu.cut.length_s)}` : ''}${mu.duration_s ? ` · ${duration(mu.duration_s)}` : ''}` : html`chưa có`,
    mu.file ? '' : `Tạo lúc này sẽ theo config: ${mu.default_source === 'file' ? 'nhạc có sẵn (thư viện)' : 'AI tạo (ACE-Step, rất lâu lần đầu)'}`);
  return html`
    <div data-asset-now class="rounded-lg border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-950/50 p-3 space-y-2">
      <div class="text-[11px] font-semibold uppercase tracking-wide text-gray-500">Hiện tại</div>
      ${voiceRow}${imageRow}${musicRow}
      ${st.contact_sheet ? '' : html`<p class="text-[11px] text-gray-500">Chưa có contact sheet (làm khi đủ giọng + ảnh + nhạc).</p>`}
    </div>`;
}

// what pressing the button does for the chosen part / "làm lại cả phần đã có" / music choice — one line
export function assetPlan(st, { only = '', force = false, music = '', voice = '', released = false, pick = null } = {}) {
  if (!st || st.error) return '';
  const parts = [];
  const v = st.voice;
  const im = st.images;
  if ((only === '' || only === 'tts') && v) {
    const target = targetVoice(v, voice);
    const changed = target !== v.voice;
    const n = force || changed ? v.total : v.missing.length + v.stale.length;
    const made = v.ok.length + v.stale.length > 0;
    parts.push(changed ? `đọc lại ${n} đoạn bằng giọng ${target}${made ? ` (Dựng · Render · Caption thành chưa làm${released ? ', mở bản nháp' : ''})` : ''}`
      : n ? `đọc ${n} đoạn giọng` : 'giữ giọng đọc');
  }
  if ((only === '' || only === 'images') && im) {
    // pick = what is ticked in the image list ({todo, redo}); no list → every missing / stale picture (all with force)
    const n = pick ? pick.todo + pick.redo : (force ? im.total : im.missing.length + im.stale.length);
    const left = pick ? im.missing.length + im.stale.length - pick.todo : 0;
    parts.push(n ? `vẽ ${n} ảnh (~${imageMinutes(n, st)} phút)${left > 0 ? ` · ${left} ảnh còn thiếu để lần sau` : ''}`
      : pick && im.missing.length + im.stale.length ? 'chưa vẽ ảnh nào' : 'giữ ảnh');
  }
  if (only === '' || only === 'music') {
    if (music === 'skip') parts.push('bỏ qua nhạc');
    else if (st.music.file && !force && music !== 'ai') parts.push('giữ nhạc');
    else parts.push(`tạo nhạc: ${music === 'ai' ? MUSIC_CHOICE.ai : (st.music.default_source === 'file' ? 'nhạc có sẵn (theo config)' : 'AI tạo (theo config)')}`);
  }
  return `Bấm nút sẽ: ${parts.join(' · ')}${only === '' || only === 'music' ? '' : ' · nhạc giữ nguyên'}.`;
}

// assets form changed: the music choice only matters when music is made, the voice choice when the voice is read;
// refresh the "bấm nút sẽ…" line and ask before a voice change that redoes finished steps
export function syncAssetsForm(form, st) {
  const f = new FormData(form);
  const only = String(f.get('only') || '');
  const show = (sel, on) => {
    const el = form.querySelector(sel);
    if (!el) return;
    el.classList.toggle('hidden', !on);
    el.disabled = !on;                                  // not sent: the server ignores / refuses it for other parts
  };
  const withMusic = only === '' || only === 'music';
  const withVoice = only === '' || only === 'tts';
  show('select[name="music"]', withMusic);
  show('select[name="voice"]', withVoice);
  form.querySelector('[data-voice-pick]')?.classList.toggle('hidden', !withVoice);
  const voice = withVoice ? String(f.get('voice') || '') : '';
  const pick = syncImagePick(form, st, only === '' || only === 'images');
  const released = form.dataset.released === '1';
  const plan = form.querySelector('[data-asset-plan]');
  if (plan) plan.textContent = assetPlan(st, { only, force: !!f.get('force'), music: withMusic ? String(f.get('music') || '') : '', voice, released, pick });
  const v = st?.voice;
  const changing = v && voice && targetVoice(v, voice) !== v.voice && v.ok.length + v.stale.length > 0;
  form.dataset.taskConfirm = changing ? voiceConfirm(v, targetVoice(v, voice), released) : '';
}

export function voiceConfirm(v, target, released) {
  return [`Đổi giọng ${v.voice} → ${target} cho job này: đọc lại cả ${v.total} đoạn.`,
    'Các bước Dựng, Render, Caption thành “chưa làm”; giọng cũ được giữ trong lịch sử bước Giọng · ảnh · nhạc.',
    released ? 'Job đã phát hành → mở bản nháp; bản phát hành vẫn xem / tải được.' : ''].filter(Boolean).join('\n');
}

// the voice picker of the assets form: '' keeps the voice the job has now, '@default' drops the job's own voice
export function VoicePick(st, options) {
  const v = st?.voice;
  if (!v) return '';
  const back = v.character_voice || v.config_voice;
  return html`
    <select name="voice" class="px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800 focus:outline-none focus:border-indigo-500 w-full sm:w-80 truncate" title="Giọng đọc của job này">
      ${VoiceOptions(options, '', { blank: `Giọng: giữ ${v.voice} (${SOURCE(v)})`, current: v.voice })}
      ${v.source === 'job' && back !== v.voice ? html`<option value="@default">↩ Về ${v.character_voice ? `giọng nhân vật ${v.character}` : 'giọng mặc định'}: ${back}</option>` : ''}
    </select>`;
}

// small status chip of one scene / one voice section
export function StateChip(state) {
  const map = { ok: ['✓ khớp', 'bg-emerald-600/80'], stale: ['↻ sẽ làm lại', 'bg-amber-500 text-gray-900'], missing: ['chưa có', 'bg-gray-600/80'] };
  const [t, c] = map[state] || ['', ''];
  return t ? html`<span class="${cls('text-[10px] px-1.5 py-0.5 rounded text-white font-medium', c)}">${t}</span>` : '';
}

export function sceneState(st, id) {
  const im = st?.images;
  if (!im) return '';
  return im.stale.includes(id) ? 'stale' : im.missing.includes(id) ? 'missing' : im.ok.includes(id) ? 'ok' : '';
}

export function voiceState(st, id) {
  const v = st?.voice;
  if (!v) return '';
  return v.stale.includes(id) ? 'stale' : v.missing.includes(id) ? 'missing' : v.ok.includes(id) ? 'ok' : '';
}

// ---- which AI pictures to draw this time (one picture ≈ 5 minutes): ticked missing / stale scenes → scenes=…,
// ticked scenes whose picture still matches → redo=… (drawn again), nothing ticked → no_images=1 (voice + music only)
const SHORT = (t, n = 70) => (t && t.length > n ? `${t.slice(0, n - 1)}…` : t || '');

export function ImagePick(st, scenes) {
  const im = st?.images;
  if (!im || !im.total) return '';
  const state = (id) => sceneState(st, id);
  const ai = (scenes || []).filter((x) => x.visual_type === 'ai_image' && state(x.id));
  const todo = ai.filter((x) => state(x.id) !== 'ok').map((x) => x.id);
  return html`
    <div data-image-pick class="rounded-lg border border-gray-200 dark:border-gray-800 p-2.5 space-y-2">
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <b class="text-gray-700 dark:text-gray-200">Ảnh sẽ vẽ lần này</b>
        <span data-pick-count class="text-gray-500">${todo.length}/${ai.length} ảnh · ~${imageMinutes(todo.length, st)} phút</span>
        <span class="flex-1"></span>
        ${[['todo', 'Cảnh thiếu / đổi prompt'], ['none', 'Bỏ hết'], ['all', 'Tất cả']].map(([k, t]) => html`
          <button type="button" data-asset-pick="${k}" class="px-2 py-0.5 rounded border border-gray-200 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800">${t}</button>`)}
      </div>
      <div class="grid gap-0.5 max-h-64 overflow-y-auto pr-1">
        ${ai.map((x) => html`
          <label class="flex items-start gap-2 px-1.5 py-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800/60 cursor-pointer" title="${x.description || x.prompt || ''}">
            <input type="checkbox" data-pick value="${x.id}" data-state="${state(x.id)}" ${state(x.id) !== 'ok' ? 'checked' : ''} class="mt-0.5">
            <span class="font-mono text-[11px] text-gray-500 w-8 shrink-0">${x.id}</span>
            <span class="shrink-0 whitespace-nowrap w-[4.5rem]">${StateChip(state(x.id))}</span>
            <span class="text-[11px] text-gray-600 dark:text-gray-400 min-w-0 truncate">${SHORT(x.description || x.prompt, 90)}</span>
          </label>`)}
      </div>
      <input type="hidden" name="scenes" value="${todo.join(',')}"><input type="hidden" name="redo" value="">
      <input type="hidden" name="no_images" value="${todo.length ? '' : '1'}">
      <p class="text-[10px] text-gray-500">Tick cảnh đã khớp (✓) = vẽ lại cảnh đó. Ảnh không tick vẫn giữ “chưa có” — bấm lần sau.</p>
    </div>`;
}

// keep the hidden scenes / redo / no_images fields and the counter in step with the ticks → {todo, redo} | null
export function syncImagePick(form, st, on) {
  const box = form.querySelector('[data-image-pick]');
  if (!box) return null;
  box.classList.toggle('hidden', !on);
  const boxes = [...box.querySelectorAll('input[data-pick]')];
  const sel = boxes.filter((b) => b.checked);
  const todo = sel.filter((b) => b.dataset.state !== 'ok').map((b) => b.value);
  const redo = sel.filter((b) => b.dataset.state === 'ok').map((b) => b.value);
  const set = (name, v) => { const el = form.querySelector(`input[name="${name}"]`); if (el) el.value = on ? v : ''; };
  set('scenes', todo.join(','));
  set('redo', redo.join(','));
  set('no_images', sel.length ? '' : '1');
  const count = box.querySelector('[data-pick-count]');
  if (count) count.textContent = `${sel.length}/${boxes.length} ảnh · ~${imageMinutes(sel.length, st)} phút`;
  return on ? { todo: todo.length, redo: redo.length } : null;
}

// quick buttons of the image list
export function pickImages(form, which) {
  form.querySelectorAll('[data-image-pick] input[data-pick]').forEach((b) => {
    b.checked = which === 'all' || (which === 'todo' && b.dataset.state !== 'ok');
  });
}

// ---- live progress of the assets.sh run (asset_status.progress ← assets/run.log): step, voice sections, pictures
const STEP_LABEL = { tts: 'Giọng đọc', images: 'Ảnh AI', stock: 'Video stock', music: 'Nhạc nền' };
const STEP_ICON = { done: '✔', running: '⏳', failed: '✘', skipped: '–', pending: '·' };
const secs = (s) => (s >= 90 ? `${Math.round(s / 60)} phút` : `${Math.round(s)} giây`);

export function progressLine(p) {
  if (!p) return '';
  const im = p.images || {};
  if (p.step === 'images' && im.todo != null) return `ảnh ${im.done}/${im.todo}${im.left_s ? ` · còn ~${secs(im.left_s)}` : ''}`;
  if (p.step === 'tts' && p.voice?.total) return `giọng ${p.voice.done}/${p.voice.total}`;
  return p.step ? STEP_LABEL[p.step] || p.step : '';
}

export function AssetProgress(p) {
  if (!p || !p.running) return '';
  const im = p.images || {};
  const pct = im.todo ? Math.round((100 * im.done) / im.todo) : 0;
  return html`
    <div data-asset-progress class="rounded-lg border border-indigo-500/30 bg-indigo-500/5 p-3 space-y-2">
      <div class="flex items-center gap-2 text-sm font-semibold text-indigo-600 dark:text-indigo-300">
        <i data-lucide="loader-circle" class="w-4 h-4 animate-spin"></i>Đang tạo giọng · ảnh · nhạc${p.started ? html` <span class="text-[11px] font-normal text-gray-500">từ ${p.started.slice(11, 16)}</span>` : ''}
      </div>
      <div class="grid gap-1 text-xs">
        ${Object.entries(p.steps || {}).filter(([, st]) => st !== 'skipped').map(([k, st]) => html`
          <div class="${cls('flex items-center gap-2', st === 'running' ? 'text-gray-900 dark:text-gray-100 font-medium' : 'text-gray-500', st === 'failed' && 'text-red-600 dark:text-red-400')}">
            <span class="w-4 text-center">${STEP_ICON[st] || '·'}</span><span class="w-24">${STEP_LABEL[k] || k}</span>
            <span>${k === 'tts' && p.voice?.total ? `${p.voice.done}/${p.voice.total} đoạn` : ''}${k === 'images' && im.todo != null
              ? `${im.done}/${im.todo} ảnh${im.kept ? ` (giữ ${im.kept} ảnh cũ)` : ''}${im.current ? ` · đang vẽ ${im.current}` : ''}${im.avg_s ? ` · ~${secs(im.avg_s)}/ảnh` : ''}${im.left_s ? ` · còn ~${secs(im.left_s)}` : ''}` : ''}</span>
          </div>`)}
      </div>
      ${p.step === 'images' && im.todo ? html`<div class="h-1.5 rounded-full bg-gray-200 dark:bg-gray-800 overflow-hidden"><div class="h-full bg-indigo-500" style="width:${pct}%"></div></div>` : ''}
    </div>`;
}

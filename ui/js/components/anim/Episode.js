// Làm hoạt hình 2D · Xem + sửa một tập (#/anim/job/<id>, docs/ANIMATION-PLAN.md A7).
// The page (build/anim/index.html?preview=1) plays in an iframe with its voices: play / pause / scrub through its
// window.__preview (studio/puppet.py). Every line can change speaker, words, face, arms, move → PUT /api/anim/jobs/<id>/lines:
// both files saved, the steps after them "chưa làm" like any edited step; same words → the page is rebuilt at once,
// new words → "Đọc giọng câu đổi" (task anim_voices, only those lines) then "Dựng + render" (task anim_render).

import { html } from '../../util/html.js';
import { on, setHTML } from '../../util/dom.js';
import { anim, animPageUrl, fileUrl } from '../../api.js';
import { EmptyState, Spinner } from '../EmptyState.js';
import { TaskButton } from '../TaskButton.js';
import { btn, input, primary } from './Characters.js';

const STEP_LABEL = { intake: 'Brief', research: 'Research', proposal: 'Góc', script: 'Kịch bản', animation_plan: 'Phân cảnh',
  voices: 'Giọng', compose: 'Dựng', render: 'Render', package: 'Caption' };
const ICON = { completed: '✅', awaiting_human: '⏸️', in_progress: '🔄', failed: '❌', paused: '⏯️' };
const EXPR = { neutral: 'bình thường', happy: 'vui', surprised: 'ngạc nhiên', sad: 'buồn', angry: 'giận', cry: 'khóc', laugh: 'cười lớn',
  sleepy: 'buồn ngủ', doubt: 'nghi ngờ', nervous: 'lo lắng', proud: 'tự hào', stuffed: 'má phồng' };
const POSE = { rest: 'thả tay', wave: 'vẫy', point: 'chỉ', open: 'giang tay', cheer: 'reo', shrug: 'nhún vai', hips: 'chống hông',
  think: 'nghĩ', cover: 'che miệng' };
const ACT = { bounce: 'nhún', hop: 'nhảy', shake: 'lắc', nod: 'gật', lean: 'nghiêng', tremble: 'run' };
const clock = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;

const opt = (value, label, cur) => html`<option value="${value}" ${value === cur ? 'selected' : ''}>${label}</option>`;

export function LineRow(ln, cast) {
  const who = cast.find((c) => c.puppet === ln.who) || cast[0] || { expressions: [], poses: [] };
  return html`
    <tr data-line="${ln.id}" class="align-top">
      <td class="py-2 pr-2 text-xs text-gray-500 whitespace-nowrap">
        <button type="button" data-ep="seek" title="Xem từ câu này" class="${btn} !px-1.5 !py-0.5"><i data-lucide="play" class="w-3 h-3"></i>${ln.id}</button>
        <div class="mt-1">cảnh ${ln.scene + 1}${ln.voice_s ? ` · ${ln.voice_s.toFixed(1)}s` : ''}${ln.voice_ok ? '' : html` · <b class="text-amber-600">chưa có giọng</b>`}</div></td>
      <td class="py-2 pr-2"><select data-f="who" class="${input} !py-1 text-xs">${cast.map((c) => opt(c.puppet, c.name, ln.who))}</select></td>
      <td class="py-2 pr-2 min-w-[16rem]"><textarea data-f="narration" rows="2" maxlength="600" class="w-full ${input} text-sm">${ln.narration}</textarea>
        ${ln.subtitle_text !== ln.narration ? html`<input data-f="subtitle_text" maxlength="600" value="${ln.subtitle_text}" title="Phụ đề (số viết bằng chữ số)"
          class="mt-1 w-full ${input} !py-1 text-xs">` : ''}</td>
      <td class="py-2 pr-2"><select data-f="emotion" class="${input} !py-1 text-xs">${who.expressions.map((e) => opt(e, EXPR[e] || e, ln.emotion))}</select></td>
      <td class="py-2 pr-2"><select data-f="pose" class="${input} !py-1 text-xs">${who.poses.map((p) => opt(p, POSE[p] || p, ln.pose))}</select></td>
      <td class="py-2"><select data-f="action" class="${input} !py-1 text-xs">${opt('', '—', ln.action || '')}${Object.keys(ACT).map((a) => opt(a, ACT[a], ln.action || ''))}</select></td>
    </tr>`;
}

export function Steps(steps) {
  return html`<ol class="flex flex-wrap gap-1.5 text-xs">${steps.map((s) => html`<li class="px-2 py-0.5 rounded-full border border-gray-200 dark:border-gray-800
    ${s.status === 'awaiting_human' ? 'bg-amber-500/10 border-amber-500/40' : s.status === 'completed' ? '' : 'text-gray-500'}">
    ${ICON[s.status] || '⬜'} ${STEP_LABEL[s.stage] || s.stage}</li>`)}</ol>`;
}

export function EpisodeView(ep) {
  const wide = ep.width > ep.height;
  const waiting = ep.steps.find((s) => s.status === 'awaiting_human');
  const busy = !!ep.tasks?.length || ['running', 'queued', 'waiting_agent'].includes(ep.state);
  const stale = ep.lines.filter((l) => !l.voice_ok).length;
  return html`
    <div class="space-y-4">
      <div class="flex flex-wrap items-center gap-2">
        <a href="#/anim?tab=san-xuat" class="${btn}"><i data-lucide="arrow-left" class="w-3.5 h-3.5"></i>Tập hoạt hình</a>
        <h2 class="font-semibold text-gray-900 dark:text-gray-100">#${ep.job} · ${ep.title || ''}</h2>
        <span class="text-xs text-gray-500">${ep.cast.map((c) => `${c.name} (${c.voice || 'chưa có giọng'})`).join(' · ')}</span>
      </div>
      ${Steps(ep.steps)}
      ${busy ? html`<p class="text-xs text-amber-600 dark:text-amber-400">⏳ Runner / tác vụ đang làm job này — sửa câu được sau khi xong.</p>` : ''}
      <div class="grid gap-4 ${wide ? '' : 'lg:grid-cols-[22rem_minmax(0,1fr)]'}">
        <section class="space-y-2">
          ${ep.page ? html`
            <div data-ep="stage" class="relative w-full ${wide ? 'aspect-[16/9]' : 'aspect-[9/16] max-w-[22rem]'} rounded-xl overflow-hidden bg-black">
              <iframe data-ep="frame" src="${animPageUrl(ep.job, ep.page_v)}" title="Xem trước tập ${ep.job}"
                class="absolute top-0 left-0 border-0 origin-top-left" style="width:${ep.width}px;height:${ep.height}px"></iframe>
            </div>
            <div class="flex items-center gap-2">
              <button type="button" data-ep="play" class="${primary} !px-2.5"><i data-lucide="play" class="w-4 h-4"></i></button>
              <input data-ep="scrub" type="range" min="0" max="100" step="0.05" value="0" class="flex-1">
              <span data-ep="time" class="text-xs tabular-nums text-gray-500 w-20 text-right">0:00</span>
            </div>
            <p class="text-[11px] text-gray-500">Bản xem nhanh trong trình duyệt (chưa có nhạc nền). Video thật: Dựng + render.</p>`
          : EmptyState({ icon: 'film', title: 'Chưa có trang dựng', text: stale ? `Còn ${stale} câu chưa có giọng — bấm Đọc giọng.` : 'Bấm Dựng + render, hoặc chạy tiếp job.' })}
          ${ep.final ? html`<details class="text-sm"><summary class="cursor-pointer text-gray-600 dark:text-gray-300">🎬 Video đã render (final.mp4)</summary>
            <video src="${fileUrl(ep.job, 'final.mp4', ep.page_v)}" controls playsinline preload="none" class="mt-2 w-full max-w-[22rem] rounded-lg bg-black"></video></details>` : ''}
          <div class="flex flex-wrap gap-2">
            ${TaskButton({ kind: 'anim_voices', params: { job: ep.job }, label: stale ? `Đọc giọng (${stale} câu)` : 'Đọc giọng', icon: 'mic', disabled: busy,
              title: 'Chỉ đọc câu mới / đổi lời / đổi người nói (VieNeu, dùng GPU)' })}
            ${TaskButton({ kind: 'anim_render', params: { job: ep.job }, label: 'Dựng + render', icon: 'clapperboard', style: 'primary', disabled: busy || stale > 0,
              title: stale ? 'Đọc giọng trước' : 'HyperFrames → video + nhạc nền → final.mp4 (vài phút)' })}
            <button type="button" data-ep="resume" class="${btn}" ${busy ? 'disabled' : ''} title="Runner làm các bước còn lại (giọng, dựng, render, caption)">
              <i data-lucide="play-circle" class="w-3.5 h-3.5"></i>Chạy tiếp job</button>
            ${waiting ? html`<button type="button" data-ep="approve" class="${btn} !border-emerald-500/50 text-emerald-700 dark:text-emerald-300" ${busy ? 'disabled' : ''}>
              <i data-lucide="check" class="w-3.5 h-3.5"></i>Duyệt ${STEP_LABEL[waiting.stage] || waiting.stage}</button>` : ''}
          </div>
        </section>
        <section class="space-y-2 min-w-0">
          <div class="flex items-center justify-between gap-2">
            <h3 class="text-sm font-semibold">${ep.lines.length} câu · ${ep.scenes.map((s, i) => `cảnh ${i + 1}: ${s.label || s.background}`).join(' · ')}</h3>
            <button type="button" data-ep="save" class="${primary}" ${busy ? 'disabled' : ''}><i data-lucide="save" class="w-4 h-4"></i>Lưu câu đã sửa</button>
          </div>
          <div class="overflow-x-auto"><table class="w-full text-left">
            <thead class="text-[11px] uppercase text-gray-500"><tr><th class="pr-2">Câu</th><th class="pr-2">Ai nói</th><th class="pr-2">Lời</th>
              <th class="pr-2">Mặt</th><th class="pr-2">Tay</th><th>Hành động</th></tr></thead>
            <tbody class="divide-y divide-gray-100 dark:divide-gray-800">${ep.lines.map((l) => LineRow(l, ep.cast))}</tbody></table></div>
          <p class="text-[11px] text-gray-500">Sửa xong bấm Lưu: các bước sau (giọng, dựng, render, caption) về “chưa làm”, bản cũ giữ trong versions/.
            Chỉ đổi mặt / tay / hành động thì trang dựng lại ngay; đổi lời hoặc người nói thì đọc lại giọng câu đó trước.</p>
        </section>
      </div>
    </div>`;
}

// the edited rows only: {id, who, narration, subtitle_text?, emotion, pose, action}
export function changedLines(root, lines) {
  const out = [];
  for (const ln of lines) {
    const row = root.querySelector(`[data-line="${ln.id}"]`);
    if (!row) continue;
    const v = (k) => row.querySelector(`[data-f="${k}"]`)?.value;
    const now = { who: v('who'), narration: (v('narration') || '').trim(), emotion: v('emotion'), pose: v('pose'), action: v('action') || '' };
    if (row.querySelector('[data-f="subtitle_text"]')) now.subtitle_text = (v('subtitle_text') || '').trim();
    const diff = Object.entries(now).filter(([k, x]) => x !== ((k === 'action' ? ln.action || '' : ln[k]) ?? ''));
    if (diff.length) out.push({ id: ln.id, ...Object.fromEntries(diff) });
  }
  return out;
}

export function mountEpisode(el, ctx, job) {
  let ep = null;
  let raf = 0;
  const offs = [];
  // the box's real size arrives after Tailwind styles it (and on every resize): scale the page to it each time
  const sizer = typeof ResizeObserver === 'function' ? new ResizeObserver(() => fit()) : null;
  const frameApi = () => el.querySelector('[data-ep="frame"]')?.contentWindow?.__preview;

  function fit() {                                   // the 1080×1920 page scaled into its box
    const box = el.querySelector('[data-ep="stage"]');
    const fr = el.querySelector('[data-ep="frame"]');
    if (box && fr && ep) fr.style.transform = `scale(${box.clientWidth / ep.width})`;
  }

  function track() {                                 // slider + time follow the page while it plays
    const p = frameApi();
    const sc = el.querySelector('[data-ep="scrub"]');
    if (p && sc) {
      sc.max = String(p.duration());
      sc.value = String(p.time());
      el.querySelector('[data-ep="time"]').textContent = `${clock(p.time())} / ${clock(p.duration())}`;
      const b = el.querySelector('[data-ep="play"] i');
      if (b && b.dataset.lucide !== (p.playing() ? 'pause' : 'play')) {
        el.querySelector('[data-ep="play"]').innerHTML = `<i data-lucide="${p.playing() ? 'pause' : 'play'}" class="w-4 h-4"></i>`;
        window.lucide?.createIcons({ root: el.querySelector('[data-ep="play"]') });
      }
    }
    raf = requestAnimationFrame(track);
  }

  function render() {
    setHTML(el, html`<div class="p-4 lg:p-6">${EpisodeView(ep)}</div>`);
    sizer?.disconnect();
    const box = el.querySelector('[data-ep="stage"]');
    if (box) sizer?.observe(box);
    fit();
  }

  async function load() {
    try {
      ep = await anim.episode(job);
      render();
    } catch (e) {
      setHTML(el, html`<div class="p-6">${EmptyState({ icon: 'wifi-off', title: `Không mở được tập #${job}`, text: e.message })}</div>`);
    }
  }

  offs.push(on(el, 'click', '[data-ep]', async (e, b) => {
    const what = b.dataset.ep;
    const p = frameApi();
    if (what === 'play' && p) (p.playing() ? p.pause() : p.play());
    else if (what === 'seek') {
      const ln = ep.lines.find((x) => x.id === b.closest('[data-line]').dataset.line);
      const doc = el.querySelector('[data-ep="frame"]')?.contentDocument;
      const a = doc?.getElementById(`s${ln.scene}a${ln.line}`);
      if (p && a) { p.seek(Number(a.dataset.start)); p.play(); }
    } else if (what === 'save') {
      const lines = changedLines(el, ep.lines);
      if (!lines.length) { ctx.toast('Chưa sửa câu nào.', { type: 'info' }); return; }
      b.disabled = true;
      try {
        const r = await anim.saveLines(job, lines);
        const tail = r.page ? 'Trang đã dựng lại — xem ngay.' : r.voices.length ? `Cần đọc giọng ${r.voices.length} câu (${r.voices.join(', ')}) — bấm Đọc giọng.` : '';
        ctx.toast(`Đã lưu ${r.changed.length} câu. ${tail}${r.qa && !r.qa.passed ? ` · QA kịch bản ${r.qa.score}/100: ${r.qa.issues[0] || ''}` : ''}`,
          { type: r.qa && !r.qa.passed ? 'warn' : 'success', ms: 9000 });
        load();
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 9000 }); b.disabled = false; }
    } else if (what === 'resume' || what === 'approve') {
      try {
        const r = await ctx.api.act(job, { action: what });
        ctx.toast(r.reply || 'Đã gửi cho runner.', { type: 'success', ms: 6000 });
        load();
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
    }
  }));
  offs.push(on(el, 'input', '[data-ep="scrub"]', (e, s) => { const p = frameApi(); if (p) { p.pause(); p.seek(Number(s.value)); } }));
  offs.push(on(el, 'change', '[data-f="who"]', (e, sel) => {      // the faces / arms of the new speaker
    const row = sel.closest('[data-line]');
    const ln = ep.lines.find((x) => x.id === row.dataset.line);
    const fresh = document.createElement('tbody');
    fresh.innerHTML = String(LineRow({ ...ln, who: sel.value, narration: row.querySelector('[data-f="narration"]').value }, ep.cast));
    row.replaceWith(fresh.firstElementChild);
    window.lucide?.createIcons({ root: el });
  }));
  const onResize = () => fit();
  window.addEventListener('resize', onResize);
  setHTML(el, html`<div class="p-6">${Spinner()}</div>`);
  load();
  raf = requestAnimationFrame(track);
  const unregister = ctx.registerRefresh(load);
  return () => { cancelAnimationFrame(raf); sizer?.disconnect(); window.removeEventListener('resize', onResize); offs.forEach((off) => off()); unregister(); };
}

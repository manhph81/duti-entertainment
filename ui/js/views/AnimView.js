// Làm hoạt hình 2D (#/anim, docs/ANIMATION-PLAN.md A6–A7): flat 2D puppet cartoons made on this machine (HyperFrames).
//   #/anim?tab=nhan-vat   characters: from the PROMPT design sheets, voice, approve      (components/anim/Characters.js)
//   #/anim?tab=phong      backgrounds as 9:16 / 16:9 show them                             (components/anim/Production.js)
//   #/anim?tab=san-xuat   topic → 1 video or a series, cast, format; the cartoon jobs      (components/anim/Production.js)
//   #/anim/job/<id>       watch an episode, change its lines, voices, render              (components/anim/Episode.js)

import { html } from '../util/html.js';
import { keepFields, on, setHTML } from '../util/dom.js';
import { anim, voiceSampleUrl } from '../api.js';
import { runTask } from '../components/TaskLog.js';
import { PageHeader } from '../components/common.js';
import { EmptyState, Spinner } from '../components/EmptyState.js';
import { CharactersTab, ListenLabel, drawWithAgent, showImage } from '../components/anim/Characters.js';
import { BackgroundsTab, ProductionTab, newRequest } from '../components/anim/Production.js';
import { mountEpisode } from '../components/anim/Episode.js';

export const TABS = [
  { id: 'san-xuat', label: 'Sản xuất', icon: 'clapperboard' },
  { id: 'nhan-vat', label: 'Nhân vật', icon: 'drama' },
  { id: 'phong', label: 'Phông', icon: 'image' },
];
const POLL_MS = 4000;

export function TabBar(current) {
  return html`<nav class="flex gap-1 border-b border-gray-200 dark:border-gray-800">${TABS.map((t) => html`
    <a href="#/anim?tab=${t.id}" class="inline-flex items-center gap-1.5 px-3 py-2 text-sm -mb-px border-b-2
      ${t.id === current ? 'border-indigo-500 text-indigo-600 dark:text-indigo-300 font-medium' : 'border-transparent text-gray-500 hover:text-gray-800 dark:hover:text-gray-200'}">
      <i data-lucide="${t.icon}" class="w-4 h-4"></i>${t.label}</a>`)}</nav>`;
}

export function mount(el, ctx) {
  if (ctx.params?.[0] === 'job' && ctx.params[1]) return mountEpisode(el, ctx, ctx.params[1]);
  const tab = TABS.some((t) => t.id === ctx.query?.tab) ? ctx.query.tab : 'san-xuat';
  let data = null;
  let channels = [];
  let timer = null;
  let alive = true;
  const offs = [];

  function render() {
    const body = data === null ? Spinner()
      : tab === 'nhan-vat' ? CharactersTab(data, drafts) : tab === 'phong' ? BackgroundsTab(data) : ProductionTab(data, channels);
    // the tab refreshes itself every few seconds while a job / task runs: what was typed in the form stays (topic, cast…)
    keepFields(el, '[data-anim-form]', () => setHTML(el, html`
      <div class="p-4 lg:p-6 space-y-4">
        ${PageHeader('Làm hoạt hình 2D', 'Nhân vật rối 2D phẳng nói qua lại, giọng riêng từng nhân vật, dựng và render trên máy này (HyperFrames).')}
        ${TabBar(tab)}
        ${body}
      </div>`));
    const kind = el.querySelector('[data-anim-form="new"] select[name="kind"]');
    if (kind) el.querySelector('[data-episodes]')?.classList.toggle('hidden', kind.value !== 'series');
  }

  async function load() {
    try {
      data = await anim.overview();
      render();
      clearTimeout(timer);
      if (alive && (data.tasks.length || data.jobs.some((j) => ['running', 'queued'].includes(j.state)))) timer = setTimeout(load, POLL_MS);
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'wifi-off', title: 'Không tải được tab Hoạt hình', text: e.message }));
    }
  }

  const puppetOf = (b) => data?.puppets.find((p) => p.id === b.closest('[data-puppet]')?.dataset.puppet);
  const drafts = { voice: {}, note: {}, listen: null };                // picked / typed but not saved: survives the refreshes
  // Nghe thử: one voice at a time; the same button pauses it, then goes on from there
  let player = null;
  const labels = () => el.querySelectorAll('[data-anim="listen"]').forEach((b) => {
    const card = b.closest('[data-puppet]');
    const state = drafts.listen?.pid === card?.dataset.puppet ? drafts.listen.state : null;
    setHTML(b, ListenLabel(state, !!data?.samples?.[card?.querySelector('[data-voice]')?.value]));
  });
  const stop = () => { player?.pause(); player = null; drafts.listen = null; labels(); };
  const play = (pid, voice) => {
    const sm = data?.samples?.[voice];
    if (!sm) return false;
    player?.pause();
    const a = new Audio(voiceSampleUrl(sm.name, sm.mtime));
    player = a;
    drafts.listen = { pid, state: 'playing' };
    a.onended = () => { if (player === a) stop(); };
    a.play().catch((err) => { if (player === a) stop(); ctx.toast(`Không phát được: ${err.message}`, { type: 'error' }); });
    labels();
    return true;
  };

  offs.push(on(el, 'click', '[data-anim]', async (e, b) => {
    const what = b.dataset.anim;
    if (what === 'draw') {
      const row = b.closest('[data-sheet]');
      drawWithAgent(row.dataset.sheet, row.querySelector('[data-note]')?.value || '', { toast: ctx.toast, onDone: load });
      return;
    }
    const p = puppetOf(b);
    if (!p) return;
    if (what === 'sheet' || what === 'compare') { showImage(p, what === 'compare' ? 'compare' : 'preview'); return; }
    const voice = b.closest('[data-puppet]').querySelector('[data-voice]').value || null;
    if (what === 'listen') {
      if (player && drafts.listen?.pid === p.id) {         // this one is heard: pause / go on
        if (drafts.listen.state === 'playing') { player.pause(); drafts.listen.state = 'paused'; }
        else { player.play().catch(() => stop()); drafts.listen.state = 'playing'; }
        labels();
        return;
      }
      if (!voice) { ctx.toast('Chọn một giọng trước.', { type: 'warn' }); return; }
      if (play(p.id, voice)) return;
      // no try of this voice yet: read one line of this character with it (task tts_try, VieNeu), then play it
      runTask('tts_try', { voice, text: `Chào cậu, tớ là ${p.name} đây! Hôm nay mình đi chơi nhé?` },
        { api: ctx.api, toast: ctx.toast, onDone: async () => { await load(); play(p.id, voice); } });
      return;
    }
    try {
      const r = await anim.setPuppet(p.id, { voice, approve: what === 'approve' });
      ctx.toast(what === 'approve' ? `Đã duyệt ${p.name} · giọng ${r.voice}.` : `${p.name}: giọng ${r.voice || '—'}.`, { type: 'success' });
      delete drafts.voice[p.id];
      load();
    } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
  }));

  offs.push(on(el, 'change', 'select[name="kind"]', (e, sel) => {   // the number of episodes only means something for a series
    el.querySelector('[data-episodes]')?.classList.toggle('hidden', sel.value !== 'series');
  }));
  offs.push(on(el, 'change', '[data-voice]', (e, sel) => {           // ▶ for a voice that has a try, 🎙 for one to read first
    const pid = sel.closest('[data-puppet]')?.dataset.puppet;
    if (pid) drafts.voice[pid] = sel.value;
    if (pid && drafts.listen?.pid === pid) stop();            // another voice: the old one stops
    else labels();
  }));
  offs.push(on(el, 'input', '[data-note]', (e, inp) => {
    const name = inp.closest('[data-sheet]')?.dataset.sheet;
    if (name) drafts.note[name] = inp.value;
  }));
  offs.push(on(el, 'submit', '[data-anim-form="new"]', async (e, form) => {
    e.preventDefault();
    const { kind, body } = newRequest(form);
    if (body.cast.length < 2 || body.cast.length > 4) { ctx.toast('Chọn 2–4 nhân vật.', { type: 'warn' }); return; }
    const b = form.querySelector('[type="submit"]');
    b.disabled = true;
    try {
      if (kind === 'series') {
        const r = await ctx.api.createSeries(body);
        ctx.toast('Đã tạo series (chưa lập kế hoạch) — chọn engine & model rồi bấm Lập kế hoạch.', { type: 'success', ms: 8000 });
        ctx.navigate(`/series/${r.series.id}`);
      } else {
        const r = await ctx.api.createJob(body);
        ctx.toast(`Đã tạo tập #${r.job}.`, { type: 'success' });
        form.reset();                                     // a new video starts from an empty form (refreshes keep typing)
        b.disabled = false;
        load();
      }
    } catch (err) { ctx.toast(err.message, { type: 'error', ms: 9000 }); b.disabled = false; }
  }));

  render();
  load();
  if (tab === 'san-xuat') ctx.api.channels().then((r) => { channels = r.channels || []; if (data) render(); }).catch(() => {});
  const unregister = ctx.registerRefresh(load);
  return () => { alive = false; clearTimeout(timer); player?.pause(); offs.forEach((off) => off()); unregister(); };
}

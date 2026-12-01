// "Series" (docs/SERIES-PLAN.md S1): #/series = create + list · #/series/S01 = plan (research chung + episodes), edit,
// approve, re-plan with a note, cancel. The planning itself is a background task (series_plan); this page polls while it runs.

import { html } from '../util/html.js';
import { library } from '../api.js';
import { on, setHTML } from '../util/dom.js';
import { openModal } from '../components/Modal.js';
import { confirmDialog } from '../components/ConfirmDialog.js';
import { openTaskLog } from '../components/TaskLog.js';
import { EmptyState } from '../components/EmptyState.js';
import { EngineFields, FallbackBox, FallbackFields, readFallbacks, setCatalog, suggestFallbacks, usesFallbacks } from '../components/EnginePicker.js';
import { voicesOf } from '../components/VoiceSelect.js';
import { ChannelField, applyPrefill, channelOf, channelPrefill } from '../components/channel/ChannelForm.js';
import {
  ChatPlanBox, ChatRunBox, ChatWarning, MODE_LABEL, OUTLINE_MAX, OutlineBox, outlineCount, PlanEditor, modeSwitchable, ResearchPool, SeriesForm, SeriesHeader, SeriesListPage, StoryBible, Timeline, blankEpisode, estimateLine, lockedCount, readPlan,
  readSeriesForm,
} from '../components/series/SeriesParts.js';
import { PublishSchedule, readSettings, startOf } from '../components/series/PublishSchedule.js';
import { scheduleEvents } from '../components/publish/PublishDialog.js';
import { SchedulePicker } from '../components/publish/SchedulePicker.js';

const POLL_MS = 3000;
const box = 'rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5';

export function mount(el, ctx) {
  const sid = ctx.params[0] || '';
  let list = null;
  let estimate = null;
  let detail = null;
  let eps = null;                                   // episodes being edited (detail page)
  let form = { characters: [], tracks: [], voices: [], tts: null, engines: null, channels: null };
  let values = {};
  let busy = false;
  const touched = new Set();                        // fields changed by hand: the channel's pre-fill leaves them alone
  const PREFILL = ['audience', 'duration', 'character', 'music', 'auto_approve'];
  let filled = new Set();

  function prefill() {                              // the picked channel ('' = default) → the new-series form (CHANNEL-PLAN P1)
    const pf = channelPrefill(channelOf(form.channels, values.channel));
    const { music, music_track: track, ...rest } = pf;
    for (const k of filled) if (!(k in rest) && !touched.has(k)) delete values[k];
    values = applyPrefill(values, rest, touched);
    if (!touched.has('music')) {
      if (music === 'track') { values.music = null; values.music_track = track; }
      else if (music) { values.music = music; values.music_track = null; }
      else if (filled.has('music')) { values.music = null; values.music_track = null; }
    }
    filled = new Set(Object.keys(pf));
  }
  let timer = null;
  let pub = null;                                   // series tự đăng (PB8): GET /api/series/<sid>/publish
  let pubForm = false;
  let pubStart = '';
  let pubTimer = null;

  let showForm = ctx.query.new === '1';             // list first; the form after "Tạo series" (#/series?new=1 opens it)

  function renderList() {
    setHTML(el, SeriesListPage({ list, showForm, channel: ctx.query.channel || '', box,
      form: showForm ? SeriesForm({ ...form, estimate, values, busy }) : '' }));
  }

  function renderDetail() {
    if (!detail) { setHTML(el, html`<div class="p-6 text-sm text-gray-500">Đang tải…</div>`); return; }
    const s = { ...detail.series, episodes: eps ?? detail.series.episodes };
    const editable = ['review', 'approved', 'plan_failed', 'running', 'paused'].includes(detail.series.state) && !(detail.tasks || []).length && s.episodes.length > 0;
    setHTML(el, html`
      <div class="p-4 lg:p-6 max-w-5xl mx-auto space-y-5">
        <div class="${box}">${SeriesHeader(detail)}</div>
        ${detail.agent_chat ? html`<div class="${box}">${ChatRunBox(detail)}</div>` : ''}
        ${detail.plan_chat && !detail.agent_chat ? html`<div class="${box}">${ChatPlanBox(detail)}</div>` : ''}
        <div class="${box}">${OutlineBox(detail.series, (detail.tasks || []).length > 0)}</div>
        ${s.episodes.some((e) => e.job) ? html`<div class="${box} space-y-3"><h3 class="font-semibold text-gray-900 dark:text-gray-100">Các tập</h3>${Timeline({ ...detail, series: s })}</div>` : ''}
        ${s.episodes.length ? html`<div class="${box}" data-part="series-publish">${PublishSchedule(pub, { startLocal: pubStart, showForm: pubForm })}</div>` : ''}
        ${s.episodes.length ? html`<div class="${box} space-y-3"><h3 class="font-semibold text-gray-900 dark:text-gray-100">Kế hoạch ${s.episodes.length} tập</h3>
          ${PlanEditor(s, detail.research, { editable, jobs: detail.jobs || {} })}</div>` : ''}
        ${s.settings?.mode === 'story'
          ? html`<div class="${box} space-y-3"><h3 class="font-semibold text-gray-900 dark:text-gray-100">Bối cảnh truyện (${detail.story?.characters?.length || 0} nhân vật)</h3>${StoryBible(detail.story)}</div>`
          : html`<div class="${box} space-y-3"><h3 class="font-semibold text-gray-900 dark:text-gray-100">Research chung (${detail.research?.facts?.length || 0} fact)</h3>${ResearchPool(detail.research)}</div>`}
      </div>`);
  }

  async function loadList() {
    try {
      const r = await ctx.api.seriesList({ channel: ctx.query.channel });   // #/series?channel=<id>: that channel's series
      list = r.items;
      estimate = r.estimate;
    } catch (e) { list = []; ctx.toast(e.message, { type: 'error' }); }
    if (!busy) { keepValues(); renderList(); }
  }

  async function loadDetail() {
    clearTimeout(timer);
    try {
      const d = await ctx.api.series(sid);
      const typing = el.contains(document.activeElement) && ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName);
      const ol = el.querySelector('textarea[name="outline_text"]');             // outline edited, not saved yet
      const outlineDirty = !!ol && ol.value.trim() !== (detail?.series?.outline || '').trim();
      detail = d;
      if (!typing && !outlineDirty) { eps = null; renderDetail(); }
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'list-x', title: `Không mở được series ${sid}`, text: e.message }));
      return;
    }
    const waitingAgent = (!!detail.plan_chat && ['draft', 'plan_failed'].includes(detail.series.state)) || !!detail.agent_chat;   // the agent works from the chat
    const live = (detail.tasks || []).length || waitingAgent || ['planning', 'approved', 'running'].includes(detail.series.state);
    if (live) timer = setTimeout(loadDetail, detail.series.state === 'running' ? 5000 : waitingAgent ? 10000 : POLL_MS);   // episodes progress
  }

  function paintPub() {
    const b = el.querySelector('[data-part="series-publish"]');
    if (b) setHTML(b, PublishSchedule(pub, { startLocal: pubStart, showForm: pubForm }));
  }
  async function loadPub() {
    clearTimeout(pubTimer);
    try {
      pub = await ctx.api.seriesPublish(sid);
      if (!pubForm) pubStart = startOf(pub);
      const typing = el.querySelector('[data-part="series-publish"]')?.contains(document.activeElement);
      if (!typing) paintPub();
    } catch { /* the series page shows its own error */ }
    if (pub?.on && el.isConnected) pubTimer = setTimeout(loadPub, 30000);      // states change on their own
  }
  async function pubAct(action, n = null) {
    try {
      const r = await ctx.api.seriesPublishAct(sid, action, n);
      pub = r;
      if (action === 'cancel') ctx.toast(`Đã huỷ ${r.result.cancelled} lịch chưa phát${r.result.problems.length ? ` · lỗi: ${r.result.problems.join('; ')}` : ''}.`, { type: r.result.problems.length ? 'warn' : 'success', ms: 8000 });
      paintPub();
    } catch (e) { ctx.toast(e.message, { type: 'error', ms: 8000 }); }
  }

  function keepValues() {
    const f = el.querySelector('form[data-series-form]');
    if (f) values = readSeriesForm(f);
  }

  async function act(action, extra = {}) {
    try {
      const r = await ctx.api.seriesAction(sid, { action, ...extra });
      if (r.reply) ctx.toast(r.reply, { type: 'success' });
      if (r.task) openTaskLog(r.task.id, { api: ctx.api, toast: ctx.toast, onDone: loadDetail });
    } catch (e) { ctx.toast(e.message, { type: 'error', ms: 8000 }); }
    loadDetail();
  }

  function editForm() { return el.querySelector('form[data-plan-form]'); }
  function currentEps() {
    const f = editForm();
    const base = eps ?? detail.series.episodes;
    const from = lockedCount(base);                   // made episodes: not in the form, kept as they are
    return f ? [...base.slice(0, from), ...readPlan(f, base.length, from).episodes] : base;
  }

  const offs = [
    on(el, 'input', 'form[data-series-form] input[name="episodes"]', (e, inp) => {
      const p = el.querySelector('[data-series-estimate]');
      if (p) p.textContent = estimateLine(Number(inp.value) || 0, estimate);
    }),
    on(el, 'change', 'form[data-series-form] select[name="mode"]', () => { keepValues(); renderList(); }),   // labels follow the mode
    on(el, 'click', '[data-action="series-new"], [data-action="series-new-close"]', (e, b) => {
      keepValues();                                   // closing keeps what was typed for the next "Tạo series"
      showForm = b.dataset.action === 'series-new';
      renderList();
      if (showForm) el.querySelector('[data-part="series-new"]')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
      if (showForm) el.querySelector('form[data-series-form] input[name="theme"]')?.focus({ preventScroll: true });
    }),
    on(el, 'input', 'form[data-series-form]', (e) => { if (PREFILL.includes(e.target.name)) touched.add(e.target.name); }),
    on(el, 'change', 'form[data-series-form]', (e) => {
      if (PREFILL.includes(e.target.name)) touched.add(e.target.name);
      if (e.target.name === 'channel') { keepValues(); prefill(); renderList(); }
    }),
    on(el, 'change', 'form[data-series-form] select[name="series_engine"]', (e, sel) => {   // chat: say how it plans, untick auto-approve
      const chat = (sel.value || form.engines?.default?.engine) === 'chat';
      const w = el.querySelector('[data-series-chat-warn]');
      if (w) w.hidden = !chat;
      const auto = sel.form?.querySelector('input[name="auto_approve"]');
      if (auto && chat) auto.checked = false;
    }),
    on(el, 'submit', 'form[data-series-form]', async (e, f) => {
      e.preventDefault();
      if (busy) return;
      values = readSeriesForm(f);
      if (values.theme.length < 3) { ctx.toast('Chủ đề cần ít nhất 3 ký tự.', { type: 'warn' }); return; }
      busy = true;
      renderList();
      try {
        const r = await ctx.api.createSeries(values);
        ctx.toast(r.chat ? `Đã tạo series ${r.series.id} — chép prompt ở trang series, dán vào agent chat để lập kế hoạch.`
          : `Đã tạo series ${r.series.id} — đang lập kế hoạch ${r.series.episodes} tập.`, { type: 'success', ms: r.chat ? 8000 : 4000 });
        ctx.navigate(`/series/${r.series.id}`);
      } catch (err) {
        busy = false;
        renderList();
        ctx.toast(err.message, { type: 'error', ms: 8000 });
      }
    }),
    on(el, 'input', '[data-outline] textarea', (e, ta) => {            // n / 6000 ký tự
      const c = ta.closest('[data-outline]').querySelector('[data-outline-count]');
      if (c) c.textContent = outlineCount(ta.value);
    }),
    on(el, 'change', 'input[data-outline-file]', async (e, inp) => {   // a file → its text in the textarea (nothing saved)
      const file = inp.files?.[0];
      inp.value = '';
      if (!file) return;
      const ta = inp.closest('[data-outline]').querySelector('textarea');
      let r;
      try { r = await library.outlineFromFile(file); } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); return; }
      const put = (text) => {
        ta.value = text;
        ta.dispatchEvent(new Event('input', { bubbles: true }));
        ta.focus();
        const heard = outlineCount(text).split(' · ').slice(1).join(' · ');
        ctx.toast(text.length > OUTLINE_MAX ? `Đã đọc ${r.name}: ${text.length} ký tự (${heard}) — tối đa ${OUTLINE_MAX}, rút gọn trước khi lưu.`
          : `Đã đọc ${r.name}: nhận ${r.chars} ký tự (${heard}) — xem lại rồi lưu.`, { type: text.length > OUTLINE_MAX ? 'warn' : 'success', ms: 8000 });
      };
      if (!ta.value.trim()) { put(r.text); return; }
      const m = openModal({
        title: `Dùng nội dung ${r.name}?`, size: 'sm',
        body: html`<p class="text-sm px-1">Ô phác thảo đang có ${ta.value.length} ký tự. File có ${r.chars} ký tự.</p>`,
        actions: [{ label: 'Thay bằng file', kind: 'primary', onClick: (close) => { close(); put(r.text); } },
          { label: 'Thêm vào cuối', kind: 'ghost', onClick: (close) => { close(); put(`${ta.value.trimEnd()}\n\n${r.text}`); } },
          { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
      });
    }),
    on(el, 'click', '[data-chat-plan-load]', async (e, b) => {         // engine chat, way 2: the full task to copy
      b.disabled = true;
      try {
        const { prompt } = await ctx.api.seriesPlanPrompt(sid);
        const ta = el.querySelector('[data-chat-plan-prompt]');
        if (ta) { ta.value = prompt; ta.hidden = false; }
        const cp = el.querySelector('[data-chat-plan-copy]');
        if (cp) cp.hidden = false;
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
      b.disabled = false;
    }),
    on(el, 'click', '[data-chat-plan-copy]', async () => {
      const ta = el.querySelector('[data-chat-plan-prompt]');
      try { await navigator.clipboard.writeText(ta?.value || ''); ctx.toast('Đã chép đề bài — dán vào agent chat.', { type: 'success', ms: 3000 }); }
      catch { ta?.select(); ctx.toast('Trình duyệt chặn clipboard — đã chọn sẵn, bấm Ctrl+C.', { type: 'warn' }); }
    }),
    on(el, 'submit', 'form[data-chat-plan-form]', async (e, f) => {    // the agent's answer → QA → plan (or the errors)
      e.preventDefault();
      const text = String(new FormData(f).get('answer') || '').trim();
      if (text.length < 20) { ctx.toast('Dán câu trả lời của agent (khối <<<FILE series_plan.json>>> … <<<END>>>).', { type: 'warn' }); return; }
      const btn = f.querySelector('button[type="submit"]');
      btn.disabled = true;
      try {
        const r = await ctx.api.seriesPlanAnswer(sid, text);
        if (r.ok) ctx.toast(`✔ Kế hoạch đạt QA — ${r.state === 'approved' ? 'đã duyệt, runner chạy tập 1' : 'xem và duyệt bên dưới'}.`, { type: 'success', ms: 8000 });
        else ctx.toast(`Chưa đạt QA (${r.issues.length} lỗi, xem ở trên) — nhờ agent sửa rồi dán lại. Đề bài mới đã kèm các lỗi.`, { type: 'warn', ms: 10000 });
        f.reset();
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
      btn.disabled = false;
      loadDetail();
    }),
    on(el, 'submit', 'form[data-outline-form]', async (e, f) => {      // nhân vật & phác thảo: save (+ plan again)
      e.preventDefault();
      const replan = e.submitter?.value === 'replan';
      if (replan && detail.series.episodes.length && !(await confirmDialog({ title: 'Lập lại kế hoạch theo phác thảo?',
        text: 'Kế hoạch hiện tại (danh sách tập, bối cảnh) sẽ được model lập lại theo phác thảo mới.', confirmLabel: 'Lưu & lập lại' }))) return;
      act('set_outline', { outline: new FormData(f).get('outline_text') || '', replan });
    }),
    on(el, 'submit', 'form[data-plan-form]', async (e, f) => {
      e.preventDefault();
      const base = eps ?? detail.series.episodes;
      const p = readPlan(f, base.length, ['running', 'paused'].includes(detail.series.state) ? lockedCount(base) : 0);
      try {
        const r = await ctx.api.saveSeriesPlan(sid, p);
        ctx.toast(r.series.plan_issues?.length ? `Đã lưu — còn ${r.series.plan_issues.length} lỗi cần sửa trước khi duyệt.` : 'Đã lưu — kế hoạch đạt, có thể duyệt.',
          { type: r.series.plan_issues?.length ? 'warn' : 'success' });
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
      eps = null;
      loadDetail();
    }),
    on(el, 'click', '[data-sa]', async (e, b) => {
      const a = b.dataset.sa;
      const i = Number(b.dataset.i);
      if (['up', 'down', 'remove', 'add'].includes(a)) {
        const list2 = currentEps().map((x, k) => ({ ...(eps ?? detail.series.episodes)[k], ...x }));
        if (a === 'up' && i > 0) [list2[i - 1], list2[i]] = [list2[i], list2[i - 1]];
        if (a === 'down' && i < list2.length - 1) [list2[i + 1], list2[i]] = [list2[i], list2[i + 1]];
        if (a === 'remove') list2.splice(i, 1);
        if (a === 'add') list2.push(blankEpisode());
        eps = list2;
        renderDetail();
        ctx.toast('Đã đổi danh sách tập — bấm “Lưu & kiểm tra kế hoạch”.', { type: 'info' });
        return;
      }
      if (a === 'approve') { act('approve_plan'); return; }
      if (a === 'pause' || a === 'resume') { act(a); return; }
      if (a === 'retry') {
        const st = detail.series.settings;
        const sel = 'w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800';
        const m = openModal({
          title: 'Khi một tập bị lỗi', size: 'sm',
          body: html`<div class="space-y-3 px-1">
            <label class="block space-y-1"><span class="text-sm">Tự chạy lại (chờ 1 phút mỗi lần)</span>
              <select data-part="n" class="${sel}">${[0, 1, 2, 3].map((k) => html`<option value="${k}" ${(st.auto_retry ?? 2) === k ? 'selected' : ''}>${k ? `${k} lần` : 'Không'}</option>`)}</select></label>
            <label class="block space-y-1"><span class="text-sm">Vẫn lỗi sau các lần đó</span>
              <select data-part="f" class="${sel}"><option value="pause" ${st.on_fail === 'skip' ? '' : 'selected'}>Tạm dừng series, chờ tôi</option>
                <option value="skip" ${st.on_fail === 'skip' ? 'selected' : ''}>Bỏ qua tập đó, chạy tập sau</option></select></label></div>`,
          actions: [{ label: 'Lưu', kind: 'primary', onClick: (close) => {
            const n = Number(m.el.querySelector('[data-part="n"]').value);
            const f = m.el.querySelector('[data-part="f"]').value;
            close();
            act('set_retry', { auto_retry: n, on_fail: f });
          } }, { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
        });
        return;
      }
      if (a === 'fix') {                               // agree to the recommended fix (one, or all when data-id is empty)
        act('fix_advice', { advice: b.dataset.id ? [b.dataset.id] : [], advice_rev: detail.advice_rev });
        return;
      }
      if (a === 'engine') {                            // provider down (503) / weak model: change it, plan again if no episode is made
        const st = detail.series.settings;
        try { form.engines = form.engines || await ctx.api.engines(); setCatalog(form.engines); } catch (err) { ctx.toast(err.message, { type: 'error' }); return; }
        const cat = form.engines;
        const canPlan = modeSwitchable(detail.series, (detail.tasks || []).length > 0);
        const m = openModal({
          title: 'Engine & model của series', size: 'md',
          body: html`<div data-fallback-scope class="space-y-3 px-1 text-sm">
            <p class="text-gray-500">Dùng cho lập kế hoạch và các tập chưa làm. Tập đã tạo nhưng chưa chạy / đang lỗi cũng đổi theo (bấm <b>Chạy tiếp</b> ở job đó); tập đang chạy hoặc đã xong giữ model cũ.</p>
            ${EngineFields(cat, { prefix: 'se_', value: { engine: st.engine, model: st.model, claude_model: st.claude_model },
              inherit: { engine: cat.default?.engine, model: cat.default?.creative?.model || cat.default?.local_model } })}
            ${ChatWarning((st.engine || cat.default?.engine) === 'chat')}
            ${FallbackBox(usesFallbacks(st.engine, cat.default?.engine), html`<div class="space-y-1"><b class="text-sm text-gray-800 dark:text-gray-200">Model dự phòng</b>
              <p class="text-xs text-gray-500">Model chính lỗi 503 / quá tải / hết quota → tự chuyển sang dự phòng 1, rồi 2 (chỉ Local-AI). ${(st.fallback_models || []).length ? ''
                : 'Đề xuất sẵn: 1 model mạnh khác cùng tài khoản + 1 model mạnh ở nhà cung cấp khác — đổi nếu muốn.'}</p>
              ${FallbackFields(cat, { prefix: 'se_', value: (st.fallback_models || []).length ? st.fallback_models : suggestFallbacks(cat, st.model),
                inherit: cat.default?.creative?.fallback_models || [] })}</div>`)}
            ${canPlan ? html`<label class="flex items-start gap-2"><input type="checkbox" data-part="replan" ${['plan_failed', 'draft'].includes(detail.series.state) ? 'checked' : ''} class="mt-1">
              <span>Lập lại kế hoạch ngay bằng model mới</span></label>` : ''}</div>`,
          actions: [{ label: 'Lưu', kind: 'primary', onClick: (close) => {
            const v = (k) => m.el.querySelector(`[name="se_${k}"]`)?.value || null;
            const replan = !!m.el.querySelector('[data-part="replan"]')?.checked;
            close();
            act('set_engine', { engine: v('engine'), model: v('model'), claude_model: v('claude_model'), replan,
              fallback_models: readFallbacks((k) => m.el.querySelector(`[name="${k}"]`)?.value, 'se_') });
          } }, { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
        });
        m.el.addEventListener('change', (ev) => {          // same chat warning as the create form
          if (ev.target.name !== 'se_engine') return;
          const w = m.el.querySelector('[data-series-chat-warn]');
          if (w) w.hidden = (ev.target.value || cat.default?.engine) !== 'chat';
        });
        return;
      }
      if (a === 'channel') {                           // CHANNEL-PLAN P1: episodes not made yet follow the new channel
        const data = await ctx.api.channels().catch(() => null);
        const m = openModal({
          title: 'Kênh của series', size: 'sm',
          body: html`<div class="space-y-2 px-1"><p class="text-sm text-gray-500">Các tập chưa làm dùng kênh mới (khán giả, giọng điệu, từ cấm, look, hashtag). Tập đã có video: series đã có kênh thì giữ kênh cũ; chưa có kênh thì từ nay thuộc kênh mới (nhãn, bài học, tài khoản đăng).</p>
            ${ChannelField(data, detail.series.settings.channel || '', 'Kênh')}</div>`,
          actions: [{ label: 'Lưu', kind: 'primary', onClick: (close) => {
            const v = m.el.querySelector('select[name="channel"]').value;
            close();
            act('set_channel', { channel: v || null });
          } }, { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
        });
        return;
      }
      if (a === 'music') {
        const st = detail.series.settings;
        if (!form.tracks.length) form.tracks = await ctx.api.music().catch(() => []);
        const cur = st.music === 'ai' || st.music === 'library' ? st.music : st.music ? `track:${st.music}` : '';
        const opt = (v, label) => html`<option value="${v}" ${cur === v ? 'selected' : ''}>${label}</option>`;
        const m = openModal({
          title: 'Nhạc nền của series', size: 'sm',
          body: html`<div class="space-y-2 px-1"><p class="text-sm text-gray-500">Áp dụng cho các tập chưa làm; tập đang làm giữ nhạc đã chọn.</p>
            <select data-part="music" class="w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800">
              ${opt('', 'Theo config')}${opt('ai', 'AI tạo (ACE-Step)')}${opt('library', 'Thư viện — mỗi tập tự chọn bài và đoạn cắt')}
              ${form.tracks.map((t) => opt(`track:${t.name}`, `Thư viện: ${t.name} (cho mọi tập)`))}</select>
            ${form.tracks.length ? '' : html`<p class="text-xs text-amber-600">Thư viện nhạc trống — chọn “Thư viện” thì tập sẽ dùng AI.</p>`}</div>`,
          actions: [{ label: 'Lưu', kind: 'primary', onClick: (close) => {
            const v = m.el.querySelector('[data-part="music"]').value;
            close();
            act('set_music', v.startsWith('track:') ? { music_track: v.slice(6) } : { music: v });
          } }, { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
        });
        return;
      }
      if (a === 'budget') {
        const m = openModal({
          title: 'Giới hạn token của series', size: 'sm',
          body: html`<div class="space-y-2 px-1"><p class="text-sm text-gray-500">Gồm lần lập kế hoạch + mọi tập. Trống = không giới hạn. Hết → series tạm dừng trước tập kế tiếp.</p>
            <input data-part="max" type="number" min="1000" step="1000" value="${detail.budget?.max_tokens || ''}" class="w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800"></div>`,
          actions: [{ label: 'Lưu', kind: 'primary', onClick: (close) => { const v = Number(m.el.querySelector('[data-part="max"]').value) || null; close(); act('set_budget', { max_tokens: v }); } },
            { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
        });
        return;
      }
      if (a === 'copy-captions') {
        try {
          const r = await ctx.api.seriesCaptions(sid);
          await navigator.clipboard.writeText(r.text);
          ctx.toast(`Đã sao chép caption ${r.episodes} tập (theo thứ tự đăng).`, { type: 'success' });
        } catch (err) { ctx.toast(`Không sao chép được: ${err.message}`, { type: 'error' }); }
        return;
      }
      if (a === 'skip') {
        if (await confirmDialog({ title: 'Bỏ qua tập này?', text: 'Series chạy tiếp tập sau. Tập đang làm dở thì job của nó bị huỷ; tập lỗi thì job vẫn giữ (làm lại sau được).', confirmLabel: 'Bỏ qua' })) act('skip');
        return;
      }
      if (a === 'log') { openTaskLog(Number(b.dataset.task), { api: ctx.api, toast: ctx.toast, onDone: loadDetail }); return; }
      if (a === 'cancel') {
        if (await confirmDialog({ title: `Huỷ series ${sid}?`, text: 'Kế hoạch được giữ để xem lại, nhưng series không chạy nữa.', confirmLabel: 'Huỷ series', danger: true })) act('cancel');
        return;
      }
      if (a === 'replan') {
        const m = openModal({
          title: 'Lập lại kế hoạch', size: 'md',
          body: html`<div class="space-y-2 px-1"><p class="text-sm text-gray-500">Model lập lại ${detail.series.settings?.mode === 'story' ? 'bối cảnh truyện' : 'research chung'} + danh sách tập. Góp ý (tuỳ chọn):</p>
            <textarea data-part="fb" rows="4" maxlength="2000" class="w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800" placeholder="vd: thêm 1 tập về cà phê, tập 1 nhẹ nhàng hơn"></textarea></div>`,
          actions: [{ label: 'Lập lại', kind: 'primary', onClick: (close) => { const fb = m.el.querySelector('[data-part="fb"]').value; close(); act('replan', { feedback: fb }); } },
            { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
        });
        return;
      }
      if (a === 'mode') {                              // facts ⇄ story: the plan is replaced (kept in versions/), settings stay
        const to = b.dataset.mode;
        const from = detail.series.settings?.mode === 'story' ? 'story' : 'facts';
        const m = openModal({
          title: `Đổi sang series ${MODE_LABEL[to]}?`, size: 'md',
          body: html`<div class="space-y-2 px-1 text-sm">
            <p>Series ${sid} đang là <b>${MODE_LABEL[from]}</b>. Kế hoạch hiện tại (${from === 'story' ? 'bối cảnh truyện + diễn biến' : 'research chung + fact'}) sẽ được
              <b>thay hoàn toàn</b> — bản cũ cất ở <code>versions/</code>, không mất. Model lập kế hoạch ${to === 'story' ? 'truyện: nhân vật, bối cảnh, diễn biến từng tập' : 'kiến thức: research chung + câu hỏi từng tập'}.</p>
            <p class="text-gray-500">Giữ nguyên: số tập, độ dài, giọng, nhạc, engine & model, tự duyệt, ngân sách.</p>
            <textarea data-part="fb" rows="3" maxlength="2000" class="w-full px-3 py-2 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800" placeholder="Góp ý (tuỳ chọn), vd: tiểu thư lanh lợi, kết có hậu, hài nhẹ"></textarea></div>`,
          actions: [{ label: 'Đổi & lập kế hoạch', kind: 'primary', onClick: (close) => { const fb = m.el.querySelector('[data-part="fb"]').value; close(); act('set_mode', { mode: to, feedback: fb }); } },
            { label: 'Thôi', kind: 'ghost', onClick: (close) => close() }],
        });
      }
    }),
    // ---- series tự đăng (PB8)
    on(el, 'click', '[data-action="sp-form"]', () => { pubForm = !pubForm; paintPub(); }),
    on(el, 'click', '[data-action="sp-start-clear"]', () => { pubStart = ''; paintPub(); }),
    ...scheduleEvents(el, () => ({ at: pubStart }), (at) => {
      pubStart = at;
      const b = el.querySelector('[data-part="sp-start"]');
      if (b) setHTML(b, SchedulePicker({ scheduling: true, at: pubStart, radios: false }));
    }, ctx.toast),
    on(el, 'submit', 'form[data-action="sp-save"]', async (e, f) => {
      e.preventDefault();
      const body = readSettings(f, pubStart);
      if (!body.confirmed) { ctx.toast('Tick ô cho phép tự đăng (đã đọc checklist) trước khi bật.', { type: 'warn', ms: 6000 }); return; }
      try {
        pub = await ctx.api.setSeriesPublish(sid, { auto: true, ...body });
        pubForm = false;
        ctx.toast('Đã bật tự đăng — studio lên lịch từng tập khi tới lượt.', { type: 'success' });
        paintPub();
        loadPub();
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
    }),
    on(el, 'click', '[data-action="sp-off"]', async () => {
      if (!(await confirmDialog({ title: 'Tắt tự đăng?', confirmLabel: 'Tắt',
        text: 'Studio không lên lịch thêm tập nào. Các tập đã hẹn giờ vẫn giữ lịch (huỷ bằng "Huỷ các lịch chưa phát").' }))) return;
      try { pub = await ctx.api.setSeriesPublish(sid, { auto: false, ...pub.settings }); pubForm = false; paintPub(); }
      catch (err) { ctx.toast(err.message, { type: 'error' }); }
    }),
    on(el, 'click', '[data-action="sp-act"]', async (e, b) => {
      const a = b.dataset.act;
      const n = b.dataset.n ? Number(b.dataset.n) : null;
      if (a === 'cancel' && !(await confirmDialog({ title: 'Huỷ các lịch chưa phát?', confirmLabel: 'Huỷ lịch', danger: true,
        text: 'YouTube: bỏ giờ hẹn (video ở lại riêng tư) · Facebook: xoá Reel hẹn giờ · TikTok: rút khỏi hàng chờ. Bài đã đăng giữ nguyên. Tự đăng sẽ tắt.' }))) return;
      if (a === 'skip' && !(await confirmDialog({ title: `Bỏ qua tập ${n}?`, confirmLabel: 'Bỏ qua',
        text: 'Tập này không được đăng tự động nữa; các tập sau tiếp tục theo lịch.' }))) return;
      pubAct(a, n);
    }),
  ];

  if (sid) {
    loadDetail();
    loadPub();
  } else {
    renderList();
    loadList();
    ctx.api.characters().then((x) => { form.characters = x; keepValues(); if (!busy) renderList(); }).catch(() => {});
    ctx.api.channels().then((x) => {                  // #/series?channel=<id>: "Tạo series cho kênh này" from the channel page
      form.channels = x;
      keepValues();
      if (!values.channel && ctx.query.channel && channelOf(x, ctx.query.channel)) values.channel = ctx.query.channel;
      prefill();
      if (!busy) renderList();
    }).catch(() => {});
    ctx.api.music().then((x) => { form.tracks = x; keepValues(); prefill(); if (!busy) renderList(); }).catch(() => {});
    ctx.api.voices().then((v) => { form.voices = voicesOf(v); form.tts = v.tts || null; keepValues(); if (!busy) renderList(); }).catch(() => {});
    ctx.api.engines().then((e) => { form.engines = e; setCatalog(e); keepValues(); if (!busy) renderList(); }).catch(() => {});
  }
  const unreg = ctx.registerRefresh?.(() => (sid ? loadDetail() : loadList()));
  return () => { clearTimeout(timer); clearTimeout(pubTimer); offs.forEach((f) => f()); unreg?.(); };
}

// "Tạo video": CreateVideoForm → POST /api/jobs → open the new job (#/videos/<id>).
// Kênh first (docs/CHANNEL-PLAN.md P1): picking it pre-fills audience / length / character / voice / music / tự duyệt from
// its defaults, except fields the person changed by hand. #/create?channel=<id> opens with that channel picked.

import { html } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { getState, subscribe } from '../store.js';
import { musicFileUrl } from '../api.js';
import { setCatalog } from '../components/EnginePicker.js';
import { CreateVideoForm, ModeInfo, readForm } from '../components/forms/CreateVideoForm.js';
import { applyPrefill, channelOf, channelPrefill } from '../components/channel/ChannelForm.js';
import { voicesOf } from '../components/VoiceSelect.js';

export function mount(el, ctx) {
  let characters = [];
  let channels = null;                             // GET /api/channels (hồ sơ kênh)
  let tracks = [];
  let engines = null;
  let voices = [];                                 // TTS voices (Kho giọng) + the config voice
  let tts = null;
  let musicMode;                                   // the radio the user picked (undefined = default: a track if any)
  let busy = false;
  let values = {};
  const touched = new Set();                       // fields changed by hand: a channel's pre-fill leaves them alone
  const PREFILL = ['audience', 'duration', 'character', 'music', 'music_track', 'auto_approve'];

  let filled = new Set();                          // keys the last channel filled in (another channel: back to blank)

  function prefill() {                             // the picked channel ('' = the default one) → the form's values
    const pf = channelPrefill(channelOf(channels, values.channel));
    const { music, ...rest } = pf;
    for (const k of filled) if (!(k in pf) && !touched.has(k)) delete values[k];
    if (filled.has('music') && !music && !touched.has('music')) musicMode = undefined;
    values = applyPrefill(values, rest, touched);
    if (music && !touched.has('music')) musicMode = music === 'library' ? '' : music;   // 'library' for 1 video = ask at the step
    filled = new Set(Object.keys(pf));
  }
  const refresh = () => { if (busy) return; const f = el.querySelector('form'); if (f) values = readForm(f); prefill(); render(); };

  function render() {
    setHTML(el, html`
      <div class="p-4 lg:p-6 max-w-2xl mx-auto space-y-5">
        <div>
          <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">Tạo video mới</h2>
          <p class="text-sm text-gray-500">Giống nhắn LINE <code class="text-xs">video &lt;chủ đề&gt; | &lt;đối tượng&gt; | &lt;giây&gt;</code>: runner làm research → 3 góc video để bạn chọn → kịch bản → cảnh → ảnh, nhạc → render.</p>
        </div>
        <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5">
          ${CreateVideoForm({ characters, channels, tracks, engines, voices, tts, status: getState().status, busy, values: { ...values, music_mode: musicMode } })}
        </div>
      </div>`);
  }

  const keep = (r) => { if (!busy) { const f = el.querySelector('form'); if (f) values = readForm(f); r(); } };   // keep what was typed
  const offInput = on(el, 'input', '[data-action="create"]', (e) => { if (PREFILL.includes(e.target.name)) touched.add(e.target.name); });
  const offChange = on(el, 'change', '[data-action="create"]', (e, form) => {   // track list shown only for "thư viện"
    if (PREFILL.includes(e.target.name)) touched.add(e.target.name);
    if (e.target.name === 'channel') { values = readForm(form); prefill(); render(); return; }
    if (e.target.name === 'music') musicMode = e.target.value;
    if (e.target.name === 'music') form.querySelector('[data-part="track"]')?.classList.toggle('hidden', e.target.value !== 'track');
    if (e.target.name === 'music_track') form.querySelector('[data-part="track-preview"]').src = musicFileUrl(e.target.value);
    if (e.target.name === 'character') keep(render);            // the voice list says "giọng của nhân vật …"
  });
  const off = on(el, 'submit', '[data-action="create"]', async (e, form) => {
    e.preventDefault();
    if (busy) return;
    values = readForm(form);
    if (values.topic.length < 3) { ctx.toast('Chủ đề cần ít nhất 3 ký tự.', { type: 'warn' }); return; }
    busy = true;
    render();
    try {
      const r = await ctx.api.createJob(values);
      ctx.toast([r.reply, ...r.notes].join('\n'), { type: 'success', ms: 7000 });
      ctx.navigate(`/videos/${r.job}`);
    } catch (err) {
      busy = false;
      render();
      ctx.toast(err.message, { type: 'error', ms: 8000 });
    }
  });

  render();
  const unsub = subscribe((s) => {
    const box = el.querySelector('[data-part="mode-info"]');
    if (box) setHTML(box, ModeInfo(s.status));
  });
  ctx.api.characters().then((list) => { characters = list; keep(render); }).catch(() => {});
  ctx.api.channels().then((d) => {
    channels = d;
    const f = el.querySelector('form');
    if (f && !busy) values = readForm(f);
    if (!values.channel && ctx.query.channel && channelOf(d, ctx.query.channel)) values.channel = ctx.query.channel;
    prefill();
    if (!busy) render();
  }).catch(() => {});
  ctx.api.music().then((list) => { tracks = list; refresh(); }).catch(() => {});   // the channel's track needs the list
  ctx.api.engines().then((e) => { engines = e; setCatalog(e); keep(render); }).catch(() => {});
  ctx.api.voices().then((v) => { voices = voicesOf(v); tts = v.tts || null; keep(render); }).catch(() => {});
  return () => { off(); offInput(); offChange(); unsub(); };
}

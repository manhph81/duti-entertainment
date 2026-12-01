// Karaoke page of a song (#/beat/<id>/sing, docs/KARAOKE-PLAN.md): the karaoke video (or the beat) plays while the
// browser records your voice; the recording goes to PUT /api/beat/<id>/takes, the task beat_score compares it with
// the original voice (pitch / rhythm / completeness) and the result shows here: score, pitch chart, worst parts.
// The mic works only on a secure page (127.0.0.1 or https): on http://<LAN IP> a file upload replaces it.
// While singing you hear yourself in the headphones (live monitor + karaoke echo, sliders saved per browser).

import { html } from '../../util/html.js';
import { on, setHTML } from '../../util/dom.js';
import { duration, timeAgo } from '../../util/format.js';
import { beat, beatFileUrl, beatLyricsUrl, beatTakeUrl } from '../../api.js';
import { EmptyState, Spinner } from '../EmptyState.js';
import { confirmDialog } from '../ConfirmDialog.js';
import { TaskButton } from '../TaskButton.js';
import { LyricsBar, mountOverlay, openEditor, openTapSync, plainLines } from './Lyrics.js';
import { openScoreModal } from './ScoreModal.js';
import { openModal } from '../Modal.js';

const btn = 'inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40';
const big = 'inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold text-white disabled:opacity-40';
const MIMES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus', 'audio/ogg'];
const POLL_MS = 2000;

export const canRecord = (w = globalThis) => !!(w.isSecureContext && w.navigator?.mediaDevices?.getUserMedia && w.MediaRecorder);

export function extOf(mime) {
  const m = String(mime || '');
  return m.includes('mp4') ? 'mp4' : m.includes('ogg') ? 'ogg' : 'webm';
}

export function scoreClass(n) {
  return n >= 80 ? 'text-emerald-600 dark:text-emerald-400' : n >= 60 ? 'text-amber-600 dark:text-amber-400' : 'text-red-600 dark:text-red-400';
}

// SVG paths of the two pitch lines (MIDI notes, null = silence → the line breaks)
export function chartPaths(chart, w = 1000, h = 160) {
  const all = [...(chart?.ref || []), ...(chart?.take || [])].filter((v) => v !== null && v !== undefined);
  if (!all.length) return null;
  const lo = Math.floor(Math.min(...all)) - 2;
  const hi = Math.ceil(Math.max(...all)) + 2;
  const n = Math.max(chart.ref.length, chart.take.length);
  const x = (i) => (n > 1 ? (i * w) / (n - 1) : 0).toFixed(1);
  const y = (v) => (h - ((v - lo) / (hi - lo)) * h).toFixed(1);
  const path = (pts) => {
    let d = '';
    let pen = false;
    pts.forEach((v, i) => {
      if (v === null || v === undefined) { pen = false; return; }
      d += `${pen ? 'L' : 'M'}${x(i)} ${y(v)}`;
      pen = true;
    });
    return d;
  };
  return { ref: path(chart.ref), take: path(chart.take), lo, hi };
}

export function PitchChart(chart) {
  const p = chartPaths(chart);
  if (!p) return '';
  const secs = (Math.max(chart.ref.length, chart.take.length) * chart.step_s) || 0;
  return html`
    <figure class="space-y-1">
      <svg viewBox="0 0 1000 160" preserveAspectRatio="none" class="w-full h-32 rounded-lg bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800" role="img" aria-label="Cao độ: giọng gốc và giọng bạn">
        <path d="${p.ref}" fill="none" stroke="#9ca3af" stroke-width="3" vector-effect="non-scaling-stroke" stroke-linecap="round"></path>
        <path d="${p.take}" fill="none" stroke="#6366f1" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linecap="round"></path>
      </svg>
      <figcaption class="flex flex-wrap justify-between gap-2 text-[11px] text-gray-500">
        <span><span class="inline-block w-3 h-0.5 align-middle bg-gray-400"></span> giọng gốc · <span class="inline-block w-3 h-0.5 align-middle bg-indigo-500"></span> giọng bạn (đã dời quãng tám cho dễ so)</span>
        <span>${duration(chart.from_s)} → ${duration(chart.from_s + secs)}</span>
      </figcaption>
    </figure>`;
}

function Part(label, value, hint = '') {
  return html`<div class="rounded-lg border border-gray-200 dark:border-gray-800 px-3 py-2 min-w-[6rem]" title="${hint}">
    <div class="text-[11px] text-gray-500">${label}</div>
    <div class="text-lg font-semibold ${value === null ? 'text-gray-400' : scoreClass(value)}">${value === null ? '—' : value}</div></div>`;
}

// second of the mix (your voice + beat, lined up) where a moment of the song is
export function mixTime(t, songS) {
  const t0 = t.start_s + (t.score?.offset_ms || 0) / 1000;
  return Math.max(0, songS - Math.max(0, t0));
}

export function TakeCard(t, id) {
  const s = t.score;
  const v = t.scored_at || t.created_at;
  return html`
    <li class="py-4 space-y-3" data-take-n="${t.n}">
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div class="text-sm">
          <span class="font-medium text-gray-900 dark:text-gray-100">Lần #${t.n} · 🎤 ${t.singer || 'Khách'}</span>
          <button data-take="rename" class="text-xs text-gray-400 hover:text-indigo-500" title="Đổi tên người hát"><i data-lucide="pencil" class="w-3 h-3 inline"></i></button>
          <span class="text-xs text-gray-500"> · ${timeAgo(Date.parse(t.created_at) / 1000) || t.created_at} · từ ${duration(t.start_s)} · dài ${duration(t.duration_s)}</span>
        </div>
        <div class="flex gap-1.5">
          ${s && !t.scoring ? html`<button data-take="score" class="${btn}" title="Chấm lại (vd sau khi đổi ô Chấm cao độ)"><i data-lucide="rotate-ccw" class="w-3.5 h-3.5"></i>Chấm lại</button>` : ''}
          <a href="${beatTakeUrl(id, t.n, t.has_mix ? 'mix' : 'take', { v, dl: true })}" class="${btn}"><i data-lucide="file-down" class="w-3.5 h-3.5"></i>Tải</a>
          <button data-take="delete" class="${btn} text-red-600 dark:text-red-300" ${t.scoring ? 'disabled' : ''} title="Chuyển vào projects/_trash"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>
        </div>
      </div>
      ${t.scoring ? html`<p class="text-sm text-amber-600 dark:text-amber-400">⏳ Đang chấm điểm… (khoảng 30 giây – 1 phút)</p>`
        : s ? html`
          <div class="flex flex-wrap items-end gap-3">
            <div class="pr-2"><div class="text-4xl font-bold leading-none ${scoreClass(s.total)}">${s.total}</div><div class="text-[11px] text-gray-500">điểm / 100</div></div>
            ${Part('Cao độ', s.pitch, s.pitched ? 'Hát đúng tông so với giọng gốc' : 'Bài rap / nói: không chấm cao độ')}
            ${Part('Nhịp', s.rhythm, 'Vào câu, dứt câu đúng lúc')}
            ${Part('Đủ bài', s.completeness, 'Phần giọng gốc có hát mà bạn cũng hát')}
          </div>
          <p class="text-sm text-gray-600 dark:text-gray-300">${s.comment}${s.offset_ms ? html` <span class="text-xs text-gray-500">· đã bù độ trễ micro ${Math.abs(s.offset_ms)} ms</span>` : ''}</p>
          ${s.worst?.length ? html`<div class="flex flex-wrap items-center gap-1.5 text-xs"><span class="text-gray-500">Cần luyện:</span>
            ${s.worst.map((w) => html`<button data-take="seek" data-at="${mixTime(t, w.from_s).toFixed(1)}" class="${btn}">▶ ${duration(w.from_s)}–${duration(w.to_s)} · ${w.text}</button>`)}</div>` : ''}
          ${PitchChart(s.chart)}`
        : html`<p class="text-sm text-gray-500">Chưa chấm. <button data-take="score" class="${btn}">Chấm điểm</button></p>`}
      <audio data-part="play" src="${beatTakeUrl(id, t.n, t.has_mix ? 'mix' : 'take', { v })}" controls preload="none" class="w-full h-9"></audio>
      ${t.has_mix ? html`<p class="text-[11px] text-gray-500">Nghe lại: giọng bạn + beat, đã khớp nhịp.</p>` : ''}
    </li>`;
}

export function TakeList(takes, id) {
  return takes.length ? html`<ul class="divide-y divide-gray-100 dark:divide-gray-800 -my-2">${takes.map((t) => TakeCard(t, id))}</ul>`
    : EmptyState({ icon: 'mic', title: 'Chưa hát lần nào', text: 'Đeo tai nghe, bấm Bắt đầu hát.' });
}

// Live monitor (hear yourself in the headphones while singing, like a karaoke machine): mic → voice gain → speakers,
// plus a karaoke echo. Only what you HEAR — the recording sent for scoring stays the dry mic.
// voice = your level in the headphones ON TOP of the automatic level (auto: a quiet mic — measured −42 dB on the first
// takes, AGC off for the scoring — is raised towards TARGET, up to +22 dB); music a bit lower so the voice sits on top.
export const MIX_DEFAULT = { monitor: true, auto: true, voice: 1.5, echo: 0.2, music: 0.7 };
const MIX_KEY = 'studio_karaoke_mix2';                 // new key: the old one held a voice level made for no auto level
const TARGET_RMS = 0.1;                                // ≈ −20 dBFS
const MAX_BOOST = 12;                                  // +21.6 dB
const NOISE_RMS = 0.002;                               // below: silence / room noise, not a voice

export const dbfs = (x) => (x > 0 ? 20 * Math.log10(x) : -Infinity);

// the voice level from recent loudness readings: the loud 80 % point of what is above the room noise (null: silence)
export function levelOf(values) {
  const v = values.filter((x) => x > NOISE_RMS).sort((a, b) => a - b);
  return v.length ? v[Math.min(v.length - 1, Math.floor(v.length * 0.8))] : null;
}

// automatic boost for that level: never lowers, at most MAX_BOOST
export function autoGain(level) {
  return level ? Math.min(MAX_BOOST, Math.max(1, TARGET_RMS / level)) : 1;
}

export function micText(level, boost) {
  if (!level) return 'micro: chưa nghe thấy giọng';
  const db = Math.round(dbfs(level));
  const up = Math.round(dbfs(boost));
  return level * MAX_BOOST < TARGET_RMS * 0.5
    ? `⚠ micro rất nhỏ (${db} dB) — tăng Mức micro trong Windows (Cài đặt → Âm thanh → Micro) hoặc để micro gần miệng`
    : `micro ${db} dB${up > 0 ? ` · tự tăng +${up} dB` : ''}`;
}
const ECHO_S = 0.12;
const ECHO_FEEDBACK = 0.35;

export function cleanMix(m = {}) {
  const num = (v, lo, hi, d) => (Number.isFinite(Number(v)) ? Math.min(hi, Math.max(lo, Number(v))) : d);
  return { monitor: m.monitor === undefined ? MIX_DEFAULT.monitor : !!m.monitor, auto: m.auto === undefined ? MIX_DEFAULT.auto : !!m.auto,
    voice: num(m.voice, 0, 3, MIX_DEFAULT.voice),
    echo: num(m.echo, 0, 0.6, MIX_DEFAULT.echo), music: num(m.music, 0, 1, MIX_DEFAULT.music) };
}

export function loadMix(storage = globalThis.localStorage) {
  try { return cleanMix(JSON.parse(storage?.getItem(MIX_KEY) || '{}')); } catch { return cleanMix(); }
}

function saveMix(m) {
  try { globalThis.localStorage?.setItem(MIX_KEY, JSON.stringify(m)); } catch { /* private window: keep in memory */ }
}

// gains of the monitor graph for these settings
export function monitorGains(m) {
  const c = cleanMix(m);
  return { dry: c.monitor ? c.voice : 0, wet: c.monitor ? c.voice * c.echo : 0 };
}

export function Mixer(m, mic = true) {
  const c = cleanMix(m);
  const slider = (key, label, max, hint) => html`<label class="flex items-center gap-2" title="${hint}"><span class="w-10 shrink-0 text-gray-500">${label}</span>
    <input type="range" data-mix="${key}" min="0" max="${max}" step="0.05" value="${c[key]}" class="flex-1 accent-indigo-600"></label>`;
  return html`
    <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2 text-xs">
      <div class="flex flex-wrap items-center gap-3">
        ${mic ? html`<label class="inline-flex items-center gap-1.5 font-medium text-gray-700 dark:text-gray-200" title="Nghe giọng mình trong tai nghe lúc hát (như dàn karaoke). Chỉ khi đeo tai nghe: loa ngoài sẽ hú.">
          <input type="checkbox" data-mix="monitor" ${c.monitor ? 'checked' : ''}>🎧 Nghe giọng mình</label>
          <button data-sing="test" class="${btn}" title="Bật micro để nghe và chỉnh giọng / vang trước khi hát (không thu)"><i data-lucide="headphones" class="w-3.5 h-3.5"></i><span>Thử micro</span></button>
          <label class="inline-flex items-center gap-1.5" title="Micro thu nhỏ: tự tăng giọng trong tai nghe tới mức vừa nghe (chỉ để nghe, bản chấm vẫn là tiếng gốc)">
            <input type="checkbox" data-mix="auto" ${c.auto ? 'checked' : ''}>Tự cân giọng</label>
          <span data-part="latency" class="text-gray-500"></span>
          <span data-part="mic-level" class="text-gray-500"></span>` : ''}
      </div>
      <div class="grid gap-2 sm:grid-cols-3">
        ${mic ? slider('voice', 'Giọng', 3, 'Độ to giọng bạn trong tai nghe (thêm vào mức tự cân)') : ''}
        ${mic ? slider('echo', 'Vang', 0.6, 'Tiếng vang kiểu karaoke (chỉ để nghe, không thu vào bản chấm)') : ''}
        ${slider('music', 'Nhạc', 1, 'Độ to của nhạc / video karaoke')}
      </div>
    </div>`;
}

export function latencyText(ms) {
  if (!Number.isFinite(ms) || ms <= 0) return '';
  return ms > 80 ? `⚠ nghe lại trễ ~${Math.round(ms)} ms — tai nghe Bluetooth trễ nhiều, nên dùng tai nghe có dây`
    : `nghe lại trễ ~${Math.round(ms)} ms`;
}

const SINGER_KEY = 'studio_karaoke_singer';
export function loadSinger(storage = globalThis.localStorage) {
  try { return String(storage?.getItem(SINGER_KEY) || '').slice(0, 40); } catch { return ''; }
}
function saveSinger(v) {
  try { globalThis.localStorage?.setItem(SINGER_KEY, String(v || '').slice(0, 40)); } catch { /* private window */ }
}

export function SingerBox(name = '') {
  return html`<label class="inline-flex items-center gap-1.5 text-sm" title="Tên người hát: ghi vào lịch sử và thống kê điểm theo người">
    <span class="text-gray-500">🎤 Người hát</span>
    <input data-sing="singer" name="singer" maxlength="40" value="${name}" placeholder="Nhập tên"
      class="w-40 px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-300 dark:border-gray-700 focus:outline-none focus:border-indigo-500"></label>`;
}

export function SingPage(it, { mic = true, mix = MIX_DEFAULT, singer = '' } = {}) {
  // the stage: karaoke video (or a black screen for a song without video) + the lyrics over it; fullscreen = the stage,
  // not the <video> (its own fullscreen would hide the lyrics)
  const youtube = it.source?.kind === 'youtube';
  const overlay = html`<div data-part="lyrics" class="pointer-events-none absolute inset-x-0 bottom-[8%] px-3 text-center text-white drop-shadow"></div>
    <button data-sing="fullscreen" class="absolute top-2 right-2 p-1.5 rounded-lg bg-black/50 text-white hover:bg-black/70" title="Toàn màn hình (cả lời)"><i data-lucide="maximize" class="w-4 h-4"></i></button>`;
  const media = it.has_karaoke
    ? html`<div data-part="stage" class="relative rounded-xl overflow-hidden bg-black">
        <video data-part="media" src="${beatFileUrl(it.id, 'karaoke', { v: it.result?.at || '' })}" controls playsinline preload="metadata"
          controlslist="nofullscreen" disablepictureinpicture class="w-full max-h-[70vh] mx-auto"></video>${overlay}</div>`
    : html`<div data-part="stage" class="relative rounded-xl overflow-hidden bg-gradient-to-b from-gray-900 to-black aspect-video">${overlay}</div>
        <audio data-part="media" src="${beatFileUrl(it.id, 'beat', { v: it.result?.at || '' })}" controls preload="metadata" class="w-full"></audio>
        ${youtube ? html`<div class="flex flex-wrap items-center gap-2 rounded-lg border border-amber-500/40 p-2 text-xs">
            <span>🎬 Chưa có video gốc: đang hát theo beat trên màn hình đen.</span>
            ${TaskButton({ kind: 'beat_fetch', params: { id: it.id, video: '1' }, label: 'Lấy video gốc', icon: 'film', style: 'primary',
              title: 'Tải video từ YouTube, ghép video karaoke (hình gốc + beat) và lấy lời' })}</div>`
          : html`<p class="text-xs text-gray-500">Bài tải file lên: không có video, lời chạy trên màn hình đen.</p>`}`;
  return html`
    <div class="p-4 lg:p-6 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div><a href="#/beat" class="text-xs text-gray-500 hover:text-indigo-500">← Tách beat</a>
          <h2 class="text-lg font-semibold text-gray-900 dark:text-gray-100">🎤 ${it.title}</h2></div>
        ${it.best_score !== null && it.best_score !== undefined ? html`<div class="text-sm text-gray-500">Cao nhất: <b class="${scoreClass(it.best_score)}">${it.best_score}</b></div>` : ''}
      </div>
      <section class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 space-y-3">
        ${media}
        <div data-part="lyrics-bar"></div>
        <p class="text-xs text-amber-600 dark:text-amber-400">🎧 Đeo tai nghe: loa ngoài lọt vào micro thì beat bị tính là giọng bạn. Muốn hát từ giữa bài: tua tới đó rồi bấm Bắt đầu.</p>
        <label class="inline-flex items-center gap-1.5 text-xs text-gray-600 dark:text-gray-300" title="Bỏ chọn cho bài rap / nói: chỉ chấm nhịp và đủ bài. Áp dụng cho lần chấm sau (bấm Chấm lại để chấm lại lần cũ).">
          <input type="checkbox" data-sing="pitch" ${it.karaoke?.pitch === false ? '' : 'checked'}>Chấm cao độ <span class="text-gray-500">(bỏ chọn cho bài rap / nói)</span></label>
        ${Mixer(mix, mic)}
        ${mic ? html`
          <div class="flex flex-wrap items-center gap-3">
            ${SingerBox(singer)}
            <button data-sing="start" class="${big} bg-red-600 hover:bg-red-500"><i data-lucide="mic" class="w-4 h-4"></i>Bắt đầu hát</button>
            <button data-sing="stop" class="${big} bg-indigo-600 hover:bg-indigo-500 hidden"><i data-lucide="square" class="w-4 h-4"></i>Dừng &amp; chấm điểm</button>
            <button data-sing="cancel" class="${btn} hidden">Huỷ lần này</button>
            <span data-part="timer" class="font-mono text-sm text-gray-500"></span>
            <div class="flex-1 min-w-[8rem] h-2 rounded bg-gray-200 dark:bg-gray-800 overflow-hidden"><div data-part="level" class="h-full bg-emerald-500 transition-[width] duration-75" style="width:0%"></div></div>
          </div>`
        : html`<div class="rounded-lg border border-amber-500/40 p-3 text-sm space-y-2">
            <p>Trình duyệt chỉ cho dùng micro trên trang an toàn: mở <code>http://127.0.0.1:8080/ui/</code> trên máy chạy studio, hoặc địa chỉ <b>https</b> của tunnel.
              Đang mở bằng IP LAN (http) thì ghi âm bằng app khác rồi tải lên:</p>
            <form data-sing-form="upload" class="flex flex-wrap items-end gap-2">
              <input type="file" name="file" accept="audio/*,.webm,.ogg,.m4a,.mp4,.mp3,.wav" required class="text-sm">
              ${SingerBox(singer)}
              <label class="text-xs text-gray-500">Bắt đầu từ giây <input name="start" type="number" min="0" step="0.1" value="0" class="w-20 px-2 py-1 rounded border border-gray-300 dark:border-gray-700 bg-transparent"></label>
              <button type="submit" class="${btn}"><i data-lucide="upload" class="w-3.5 h-3.5"></i>Tải lên &amp; chấm</button>
            </form></div>`}
      </section>
      <section class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
        <h3 class="px-4 py-2.5 border-b border-gray-200 dark:border-gray-800 text-xs font-semibold uppercase tracking-wide text-gray-500">Các lần hát</h3>
        <div class="px-4 py-2" data-part="takes">${Spinner()}</div>
      </section>
    </div>`;
}

export function mountSing(el, ctx, id) {
  let alive = true;
  let item = null;
  let takes = [];
  let rec = null;                        // {recorder, timer, startAt, t0, mime, chunks} while recording
  let mic = null;                        // {stream, audio, dry, wet, raf, testing} while the mic is open
  let mix = loadMix();
  let singer = loadSinger();
  let lyr = null;                        // GET /api/beat/<id>/lyrics: {lyrics, text, lrc, making}
  let offset = 0;                        // lyrics early / late (s), saved a moment after the slider stops
  let stopOverlay = null;
  let saveOffset = 0;
  const watching = new Map();            // task id → interval
  const offs = [];

  const q = (sel) => el.querySelector(sel);

  async function loadTakes() {
    try {
      const r = await beat.takes(id);
      const changed = item && (r.item.has_karaoke !== item.has_karaoke || r.item.has_video !== item.has_video);
      item = r.item;
      takes = r.takes;
      if (changed && !rec) { renderPage(); loadLyrics(); return; }      // the video just came: new stage
      const box = q('[data-part="takes"]');
      if (box) setHTML(box, TakeList(takes, id));
    } catch (e) {
      const box = q('[data-part="takes"]');
      if (box) setHTML(box, EmptyState({ icon: 'wifi-off', title: 'Không tải được các lần hát', text: e.message }));
    }
  }

  function watch(taskId, done = loadTakes, what = 'Chấm điểm') {
    const iv = setInterval(async () => {
      try {
        const t = (await ctx.api.task(taskId)).task;
        if (['queued', 'running'].includes(t.state)) return;
        clearInterval(iv);
        watching.delete(taskId);
        if (t.state !== 'done') ctx.toast(`${what} lỗi — xem Tác vụ nền (biểu tượng ở thanh trên) để biết lý do.`, { type: 'error', ms: 8000 });
        if (alive) done();
      } catch { /* keep polling */ }
    }, POLL_MS);
    watching.set(taskId, iv);
  }

  // ---- lyrics
  function renderBar() {
    const bar = q('[data-part="lyrics-bar"]');
    if (bar) setHTML(bar, LyricsBar(lyr?.lyrics, { youtube: item?.source?.kind === 'youtube', making: lyr?.making, offset, lrcUrl: beatLyricsUrl(id) }));
  }

  async function loadLyrics() {
    try {
      lyr = await beat.lyrics(id);
      offset = Number(lyr.lyrics?.offset_s || 0);
    } catch { lyr = null; }
    if (alive) renderBar();
  }

  async function saveText(value) {
    const v = String(value || '');
    try {
      if (/\[\d{1,3}:\d{2}/.test(v) && v.split('\n').filter((l) => /^\s*\[\d{1,3}:\d{2}/.test(l)).length >= 2) {
        await beat.saveLyrics(id, { lrc: v });
        ctx.toast('Đã lưu lời.', { type: 'success' });
      } else {
        await beat.saveLyrics(id, { text: v });
        if (item?.source?.kind === 'youtube' && v.trim()) {
          const task = await ctx.api.startTask('beat_lyrics', { id });
          ctx.toast('Đã lưu lời, đang canh theo phụ đề YouTube…', { type: 'success' });
          watch(task.id, loadLyrics, 'Lấy lời');
        } else if (v.trim()) {
          ctx.toast('Lời chưa có thời gian: canh lời bằng tay.', { type: 'info' });
          tapSync(plainLines(v));
        }
      }
      await loadLyrics();
      return true;
    } catch (err) {
      ctx.toast(err.message, { type: 'error', ms: 8000 });
      return false;
    }
  }

  function tapSync(lines) {
    const media = q('[data-part="media"]');
    const ls = lines?.length ? lines : (lyr?.lyrics?.lines || []).map((l) => l.text);
    if (!media || !ls.length) { ctx.toast('Dán lời vào Sửa lời trước (lời thường, mỗi câu một dòng).', { type: 'warn' }); return; }
    openTapSync({ media, lines: ls, onSave: async (lrc) => {
      if (!lrc.trim()) { ctx.toast('Chưa canh câu nào.', { type: 'warn' }); return false; }
      return saveText(lrc);
    } });
  }

  function renderPage() {
    stopOverlay?.();
    setHTML(el, SingPage(item, { mic: canRecord(), mix, singer }));
    applyMix();
    setHTML(q('[data-part="takes"]'), TakeList(takes, id));
    renderBar();
    const box = q('[data-part="lyrics"]');
    const media = q('[data-part="media"]');
    if (box && media) stopOverlay = mountOverlay(box, media, () => ({ lines: lyr?.lyrics?.lines || [], offset }));
  }

  // start scoring take n and show it happen (modal: steps → score counting up to /100)
  async function scoreWithModal(t) {
    const task = await ctx.api.startTask('beat_score', { id, take: String(t.n) });
    await loadTakes();
    openScoreModal({ ctx, id, n: t.n, taskId: task.id, singer: t.singer || singer || 'Khách', onDone: () => { if (alive) loadTakes(); },
      onAgain: canRecord() ? () => start() : null });
  }

  async function sendAndScore(file, startAt) {
    try {
      const t = await beat.uploadTake(id, file, startAt, singer);
      await scoreWithModal(t);
    } catch (e) {
      ctx.toast(e.message, { type: 'error', ms: 8000 });
      loadTakes();
    }
  }

  function setRecording(on) {
    q('[data-sing="start"]')?.classList.toggle('hidden', on);
    q('[data-sing="stop"]')?.classList.toggle('hidden', !on);
    q('[data-sing="cancel"]')?.classList.toggle('hidden', !on);
    const test = q('[data-sing="test"]');
    if (test) test.disabled = on;                          // no mic test while singing
    if (!on) {
      const lv = q('[data-part="level"]');
      if (lv) lv.style.width = '0%';
      const tm = q('[data-part="timer"]');
      if (tm) tm.textContent = '';
    }
  }

  function applyMix() {
    const media = q('[data-part="media"]');
    if (media) media.volume = mix.music;
    if (mic?.dry) {
      const g = monitorGains(mix);
      const t = mic.audio.currentTime;
      mic.dry.gain.setTargetAtTime(g.dry, t, 0.02);         // smooth: no click when a slider moves
      mic.wet.gain.setTargetAtTime(g.wet, t, 0.02);
    }
  }

  function setTesting(on) {
    const b = q('[data-sing="test"]');
    if (b) b.querySelector('span').textContent = on ? 'Tắt thử micro' : 'Thử micro';
  }

  // the mic, its level meter and the live monitor (mic → headphones, + echo). The recording uses the raw stream.
  async function openMic() {
    if (mic) return mic;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
    } catch (e) {
      ctx.toast(`Không mở được micro: ${e.message}`, { type: 'error', ms: 8000 });
      return null;
    }
    if (!alive) { stream.getTracks().forEach((t) => t.stop()); return null; }
    mic = { stream, testing: false };
    try {
      const audio = new AudioContext({ latencyHint: 'interactive' });
      await audio.resume?.();
      const src = audio.createMediaStreamSource(stream);
      const an = audio.createAnalyser();
      an.fftSize = 1024;
      src.connect(an);
      // mic → boost (auto level) → compressor (evens soft / loud) → dry + echo → limiter → headphones
      const boost = audio.createGain();
      const comp = audio.createDynamicsCompressor();
      comp.threshold.value = -26;
      comp.knee.value = 12;
      comp.ratio.value = 4;
      comp.attack.value = 0.003;
      comp.release.value = 0.2;
      const limit = audio.createDynamicsCompressor();     // never clips, whatever the sliders say
      limit.threshold.value = -3;
      limit.knee.value = 0;
      limit.ratio.value = 20;
      limit.attack.value = 0.001;
      limit.release.value = 0.1;
      const dry = audio.createGain();
      const wet = audio.createGain();
      const delay = audio.createDelay(1);
      const fb = audio.createGain();
      delay.delayTime.value = ECHO_S;
      fb.gain.value = ECHO_FEEDBACK;
      const g = monitorGains(mix);
      dry.gain.value = g.dry;
      wet.gain.value = g.wet;
      src.connect(boost).connect(comp);
      comp.connect(dry).connect(limit);
      comp.connect(delay);
      delay.connect(fb).connect(delay);
      delay.connect(wet).connect(limit);
      limit.connect(audio.destination);
      Object.assign(mic, { audio, dry, wet, boost, recent: [] });
      // auto level: every 200 ms, from the last ~4 s of the raw mic
      const raw = new Float32Array(an.fftSize);
      mic.auto = setInterval(() => {
        if (!mic) return;
        an.getFloatTimeDomainData(raw);
        let e = 0;
        for (const x of raw) e += x * x;
        mic.recent.push(Math.sqrt(e / raw.length));
        if (mic.recent.length > 20) mic.recent.shift();
        const level = levelOf(mic.recent);
        const b = mix.auto ? autoGain(level) : 1;
        if (level || !mix.auto) mic.boost.gain.setTargetAtTime(b, audio.currentTime, 0.5);   // auto off: back to ×1
        const ml = q('[data-part="mic-level"]');
        if (ml) ml.textContent = micText(level, mix.auto ? b : 1);
      }, 200);
      const lat = q('[data-part="latency"]');
      if (lat) lat.textContent = latencyText(((audio.baseLatency || 0) + (audio.outputLatency || 0)) * 1000);
      const buf = new Float32Array(an.fftSize);
      const draw = () => {
        if (!mic) return;
        an.getFloatTimeDomainData(buf);
        let s = 0;
        for (const x of buf) s += x * x;
        const lv = q('[data-part="level"]');
        // the meter shows what you hear (raw level × boost), on a dB scale: −60 dB → 0 %, 0 dB → 100 %
        const heard = Math.sqrt(s / buf.length) * (mic.boost ? mic.boost.gain.value : 1);
        if (lv) lv.style.width = `${Math.max(0, Math.min(100, (dbfs(heard) + 60) / 60 * 100)).toFixed(0)}%`;
        mic.raf = requestAnimationFrame(draw);
      };
      mic.raf = requestAnimationFrame(draw);
    } catch { /* no Web Audio: recording still works, without monitor / meter */ }
    return mic;
  }

  function closeMic() {
    if (!mic) return;
    cancelAnimationFrame(mic.raf);
    clearInterval(mic.auto);
    mic.stream.getTracks().forEach((t) => t.stop());
    mic.audio?.close().catch(() => {});
    mic = null;
    setTesting(false);
    const lv = q('[data-part="level"]');
    if (lv) lv.style.width = '0%';
  }

  async function toggleTest() {
    if (rec) return;                                       // while singing the monitor is on anyway
    if (mic?.testing) { closeMic(); return; }
    const m = await openMic();
    if (!m) return;
    m.testing = true;
    setTesting(true);
  }

  function releaseMic() {
    if (!rec) return;
    clearInterval(rec.timer);
    rec = null;
    setRecording(false);
    closeMic();                                            // done singing: the mic is off (start() ended the test)
  }

  async function start() {
    const media = q('[data-part="media"]');
    if (!media || rec) return;
    const m = await openMic();
    if (!m || !alive) return;
    m.testing = false;                                     // singing ends "Thử micro": the mic closes when you stop
    setTesting(false);
    const mime = MIMES.find((x) => MediaRecorder.isTypeSupported?.(x)) || '';
    const recorder = new MediaRecorder(m.stream, mime ? { mimeType: mime } : undefined);
    const chunks = [];
    recorder.ondataavailable = (e) => { if (e.data?.size) chunks.push(e.data); };
    if (media.ended) media.currentTime = 0;
    rec = { recorder, chunks, mime: recorder.mimeType || mime, startAt: media.currentTime, t0: performance.now() };
    rec.timer = setInterval(() => {
      const tm = q('[data-part="timer"]');
      if (tm && rec) tm.textContent = `● ${duration((performance.now() - rec.t0) / 1000)}`;
    }, 250);
    recorder.start(1000);
    setRecording(true);
    media.onended = () => stop(true);
    try { await media.play(); } catch { /* the user can press play */ }
  }

  function stop(send) {
    if (!rec) return;
    const r = rec;
    const media = q('[data-part="media"]');
    media?.pause();
    if (media) media.onended = null;
    r.recorder.onstop = () => {
      const blob = new Blob(r.chunks, { type: r.mime || 'audio/webm' });
      if (send && alive) {
        if ((performance.now() - r.t0) / 1000 < 2) { ctx.toast('Hát ít nhất 2 giây rồi mới dừng.', { type: 'warn' }); return; }
        sendAndScore(new File([blob], `take.${extOf(r.mime)}`, { type: blob.type }), r.startAt);
      }
    };
    try { r.recorder.stop(); } catch { /* already stopped */ }
    releaseMic();
  }

  offs.push(on(el, 'change', '[data-sing="pitch"]', async (e, box) => {
    try {
      await beat.setKaraoke(id, box.checked);
      ctx.toast(box.checked ? 'Sẽ chấm cả cao độ.' : 'Bài rap / nói: chỉ chấm nhịp và đủ bài. Bấm Chấm lại cho các lần cũ.', { type: 'success' });
    } catch (err) { box.checked = !box.checked; ctx.toast(err.message, { type: 'error' }); }
  }));
  offs.push(on(el, 'click', '[data-sing]', (e, b) => {
    if (b.dataset.sing === 'pitch' || b.dataset.sing === 'singer') return;
    if (b.dataset.sing === 'fullscreen') {
      const st = q('[data-part="stage"]');
      if (document.fullscreenElement) document.exitFullscreen?.(); else st?.requestFullscreen?.().catch(() => {});
    } else if (b.dataset.sing === 'test') toggleTest();
    else if (b.dataset.sing === 'start') start();
    else if (b.dataset.sing === 'stop') stop(true);
    else if (b.dataset.sing === 'cancel') stop(false);
  }));
  const onMix = (e, input) => {
    const k = input.dataset.mix;
    mix = cleanMix({ ...mix, [k]: k === 'monitor' || k === 'auto' ? input.checked : Number(input.value) });
    saveMix(mix);
    applyMix();
  };
  offs.push(on(el, 'input', '[data-mix]', onMix));
  offs.push(on(el, 'input', '[data-sing="singer"]', (e, input) => {
    singer = input.value.trim().slice(0, 40);
    saveSinger(singer);
    el.querySelectorAll('[data-sing="singer"]').forEach((x) => { if (x !== input) x.value = input.value; });
  }));
  offs.push(on(el, 'change', '[data-mix="monitor"]', onMix));
  offs.push(on(el, 'change', '[data-mix="auto"]', onMix));
  offs.push(on(el, 'click', '[data-take]', async (e, b) => {
    const n = Number(b.closest('[data-take-n]')?.dataset.takeN);
    if (!n) return;
    if (b.dataset.take === 'seek') {
      const a = b.closest('[data-take-n]').querySelector('[data-part="play"]');
      a.currentTime = Number(b.dataset.at) || 0;
      a.play().catch(() => {});
    } else if (b.dataset.take === 'score') {
      try { await scoreWithModal(takes.find((x) => x.n === n) || { n }); }
      catch (err) { ctx.toast(err.message, { type: 'error' }); }
    } else if (b.dataset.take === 'rename') {
      const t = takes.find((x) => x.n === n);
      const md = openModal({
        title: `Người hát · lần #${n}`,
        body: html`<input maxlength="40" value="${t?.singer || ''}" placeholder="Nhập tên" class="w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-950">`,
        actions: [{ label: 'Huỷ', kind: 'ghost', onClick: (close) => close() },
          { label: 'Lưu', kind: 'primary', onClick: async (close) => {
            try { await beat.setSinger(id, n, md.el.querySelector('input').value); close(); loadTakes(); }
            catch (err) { ctx.toast(err.message, { type: 'error' }); }
          } }],
      });
    } else if (b.dataset.take === 'delete') {
      if (!(await confirmDialog({ title: `Xoá lần hát #${n}?`, danger: true, confirmLabel: 'Xoá', text: 'Bản thu và điểm chuyển vào projects/_trash (khôi phục được bằng tay).' }))) return;
      try { await beat.removeTake(id, n); loadTakes(); } catch (err) { ctx.toast(err.message, { type: 'error' }); }
    }
  }));
  offs.push(on(el, 'click', '[data-lyr]', async (e, b) => {
    const what = b.dataset.lyr;
    if (what === 'fetch') {
      try {
        const task = await ctx.api.startTask('beat_lyrics', { id });
        lyr = { ...(lyr || {}), making: true };
        renderBar();
        watch(task.id, loadLyrics, 'Lấy lời');
      } catch (err) { ctx.toast(err.message, { type: 'error' }); }
    } else if (what === 'edit') {
      openEditor({ lrc: lyr?.lrc || '', text: lyr?.text || '', youtube: item?.source?.kind === 'youtube', onSave: saveText, onTap: tapSync });
    } else if (what === 'tap') {
      tapSync(lyr?.text ? plainLines(lyr.text) : null);
    }
  }));
  offs.push(on(el, 'input', '[data-lyr="offset"]', (e, input) => {
    offset = Number(input.value) || 0;
    const lab = q('[data-part="offset"]');
    if (lab) lab.textContent = `${offset > 0 ? '+' : ''}${offset.toFixed(1)}s`;
    clearTimeout(saveOffset);
    saveOffset = setTimeout(() => beat.saveLyrics(id, { offset_s: offset }).catch((err) => ctx.toast(err.message, { type: 'error' })), 600);
  }));
  offs.push(on(el, 'submit', '[data-sing-form="upload"]', (e, form) => {
    e.preventDefault();
    const file = form.file.files[0];
    if (file) sendAndScore(file, Number(form.start.value) || 0);
  }));

  (async () => {
    setHTML(el, html`<div class="p-6">${Spinner()}</div>`);
    try {
      const r = await beat.takes(id);
      if (!alive) return;
      item = r.item;
      takes = r.takes;
      if (!item.has_beat) {
        setHTML(el, EmptyState({ icon: 'audio-waveform', title: 'Bài này chưa tách beat', text: 'Quay lại tab Tách beat, bấm Tách beat rồi vào hát.' }));
        return;
      }
      renderPage();
      loadLyrics();
      // a score still being computed (page reopened): refresh until it is there
      if (takes.some((t) => t.scoring)) {
        const iv = setInterval(async () => { await loadTakes(); if (!takes.some((t) => t.scoring)) { clearInterval(iv); watching.delete('reopen'); } }, POLL_MS * 2);
        watching.set('reopen', iv);
      }
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'wifi-off', title: 'Không mở được bài này', text: e.message }));
    }
  })();

  const unregister = ctx.registerRefresh(() => { loadTakes(); loadLyrics(); });
  return () => {
    alive = false;
    stop(false);
    closeMic();
    stopOverlay?.();
    clearTimeout(saveOffset);
    watching.forEach((iv) => clearInterval(iv));
    offs.forEach((off) => off());
    unregister();
  };
}

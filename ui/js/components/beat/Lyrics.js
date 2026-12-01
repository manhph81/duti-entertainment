// Karaoke lyrics on the video (docs/KARAOKE-PLAN.md K6): the current line, each word coloured as it is sung, the
// next line under it. Lines come from GET /api/beat/<id>/lyrics (YouTube subtitles, LRC, or synced by hand here).
//   lines = [{start, end, text, words: [{w, start, end}]}] · offset_s > 0 = lyrics shown later

import { html } from '../../util/html.js';
import { setHTML } from '../../util/dom.js';
import { duration } from '../../util/format.js';
import { openModal } from '../Modal.js';

const HOLD_S = 0.6;            // a line stays a little after its last word
const LEAD_S = 3;              // the next line shows this long before it starts
const SUNG = '#facc15';

// which line is sung at time t (-1: none) and which comes next (-1: none)
export function lyricAt(lines, t) {
  let cur = -1;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i].start <= t) cur = i; else break;
  }
  if (cur >= 0 && t > lines[cur].end + HOLD_S) cur = -1;      // finished: the next one shows as "coming"
  let next = -1;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i].start > t) { next = i; break; }
  }
  return { cur, next: next >= 0 && (cur >= 0 || lines[next].start - t <= LEAD_S) ? next : -1 };
}

// how much of a word is sung at time t (0…1)
export function wordFill(w, t) {
  if (t >= w.end) return 1;
  if (t <= w.start) return 0;
  return (t - w.start) / Math.max(0.01, w.end - w.start);
}

function words(line) {
  if (line.words?.length) return line.words;
  return [{ w: line.text, start: line.start, end: line.end }];
}

export function LineView(line, big = true) {
  const ws = words(line);
  // size follows the screen width: bigger by itself in fullscreen
  // a machine-heard line (not in the lyrics text): italic, may be wrong
  return html`<div class="${big ? 'font-bold' : 'font-semibold opacity-80'}${line.heard ? ' italic' : ''} leading-snug" style="font-size:${big ? 'clamp(1.6rem,4.2vw,4.8rem)' : 'clamp(1.15rem,2.8vw,3rem)'}">${ws.map((w, k) => html`<span data-k="${k}"
    style="background-image:linear-gradient(90deg,${SUNG} var(--p,0%),#fff var(--p,0%));-webkit-background-clip:text;background-clip:text;color:transparent">${w.w}</span>${k < ws.length - 1 ? ' ' : ''}`)}</div>`;
}

// overlay box ← media time: re-rendered when the line changes, word colours every frame
export function mountOverlay(box, media, get) {
  let raf = 0;
  let shown = '';
  const tick = () => {
    const { lines = [], offset = 0 } = get() || {};
    const t = (media.currentTime || 0) - offset;
    const s = lyricAt(lines, t);
    const sig = `${s.cur}|${s.next}|${lines.length}`;
    if (sig !== shown) {
      shown = sig;
      const a = s.cur >= 0 ? lines[s.cur] : null;
      const b = s.next >= 0 ? lines[s.next] : null;
      setHTML(box, a || b ? html`<div class="inline-block max-w-full px-4 py-2 rounded-xl bg-black/55 space-y-1">
        ${a ? html`<div data-line="cur">${LineView(a, true)}</div>` : ''}${b ? html`<div data-line="next">${LineView(b, !a)}</div>` : ''}</div>` : '');
    }
    if (s.cur >= 0) {
      const ws = words(lines[s.cur]);
      box.querySelectorAll('[data-line="cur"] [data-k]').forEach((sp) => {
        sp.style.setProperty('--p', `${(wordFill(ws[Number(sp.dataset.k)], t) * 100).toFixed(1)}%`);
      });
    }
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(raf);
}

export const SOURCE_LABEL = { youtube: 'phụ đề YouTube', youtube_align: 'canh theo phụ đề YouTube', youtube_auto: 'phụ đề tự động YouTube', manual: 'sửa tay' };

export function LyricsBar(ly, { youtube = false, making = false, offset = 0, lrcUrl = '' } = {}) {
  const b = 'inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-300 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40';
  return html`
    <div class="flex flex-wrap items-center gap-2 text-xs">
      <span class="${ly ? 'text-gray-600 dark:text-gray-300' : 'text-amber-600 dark:text-amber-400'}">${making ? '⏳ Đang lấy lời…'
        : ly ? `📝 Lời: ${ly.lines.length} câu · ${ly.note || SOURCE_LABEL[ly.source] || ''}`
          : youtube ? '📝 Chưa có lời — bấm Lấy lời từ YouTube, hoặc dán lời' : '📝 Chưa có lời — dán lời (LRC) hoặc canh lời bằng tay'}</span>
      ${youtube ? html`<button data-lyr="fetch" class="${b}" ${making ? 'disabled' : ''}><i data-lucide="captions" class="w-3.5 h-3.5"></i>${ly ? 'Lấy lại từ YouTube' : 'Lấy lời từ YouTube'}</button>` : ''}
      <button data-lyr="edit" class="${b}"><i data-lucide="pencil" class="w-3.5 h-3.5"></i>Sửa lời</button>
      <button data-lyr="tap" class="${b}" title="Vừa nghe vừa bấm phím Space mỗi khi bắt đầu câu"><i data-lucide="mouse-pointer-click" class="w-3.5 h-3.5"></i>Canh lời bằng tay</button>
      ${ly ? html`<a href="${lrcUrl}" class="${b}"><i data-lucide="file-down" class="w-3.5 h-3.5"></i>.lrc</a>
        <label class="inline-flex items-center gap-1.5 ml-auto" title="Lời chạy sớm hay trễ hơn tiếng hát thì kéo cho khớp">Lời sớm
          <input type="range" data-lyr="offset" min="-3" max="3" step="0.1" value="${offset}" class="w-28 accent-indigo-600">trễ
          <span data-part="offset" class="font-mono w-12">${offset > 0 ? '+' : ''}${Number(offset).toFixed(1)}s</span></label>` : ''}
    </div>`;
}

// text of the textarea → lines to sync by hand (timestamps / blank lines / labels dropped)
export function plainLines(text) {
  return String(text || '').split('\n')
    .map((s) => s.replace(/^\s*(\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\])+/, '').replace(/<[^>]*>/g, '').trim())
    .filter((s) => s && !/^\[[^\]]*\]$/.test(s) && !/^\(?(chorus|verse|rap|hook|bridge|intro|outro|điệp khúc|đk)\b[^:]*\)?:?$/i.test(s));
}

const fmt = (t) => `${String(Math.floor(t / 60)).padStart(2, '0')}:${(t % 60).toFixed(2).padStart(5, '0')}`;
export const toLrc = (rows) => rows.filter((r) => r.t !== null && r.t !== undefined).map((r) => `[${fmt(r.t)}]${r.text}`).join('\n');

export function openEditor({ lrc = '', text = '', youtube = false, onSave, onTap }) {
  const area = 'w-full font-mono text-xs px-3 py-2 rounded-lg bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800';
  const m = openModal({
    title: 'Sửa lời karaoke',
    size: 'lg',
    body: html`<div class="space-y-2 text-sm">
      <p class="text-gray-600 dark:text-gray-300">Dán <b>lời có thời gian</b> dạng LRC (<code>[01:05.32]Một tình yêu đã vỡ tan</code>, tìm trên mạng hoặc tải từ bài khác),
        hoặc <b>lời thường</b> (không thời gian)${youtube ? ' rồi bấm Lưu: studio canh theo phụ đề tự động của YouTube' : ''}, hoặc bấm Canh lời bằng tay.</p>
      <textarea rows="16" class="${area}" spellcheck="false">${lrc || text}</textarea></div>`,
    actions: [
      { label: 'Canh lời bằng tay', kind: 'ghost', onClick: (close) => { const v = m.el.querySelector('textarea').value; close(); onTap(plainLines(v)); } },
      { label: 'Lưu', kind: 'primary', onClick: async (close) => { if (await onSave(m.el.querySelector('textarea').value)) close(); } },
    ],
  });
  return m;
}

// tap sync: the song plays, Space (or the big button) = "this line starts now"
export function TapRows(rows, at) {
  return html`<ol class="max-h-[50vh] overflow-y-auto space-y-0.5 text-sm">${rows.map((r, i) => html`
    <li data-row="${i}" class="flex gap-3 px-2 py-1 rounded ${i === at ? 'bg-indigo-500/15 ring-1 ring-indigo-500/40' : ''}">
      <span class="font-mono text-xs w-16 shrink-0 ${r.t === null ? 'text-gray-400' : 'text-emerald-600 dark:text-emerald-400'}">${r.t === null ? '—' : fmt(r.t)}</span>
      <span>${r.text}</span></li>`)}</ol>`;
}

export function openTapSync({ media, lines, onSave }) {
  const rows = lines.map((text) => ({ text, t: null }));
  let at = 0;
  const m = openModal({
    title: 'Canh lời bằng tay',
    size: 'lg',
    body: html`<div class="space-y-3 text-sm">
      <p class="text-gray-600 dark:text-gray-300">Bấm <b>Phát từ đầu</b>, rồi mỗi khi ca sĩ bắt đầu một câu thì bấm <kbd class="px-1.5 rounded border">Space</kbd>
        (hoặc nút lớn). Bấm nhầm: <b>Lùi 1 câu</b>. Xong thì Lưu — từng chữ được chia đều trong câu, sửa thêm được ở Sửa lời.</p>
      <div class="flex flex-wrap items-center gap-2">
        <button data-tap="play" class="px-3 py-1.5 rounded-lg text-sm border border-gray-300 dark:border-gray-700">▶ Phát từ đầu</button>
        <button data-tap="mark" class="px-4 py-2 rounded-lg text-sm font-semibold bg-indigo-600 hover:bg-indigo-500 text-white">Câu này bắt đầu (Space)</button>
        <button data-tap="back" class="px-3 py-1.5 rounded-lg text-sm border border-gray-300 dark:border-gray-700">↶ Lùi 1 câu</button>
        <span data-part="clock" class="font-mono text-xs text-gray-500"></span>
      </div>
      <div data-part="rows">${TapRows(rows, at)}</div></div>`,
    actions: [
      { label: 'Huỷ', kind: 'ghost', onClick: (close) => close() },
      { label: 'Lưu', kind: 'primary', onClick: async (close) => { if (await onSave(toLrc(rows))) close(); } },
    ],
    onClose: () => { window.removeEventListener('keydown', onKey, true); clearInterval(clock); },
  });
  const redraw = () => {
    setHTML(m.el.querySelector('[data-part="rows"]'), TapRows(rows, at));
    m.el.querySelector(`[data-row="${at}"]`)?.scrollIntoView({ block: 'nearest' });
  };
  const mark = () => { if (at < rows.length) { rows[at].t = Math.max(0, media.currentTime - 0.15); at += 1; redraw(); } };   // a tap comes a bit late
  const back = () => { if (at > 0) { at -= 1; rows[at].t = null; redraw(); } };
  function onKey(e) {
    if (e.code === 'Space' && !/^(TEXTAREA|INPUT)$/.test(e.target.tagName)) { e.preventDefault(); e.stopPropagation(); mark(); }
  }
  window.addEventListener('keydown', onKey, true);
  const clock = setInterval(() => { const c = m.el.querySelector('[data-part="clock"]'); if (c) c.textContent = duration(media.currentTime); }, 250);
  m.el.addEventListener('click', (e) => {
    const b = e.target.closest('[data-tap]');
    if (!b) return;
    if (b.dataset.tap === 'play') { media.currentTime = 0; media.play().catch(() => {}); at = 0; rows.forEach((r) => { r.t = null; }); redraw(); }
    else if (b.dataset.tap === 'mark') mark();
    else if (b.dataset.tap === 'back') back();
  });
  return m;
}

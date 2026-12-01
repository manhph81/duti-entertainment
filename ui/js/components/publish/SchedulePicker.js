// Hẹn giờ đăng (PB7): "Đăng ngay" / "Hẹn giờ" + a time three ways — type it ("26/11 19:00", "mai 8h", "19h"),
// pick it (native date + time pickers, 📅 opens the calendar), or one click on a preset. Values are local wall-clock
// "YYYY-MM-DDTHH:mm" (the server reads them in publish.timezone, giờ Việt Nam). Pure helpers are unit-tested.

import { html, cls } from '../../util/html.js';

export const MIN_LEAD_MIN = 15;
const DAYS = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
const pad = (n) => String(n).padStart(2, '0');
const INPUT = 'px-2.5 py-1.5 rounded-lg text-sm bg-white dark:bg-gray-950 border border-gray-200 dark:border-gray-800';

export function toLocal(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fromLocal(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(s || '');
  return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]) : null;
}

function valid(y, mo, d, h, mi) {
  const t = new Date(y, mo - 1, d, h, mi);
  return t.getFullYear() === y && t.getMonth() === mo - 1 && t.getDate() === d && h < 24 && mi < 60 ? t : null;
}

// typed text → "YYYY-MM-DDTHH:mm" or null. Day first (Vietnamese): 26/11/2026 19:00 · 26-11 19h30 · 2026-11-26 19:00 ·
// 19:00 / 19h (today, or tomorrow if already past) · mai 8h · nay 20h · tối nay 9h (→ 21:00) · sáng mai 8:30
export function parseWhen(text, now = new Date()) {
  let s = String(text || '').trim().toLowerCase().normalize('NFC').replace(/\s+/g, ' ');
  if (!s) return null;
  if (/^\d{4}-\d{2}-\d{2}t\d{2}:\d{2}/.test(s)) s = s.replace('t', ' ');
  let day = null;
  const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})\s*(.*)$/.exec(s);
  const dmy = /^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?\s*(.*)$/.exec(s);
  let rest = s;
  if (iso) { day = [+iso[1], +iso[2], +iso[3]]; rest = iso[4]; }
  else if (dmy) {
    const y = dmy[3] ? (dmy[3].length === 2 ? 2000 + +dmy[3] : +dmy[3]) : now.getFullYear();
    day = [y, +dmy[2], +dmy[1]]; rest = dmy[4];
  } else {
    const rel = /^(?:(sáng|trưa|chiều|tối|đêm)\s+)?(ngày mai|mai|hôm nay|nay)\b\s*(.*)$/.exec(s)
      || /^(?:(sáng|trưa|chiều|tối|đêm)\s+)()(.*)$/.exec(s);
    const part = rel ? rel[1] : null;
    const which = rel ? rel[2] : '';
    rest = rel ? rel[3] : s;
    const base = new Date(now.getFullYear(), now.getMonth(), now.getDate() + (which.includes('mai') ? 1 : 0));
    day = [base.getFullYear(), base.getMonth() + 1, base.getDate()];
    rest = `${rest}${part ? ` @${part}` : ''}`;
    if (!which) day.push('auto');                                   // only a time: today, or tomorrow when past
  }
  const tm = /^(?:lúc\s*)?(\d{1,2})(?:\s*(?::|h|g|giờ)\s*(\d{1,2})?)?\s*(?:phút)?\s*(?:@(sáng|trưa|chiều|tối|đêm))?$/.exec(rest.trim() || '19:00');
  if (!tm) return null;
  let h = +tm[1];
  const mi = tm[2] ? +tm[2] : 0;
  const part = tm[3];
  if ((part === 'chiều' || part === 'tối') && h < 12) h += 12;
  if (part === 'đêm' && h >= 6 && h < 12) h += 12;
  let t = valid(day[0], day[1], day[2], h, mi);
  if (!t) return null;
  if (day[3] === 'auto' && t <= now) t = new Date(t.getTime() + 86400000);
  return toLocal(t);
}

export function fmtWhen(local) {
  const d = fromLocal(local);
  return d ? `${DAYS[d.getDay()]}, ${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} · ${pad(d.getHours())}:${pad(d.getMinutes())}` : '';
}

export function fmtInput(local) {
  const d = fromLocal(local);
  return d ? `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}` : '';
}

export function relative(local, now = new Date()) {
  const d = fromLocal(local);
  if (!d) return '';
  let min = Math.round((d - now) / 60000);
  if (min <= 0) return 'đã qua';
  const days = Math.floor(min / 1440); min -= days * 1440;
  const hours = Math.floor(min / 60); min -= hours * 60;
  return `còn ${[days && `${days} ngày`, hours && `${hours} giờ`, (!days && min) && `${min} phút`].filter(Boolean).join(' ') || '1 phút'}`;
}

export function tooSoon(local, now = new Date()) {
  const d = fromLocal(local);
  return !!d && d - now < MIN_LEAD_MIN * 60000;
}

export function presets(now = new Date()) {
  const at = (addDays, h, m = 0) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + addDays, h, m);
  const soon = new Date(Math.ceil((now.getTime() + 3600000) / 300000) * 300000);   // +1 h, on a 5-minute mark
  const out = [{ label: 'Sau 1 giờ', value: toLocal(soon) }];
  for (const [label, d] of [['Tối nay 19:00', at(0, 19)], ['Tối nay 21:00', at(0, 21)], ['Sáng mai 08:00', at(1, 8)],
    ['Trưa mai 12:00', at(1, 12)], ['Tối mai 19:00', at(1, 19)]]) {
    if (d - now >= MIN_LEAD_MIN * 60000) out.push({ label, value: toLocal(d) });
  }
  return out;
}

// scheduling: the "Hẹn giờ" radio is on (at may still be empty); at = "YYYY-MM-DDTHH:mm" | ''
export function SchedulePicker({ scheduling = false, at = '', now = new Date(), notes = [], radios = true } = {}) {
  const [date, time] = at ? at.split('T') : ['', ''];
  const min = toLocal(new Date(now.getTime() + MIN_LEAD_MIN * 60000));
  return html`
    <div class="rounded-lg border border-gray-200 dark:border-gray-800 p-3 space-y-2">
      ${radios ? html`
        <div class="flex flex-wrap gap-4 text-sm">
          <label class="flex items-center gap-1.5 cursor-pointer"><input type="radio" name="when-mode" value="now" data-action="when-mode" ${scheduling ? '' : 'checked'}>Đăng ngay</label>
          <label class="flex items-center gap-1.5 cursor-pointer"><input type="radio" name="when-mode" value="later" data-action="when-mode" ${scheduling ? 'checked' : ''}>Hẹn giờ đăng</label>
        </div>` : ''}
      ${scheduling ? html`
        <div class="flex flex-wrap items-center gap-2">
          <input data-action="when-text" class="${cls(INPUT, 'w-48')}" value="${fmtInput(at)}" placeholder="26/11/2026 19:00"
            aria-label="Nhập ngày giờ" title="Gõ: 26/11 19:00 · 19h · mai 8h · tối nay 9h · 2026-11-26 19:00 — rồi Enter">
          <input type="date" data-action="when-date" class="${INPUT}" value="${date}" min="${min.slice(0, 10)}" aria-label="Chọn ngày">
          <input type="time" data-action="when-time" class="${INPUT}" value="${time}" step="300" aria-label="Chọn giờ">
          <button type="button" data-action="when-pick" class="${cls(INPUT, 'inline-flex items-center gap-1 hover:bg-gray-100 dark:hover:bg-gray-800')}" title="Mở lịch">
            <i data-lucide="calendar-days" class="w-4 h-4"></i>Lịch</button>
        </div>
        <div class="flex flex-wrap gap-1.5">${presets(now).map((p) => html`
          <button type="button" data-action="when-preset" data-v="${p.value}"
            class="${cls('px-2 py-1 rounded-full text-xs border', p.value === at ? 'border-indigo-500 bg-indigo-500/10 text-indigo-600 dark:text-indigo-300' : 'border-gray-200 dark:border-gray-800 hover:bg-gray-100 dark:hover:bg-gray-800')}">${p.label}</button>`)}
        </div>
        ${at ? html`<p class="${cls('text-sm', tooSoon(at, now) ? 'text-red-600 dark:text-red-400' : 'text-gray-700 dark:text-gray-300')}">
            ⏰ <b>${fmtWhen(at)}</b> · ${relative(at, now)}${tooSoon(at, now) ? ` — phải sau bây giờ ít nhất ${MIN_LEAD_MIN} phút` : ''}</p>`
          : html`<p class="text-xs text-gray-500">Chưa chọn giờ — gõ, chọn trên lịch hoặc bấm một mốc ở trên.</p>`}
        <p class="text-[11px] text-gray-500">Giờ Việt Nam (theo giờ máy này). YouTube · Facebook giữ lịch hộ (máy tắt vẫn đăng);
          TikTok không có hẹn giờ qua API: studio tự đăng đúng giờ, máy + ./run.sh phải đang bật (trễ quá 1 giờ thì không đăng).</p>
        ${notes.map((n) => html`<p class="text-[11px] text-amber-600 dark:text-amber-400">⚠ ${n}</p>`)}` : ''}
    </div>`;
}

// the "pick" side of the inputs → new at ('' when nothing usable yet)
export function combine(date, time, fallbackTime = '19:00') {
  if (!date) return '';
  return `${date}T${time || fallbackTime}`;
}

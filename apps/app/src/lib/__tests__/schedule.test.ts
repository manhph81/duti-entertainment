import { fmtInput, fmtWhen, fromLocal, parseWhen, presets, relative, toLocal, tooSoon } from '../schedule';

const now = new Date(2026, 10, 26, 18, 0);        // Thứ Năm 26/11/2026 18:00

test('toLocal / fromLocal round trip; formats', () => {
  expect(toLocal(now)).toBe('2026-11-26T18:00');
  expect(fromLocal('2026-11-26T18:00')?.getTime()).toBe(now.getTime());
  expect(fromLocal('x')).toBeNull();
  expect(fmtWhen('2026-11-26T19:00')).toBe('Thứ Năm, 26/11/2026 · 19:00');
  expect(fmtInput('2026-11-26T19:05')).toBe('26/11/2026 19:05');
});

test('parseWhen: dates day first, times, Vietnamese words', () => {
  expect(parseWhen('26/11/2026 19:00', now)).toBe('2026-11-26T19:00');
  expect(parseWhen('27-11 19h30', now)).toBe('2026-11-27T19:30');
  expect(parseWhen('2026-12-01 08:00', now)).toBe('2026-12-01T08:00');
  expect(parseWhen('19h', now)).toBe('2026-11-26T19:00');
  expect(parseWhen('17:00', now)).toBe('2026-11-27T17:00');           // past today → tomorrow
  expect(parseWhen('mai 8h', now)).toBe('2026-11-27T08:00');
  expect(parseWhen('tối nay 9h', now)).toBe('2026-11-26T21:00');
  expect(parseWhen('sáng mai 8:30', now)).toBe('2026-11-27T08:30');
  expect(parseWhen('31/02 10:00', now)).toBeNull();
  expect(parseWhen('abc', now)).toBeNull();
  expect(parseWhen('', now)).toBeNull();
});

test('relative / tooSoon / presets', () => {
  expect(relative('2026-11-28T20:30', now)).toBe('còn 2 ngày 2 giờ');
  expect(relative('2026-11-26T18:20', now)).toBe('còn 20 phút');
  expect(relative('2026-11-26T17:00', now)).toBe('đã qua');
  expect(tooSoon('2026-11-26T18:10', now)).toBe(true);
  expect(tooSoon('2026-11-26T18:30', now)).toBe(false);
  expect(presets(now).map((p) => p.label)).toEqual(['Sau 1 giờ', 'Tối nay 19:00', 'Tối nay 21:00', 'Sáng mai 08:00', 'Trưa mai 12:00', 'Tối mai 19:00']);
  expect(presets(new Date(2026, 10, 26, 20, 0)).map((p) => p.label)).toEqual(['Sau 1 giờ', 'Tối nay 21:00', 'Sáng mai 08:00', 'Trưa mai 12:00', 'Tối mai 19:00']);
});

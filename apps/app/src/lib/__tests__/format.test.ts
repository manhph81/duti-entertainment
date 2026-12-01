import { costLine, duration, jobIdOf, quotaFull, quotaText, safeUrl, span, stageLabel, timeAgo, tokens } from '../format';
import { progressLine, progressRows } from '../progress';

test('duration / span / tokens: same output as ui/js/util/format.js', () => {
  expect(duration(75)).toBe('1:15');
  expect(duration(null)).toBe('');
  expect(span(40)).toBe('40 giây');
  expect(span(929)).toBe('15 phút');
  expect(span(4000)).toBe('1 giờ 7 phút');
  expect(tokens(63103)).toBe('63.1k');
  expect(tokens(1250000)).toBe('1.25M');
});

test('timeAgo', () => {
  expect(timeAgo(1000, 1030)).toBe('vừa xong');
  expect(timeAgo(1000, 1000 + 300)).toBe('5 phút trước');
  expect(timeAgo(1000, 1000 + 7200)).toBe('2 giờ trước');
  expect(timeAgo(null)).toBe('');
});

test('costLine: time, waits over a minute, tokens and cost', () => {
  expect(costLine({ timing: { total_s: 929, wait_s: 240, work_s: 689, done: true }, usage: { calls: 3, tokens: 63103, input_tokens: 0, output_tokens: 0, cost_usd: 0.12, no_count: 0 } }))
    .toBe('⏱ 15 phút · chờ 4 phút · 🔤 63.1k token · $0.12');
  expect(costLine({ timing: { total_s: 40, wait_s: 10, work_s: 30, done: false } })).toBe('⏱ 40 giây (đang chạy)');
  expect(costLine(null)).toBe('');
});

test('quota', () => {
  expect(quotaText({ today: 2, limit: 5 })).toBe('2/5');
  expect(quotaText({ today: 2, limit: null })).toBe('2');
  expect(quotaFull({ today: 5, limit: 5 })).toBe(true);
  expect(quotaFull({ today: 5, limit: null })).toBe(false);
});

test('jobIdOf and safeUrl', () => {
  expect(jobIdOf('#3')).toBe('0003');
  expect(jobIdOf('abc')).toBeNull();
  expect(safeUrl(' https://a.b/c ')).toBe('https://a.b/c');
  expect(safeUrl('javascript:alert(1)')).toBe('');
  expect(safeUrl(42)).toBe('');
});

test('asset progress: card line and panel rows', () => {
  const p = { running: true, step: 'images', steps: { tts: 'done', images: 'running', music: 'skipped' },
    voice: { done: 9, total: 9 }, images: { done: 3, todo: 12, left_s: 1200, current: 's04' } };
  expect(progressLine(p)).toBe('ảnh 3/12 · còn ~20 phút');
  expect(progressRows(p)).toEqual([
    { key: 'tts', state: 'done', icon: '✔', label: 'Giọng đọc', detail: '9/9 đoạn' },
    { key: 'images', state: 'running', icon: '⏳', label: 'Ảnh AI', detail: '3/12 ảnh · đang vẽ s04 · còn ~20 phút' },
  ]);
  expect(progressRows({ ...p, running: false })).toEqual([]);
});

test('stageLabel: a cartoon names its own steps — compose builds the page, render makes the video', () => {
  expect(stageLabel('compose')).toBe('Render');                       // shorts-viral: compose = the video
  expect(stageLabel('compose', 'animation')).toBe('Dựng trang');
  expect(stageLabel('render', 'animation')).toBe('Render video');
  expect(stageLabel('voices', 'animation')).toBe('Giọng đọc');
  expect(stageLabel('animation_plan')).toBe('Phân cảnh');
  expect(stageLabel(null)).toBe('');
});

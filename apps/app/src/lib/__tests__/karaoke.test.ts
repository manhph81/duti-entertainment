// Port of tests/ui/unit.mjs "karaoke" + "live monitor" + "lyrics on the video" (names + asserts kept; the HTML parts are
// screen tests of the app, the pure parts are here).
import type { LyricLine } from '@/api/types';

import { chartPaths, extOf, isLrc, lyricAt, mixTime, plainLines, toLrc, wordFill } from '../beat';
import {
  autoGain, beepDelays, cleanMix, createHowlDetector, dbfs, extraDelay, gateOpen, latencyText, levelOf, micText, MIX_DEFAULT, monitorGains, noiseFloor,
} from '../karaoke';

test('karaoke: file ext', () => {
  expect(extOf('audio/webm;codecs=opus')).toBe('webm');
  expect(extOf('audio/mp4')).toBe('mp4');
  expect(extOf('audio/ogg')).toBe('ogg');
});

test('karaoke: chart paths break on silence', () => {
  const p = chartPaths({ step_s: 0.1, from_s: 0, ref: [60, 62, null, 64], take: [null, 61, 61, 65] } as never, 300, 100)!;
  expect(p.ref).toBe('M0.0 77.8L100.0 55.6M300.0 33.3');
  expect(p.hi).toBe(67);
  expect(p.take.startsWith('M100.0')).toBe(true);
  expect((p.take.match(/M/g) || []).length).toBe(1);
  expect(p.lo).toBe(58);
});

test('karaoke: empty chart', () => {
  expect(chartPaths({ ref: [null], take: [] })).toBeNull();
});

test('karaoke: seek in mix', () => {
  expect(mixTime({ start_s: 10, score: { offset_ms: -250 } }, 30)).toBe(20.25);
  expect(mixTime({ start_s: 0, score: { offset_ms: -500 } }, 3)).toBe(3);
});

test('monitor: clamp', () => {
  expect(JSON.stringify(cleanMix({ voice: 9, echo: -1, music: 'x', monitor: 0, auto: 0, out: 'tv', speakerDelay: 5 })))
    .toBe(JSON.stringify({ monitor: false, auto: false, out: 'headphones', voice: 3, echo: 0, music: 1, speakerDelay: 0.8 }));
});

test('monitor: defaults (music full)', () => {
  expect(cleanMix({}).auto).toBe(true);
  expect(cleanMix({}).music).toBe(1);
  expect(cleanMix({}).out).toBe('headphones');
  expect(cleanMix({}).voice).toBe(MIX_DEFAULT.voice);
});

test('monitor: dBFS', () => {
  expect(Math.round(dbfs(0.1))).toBe(-20);
  expect(dbfs(0)).toBe(-Infinity);
});

test('monitor: room noise is not a voice', () => {
  const room = Array(30).fill(0.008);
  const floor = noiseFloor(room);
  expect(floor).toBe(0.008);
  expect(levelOf(room, floor)).toBeNull();
  expect(autoGain(levelOf(room, floor), floor)).toBe(1);
});

test('monitor: boost capped by the room noise (noise ≤ −40 dB)', () => {
  const singing = [...Array(10).fill(0.008), ...Array(20).fill(0.05)];
  const f2 = noiseFloor(singing);
  expect(levelOf(singing, f2)).toBe(0.05);
  expect(Math.abs(autoGain(0.05, f2) - 1.25)).toBeLessThan(1e-9);
});

test('monitor: quiet mic in a quiet room: at most ×6', () => {
  expect(Math.abs(autoGain(0.01, 0.0005) - 6)).toBeLessThan(1e-9);
  expect(autoGain(0.5, 0)).toBe(1);
});

test('monitor: gate', () => {
  expect(gateOpen(0.05, 0.008)).toBe(true);
  expect(gateOpen(0.012, 0.008)).toBe(false);
  expect(gateOpen(0.002, 0)).toBe(false);
});

const tone = (peakAt: number, peak: number, rest: number) => Float32Array.from({ length: 512 }, (_, i) => (i === peakAt ? peak : rest));

test('monitor: howl held 0.8 s', () => {
  const howl1 = createHowlDetector();
  expect(howl1(tone(100, -20, -80), 0)).toBe(false);
  expect(howl1(tone(100, -20, -80), 500)).toBe(false);
  expect(howl1(tone(101, -20, -80), 900)).toBe(true);
});

test('monitor: a sung note is not a howl', () => {
  const hd2 = createHowlDetector();
  expect(hd2(tone(100, -20, -50), 0)).toBe(false);
  expect(hd2(tone(100, -20, -50), 1000)).toBe(false);
});

test('monitor: a moving peak is not a howl', () => {
  const hd3 = createHowlDetector();
  expect(hd3(tone(100, -20, -80), 0)).toBe(false);
  expect(hd3(tone(200, -20, -80), 900)).toBe(false);
});

test('monitor: mic text', () => {
  expect(micText(null, 1, 0.008)).toContain('phòng ồn');
  expect(micText(0.05, 1.25).startsWith('micro -26 dB · tự tăng +2 dB')).toBe(true);
});

test('monitor: never your voice on the speakers', () => {
  const gs = monitorGains({ monitor: true, voice: 1.5, echo: 0.2, out: 'speakers' });
  expect(gs.dry).toBe(0);
  expect(gs.wet).toBe(0);
  expect(monitorGains({ monitor: true, voice: 1.5, echo: 0.2 }).dry).toBe(1.5);
});

test('speaker delay: beeps', () => {
  expect(Math.abs(beepDelays([1, 1.6, 2.2], [1.25, 1.86, null])! - 0.26)).toBeLessThan(1e-9);
  expect(beepDelays([1, 2], [null, null])).toBeNull();
});

test('speaker delay: extra', () => {
  expect(Math.abs(extraDelay(0.26, 0.04) - 0.2)).toBeLessThan(1e-9);
  expect(extraDelay(0.03, 0.04)).toBe(0);
  expect(latencyText(40, 'speakers')).toContain('Đo độ trễ loa');
});

test('monitor: gains', () => {
  const g = monitorGains({ monitor: true, voice: 1.5, echo: 0.2 });
  expect(g.dry).toBe(1.5);
  expect(Math.abs(g.wet - 0.3)).toBeLessThan(1e-9);
  expect(monitorGains({ monitor: false, voice: 2, echo: 0.5 }).dry).toBe(0);
});

test('monitor: latency text', () => {
  expect(latencyText(25).startsWith('nghe lại trễ ~25')).toBe(true);
  expect(latencyText(180)).toContain('Bluetooth');
  expect(latencyText(0)).toBe('');
});

const lines = [
  { start: 10, end: 12, text: 'Mưa lại rơi', words: [{ w: 'Mưa', start: 10, end: 10.5 }, { w: 'lại', start: 10.5, end: 11 }, { w: 'rơi', start: 11, end: 12 }] },
  { start: 13, end: 15, text: 'Rơi vào nơi' }, { start: 30, end: 32, text: 'Câu sau' },
] as LyricLine[];

test('lyrics: line at time', () => {
  const at = (t: number) => JSON.stringify(lyricAt(lines, t));
  expect(at(5)).toBe('{"cur":-1,"next":-1}');
  expect(at(8)).toBe('{"cur":-1,"next":0}');
  expect(at(10.7)).toBe('{"cur":0,"next":1}');
  expect(at(12.4)).toBe('{"cur":0,"next":1}');
  expect(at(14)).toBe('{"cur":1,"next":2}');
  expect(at(20)).toBe('{"cur":-1,"next":-1}');
  expect(at(28)).toBe('{"cur":-1,"next":2}');
});

test('lyrics: word fill', () => {
  const w = lines[0]!.words![1]!;
  expect(wordFill(w, 10.75)).toBe(0.5);
  expect(wordFill(w, 9)).toBe(0);
  expect(wordFill(w, 11)).toBe(1);
});

test('lyrics: plain lines', () => {
  expect(JSON.stringify(plainLines('[00:01.00]Một\n\nChorus:\n[Rap]\n  Hai ba  \n'))).toBe('["Một","Hai ba"]');
});

test('lyrics: tap → lrc', () => {
  expect(toLrc([{ text: 'Một', t: 61.5 }, { text: 'Hai', t: null }])).toBe('[01:01.50]Một');
  expect(isLrc('[00:01.00]Một\n[00:02.00]Hai')).toBe(true);
  expect(isLrc('Một\nHai')).toBe(false);
});

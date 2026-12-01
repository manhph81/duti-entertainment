import { compact, compareFile, lineDiff, pretty } from '../diff';

test('lineDiff: kept, removed and added lines in order', () => {
  expect(lineDiff('a\nb\nc', 'a\nx\nc')).toEqual([{ t: '=', line: 'a' }, { t: '-', line: 'b' }, { t: '+', line: 'x' }, { t: '=', line: 'c' }]);
  expect(lineDiff('', 'a')).toEqual([{ t: '-', line: '' }, { t: '+', line: 'a' }]);
  expect(lineDiff(null, undefined)).toEqual([{ t: '=', line: '' }]);
});

test('compact: changed lines with context, a same run after them becomes … (none before the first, as ui/js/util/diff.js)', () => {
  const a = Array.from({ length: 10 }, (_, i) => `l${i}`);
  const b = [...a];
  b[5] = 'X';
  const out = compact(lineDiff(a.join('\n'), b.join('\n')), 1);
  expect(out.map((o) => (o.t === '…' ? '…' : `${o.t}${o.line}`))).toEqual(['=l4', '-l5', '+X', '=l6', '…']);
});

test('pretty prints JSON only; compareFile picks the first .json / .md', () => {
  expect(pretty('a.json', '{"x":1}')).toBe('{\n  "x": 1\n}');
  expect(pretty('a.json', 'not json')).toBe('not json');
  expect(pretty('a.md', '{"x":1}')).toBe('{"x":1}');
  expect(compareFile(['assets/voice/hook.wav', 'script.json'])).toBe('script.json');
  expect(compareFile(['a.wav'])).toBeNull();
});

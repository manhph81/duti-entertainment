import { DEFAULT_PATH, findNav, menuButtonAction, NAV, pathFromLegacyHash, WIDE_MIN } from '../nav';

/** screens only the app has (not in ui/js/routes.js): Lồng tiếng truyện (ADR-0059) */
const APP_ONLY = ['dub'];

test('same 14 menu items and default path as ui/js/routes.js', () => {
  const ids = NAV.flatMap((g) => g.items.map((i) => i.id)).filter((id) => !APP_ONLY.includes(id));
  expect(ids).toEqual(['dashboard', 'create', 'series', 'characters', 'anim', 'beat', 'channels', 'game', 'videos',
    'queue', 'voices', 'music', 'system', 'publish-setup']);
  expect(DEFAULT_PATH).toBe('/videos');
});

test('Lồng tiếng truyện sits in Sáng tạo after Tách beat (ADR-0059)', () => {
  const g = NAV.find((x) => x.group === 'Sáng tạo')!;
  const ids = g.items.map((i) => i.id);
  expect(ids.indexOf('dub')).toBe(ids.indexOf('beat') + 1);
  expect(findNav('/dub')?.label).toBe('Lồng tiếng truyện');
});

test('findNav matches a sub path', () => {
  expect(findNav('/videos/0003')?.id).toBe('videos');
  expect(findNav('/beat/b1/sing')?.group).toBe('Sáng tạo');
  expect(findNav('/nope')).toBeNull();
});

test('old hash links keep working', () => {
  expect(pathFromLegacyHash('#/videos/0003')).toBe('/videos/0003');
  expect(pathFromLegacyHash('#/videos?view=done&page=2')).toBe('/videos?view=done&page=2');
  expect(pathFromLegacyHash('')).toBeNull();
  expect(pathFromLegacyHash('#javascript:alert(1)')).toBeNull();
  expect(pathFromLegacyHash('#//evil.example/x')).toBeNull();
});

test('menu button folds the side menu on a wide window and opens the drawer on a phone', () => {
  expect(menuButtonAction(1280)).toBe('collapse');
  expect(menuButtonAction(WIDE_MIN)).toBe('collapse');
  expect(menuButtonAction(390)).toBe('drawer');
});

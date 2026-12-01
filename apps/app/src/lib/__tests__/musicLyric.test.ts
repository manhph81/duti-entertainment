import {
  checkMusicLyric, dubCards, LYRIC_STYLES, MUSIC_LYRIC_EMPTY, toMusicLyricBody,
} from '../dub';

describe('music-lyric (ADR-0065)', () => {
  it('provides 5 lyric style presets including typewriter_left', () => {
    expect(LYRIC_STYLES).toHaveLength(5);
    expect(LYRIC_STYLES.map((s) => s.value)).toContain('typewriter_left');
  });

  it('validates required background, audio, and licence', () => {
    expect(checkMusicLyric({ ...MUSIC_LYRIC_EMPTY, topic: 'ab' })).toContain('3 ký tự');
    expect(checkMusicLyric({ ...MUSIC_LYRIC_EMPTY, topic: 'Dem mua' })).toContain('ảnh nền');
    expect(
      checkMusicLyric({
        ...MUSIC_LYRIC_EMPTY,
        topic: 'Dem mua',
        bg_kind: 'upload_image',
        bg_file: 'abc_bg.jpg',
        audio_kind: 'upload',
        audio_file: 'abc_song.mp3',
        licence: 'mine',
      }),
    ).toBe('');
  });

  it('builds a music-lyric POST /api/jobs body', () => {
    const body = toMusicLyricBody({
      ...MUSIC_LYRIC_EMPTY,
      topic: 'Dem mua lofi',
      bg_kind: 'upload_image',
      bg_file: 'abc_bg.jpg',
      audio_kind: 'upload',
      audio_file: 'abc_song.mp3',
      lyrics: 'Màn đêm đến',
      lyric_style: 'typewriter_left',
      strip_accents: true,
      licence: 'mine',
    });
    expect(body.pipeline).toBe('music-lyric');
    expect(body.music_lyric.bg_kind).toBe('upload_image');
    expect(body.music_lyric.lyric_style).toBe('typewriter_left');
    expect(body.music_lyric.strip_accents).toBe(true);
  });

  it('includes music-lyric jobs in dubCards', () => {
    const cards = [
      { job_id: '0001', pipeline: 'shorts-viral' },
      { job_id: '0002', pipeline: 'story-dub' },
      { job_id: '0003', pipeline: 'music-lyric' },
    ] as never;
    expect(dubCards(cards).map((c) => c.job_id)).toEqual(['0002', '0003']);
  });
});

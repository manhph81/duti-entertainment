// Lồng tiếng truyện (ADR-0059, docs/STORY-DUB-PLAN.md D6): a new job = POST /api/jobs with pipeline story-dub (createJob of
// ./jobs takes the body: DubJobBody is a NewJobBody); the job's own files read here (source.json, lines.json) through
// GET /api/jobs/{id}/file/…; separating / reading / rendering = tasks dub_source / dub_voices / dub_render; a hand edit of
// the lines = PUT /api/jobs/{id}/steps/lines (saveStep of ./jobs); nhạc nền = PUT /api/jobs/{id}/dub/music (ADR-0061).
import { ApiError, get, send, upload } from './client';
import { outlineFromFile } from './series';
import type {
  DubLines, DubMusicBody, DubSource, MusicLyricSource, MusicLyricStyleEditBody, MusicLyricWords, MusicLyricWordsEditBody,
} from './types';

const enc = encodeURIComponent;

/** a JSON file of the job, null while the step has not made it (404) */
async function jobJson<T>(id: string, rel: string): Promise<T | null> {
  try {
    return await get<T>(`/jobs/${enc(id)}/file/${rel}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

/** projects/<job>/source.json: the video, the sound without the voice, the model that separated it */
export const dubSource = (id: string) => jobJson<DubSource>(id, 'source.json');

/** projects/<job>/lines.json: paragraph + pause after each line of script.json */
export const dubLines = (id: string) => jobJson<DubLines>(id, 'lines.json');

/** the story from a .txt / .md / .docx file → its text (same extractor as the outline box; nothing saved) */
export const storyFromFile = outlineFromFile;

/** ADR-0061: đổi nhạc nền after the job was made — only the video is made again (the source too when the video's own
 * sound is wanted back and was never separated) */
export const setDubMusic = (id: string, body: DubMusicBody) =>
  send<{ job: string; redo: 'render' | 'source'; reset: string[]; reply: string }>('put', `/jobs/${enc(id)}/dub/music`, body);

/** ADR-0065: stage a background image/video, audio track, or .lrc/.srt/.txt lyrics before creating a music-lyric job */
export const uploadMusicLyricFile = (file: Blob & { name: string }, kind: 'bg' | 'audio' | 'lyrics') =>
  upload<{ kind: string; file?: string; name: string; text?: string; size?: number }>('/music-lyric/upload', file, { kind, name: file.name });

/** ADR-0065: the background + song a music-lyric job prepared, null while the step has not run */
export const lyricSource = (id: string) => jobJson<MusicLyricSource>(id, 'source.json');

/** ADR-0065: the timed lines of the song, null while the step has not run */
export const lyricWords = (id: string) => jobJson<MusicLyricWords>(id, 'assets/voice/words.json');

/** ADR-0065: run a step again (source | align | render); the steps after it go back to "chưa làm" */
export const redoMusicLyric = (id: string, stage: string) =>
  send<{ reply: string }>('post', `/jobs/${enc(id)}/music-lyric/redo?stage=${enc(stage)}`);

/** ADR-0065: the lines edited by hand → the video is rendered again */
export const saveLyricWords = (id: string, body: MusicLyricWordsEditBody) =>
  send<{ reply: string }>('put', `/jobs/${enc(id)}/music-lyric/words`, body);

/** ADR-0065: another lyric style / position → the video is rendered again */
export const saveLyricStyle = (id: string, body: MusicLyricStyleEditBody) =>
  send<{ reply: string }>('put', `/jobs/${enc(id)}/music-lyric/style`, body);

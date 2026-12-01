// Tách beat (docs/BEAT-PLAN.md): add / list / copy / delete; downloading + separating = tasks beat_fetch / beat_split.
// Karaoke (docs/KARAOKE-PLAN.md): recordings of a song; scoring = task beat_score; lyrics.
import { get, send, upload } from './client';
import type { BeatHistory, BeatHistoryFilter, BeatItem, BeatList, BeatLyrics, BeatTake, BeatTakes } from './types';

const enc = encodeURIComponent;

export const listBeats = () => get<BeatList>('/beat');
export const uploadBeat = (file: Blob, name: string) => upload<BeatItem>('/beat/upload', file, { name });
export const beatFromLink = (link: string) => send<BeatItem>('post', '/beat/youtube', { link });
export const beatToLibrary = (id: string, note = '') => send<{ name: string }>('post', `/beat/${enc(id)}/library`, { note });
/** a version separated before becomes the beat (karaoke video made again) */
export const chooseBeatVersion = (id: string, model: string) => send<BeatItem>('post', `/beat/${enc(id)}/version`, { model });
export const removeBeat = (id: string) => send<unknown>('delete', `/beat/${enc(id)}`);

export const beatTakes = (id: string) => get<BeatTakes>(`/beat/${enc(id)}/takes`);
/** the recording (MediaRecorder blob or a file): start = second of the song where singing began */
export const uploadTake = (id: string, file: Blob, name: string, start = 0, singer = '') =>
  upload<BeatTake>(`/beat/${enc(id)}/takes`, file, { name, start: Number(start).toFixed(2), singer });
export const setTakeSinger = (id: string, n: number, singer: string) => send<BeatTake>('put', `/beat/${enc(id)}/takes/${Number(n)}/singer`, { singer });
export const removeTake = (id: string, n: number) => send<unknown>('delete', `/beat/${enc(id)}/takes/${Number(n)}`);
export const beatHistory = (f: BeatHistoryFilter) => get<BeatHistory>('/beat-history', { day_from: f.day_from || undefined, day_to: f.day_to || undefined, singer: f.singer || undefined });
/** score the pitch or not (rap / spoken) — from the next scoring */
export const setKaraokePitch = (id: string, pitch: boolean) => send<unknown>('put', `/beat/${enc(id)}/karaoke`, { pitch });
export const beatLyrics = (id: string) => get<BeatLyrics>(`/beat/${enc(id)}/lyrics`);
export const saveLyrics = (id: string, body: { lrc?: string; text?: string; offset_s?: number }) => send<unknown>('put', `/beat/${enc(id)}/lyrics`, body);

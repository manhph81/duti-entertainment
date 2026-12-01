// Series (docs/SERIES-PLAN.md): list, one series, plan, actions, agent-chat planning, auto-publish (PB8), outline file.
import { get, send, upload } from './client';
import type {
  NewSeriesBody, SeriesActionBody, SeriesActionResult, SeriesData, SeriesDetail, SeriesEstimate, SeriesPlanBody,
  SeriesPublishBody, SeriesPublishView, SeriesRow, TaskRow,
} from './types';

const enc = encodeURIComponent;

/** GET /api/series[?channel] */
export const listSeries = (channel?: string) => get<{ items: SeriesRow[]; estimate: SeriesEstimate }>('/series', { channel });
export const getSeries = (sid: string) => get<SeriesDetail>(`/series/${enc(sid)}`);
export const createSeries = (body: NewSeriesBody) =>
  send<{ series: SeriesRow; task: TaskRow | null; chat: boolean }>('post', '/series', body);
export const saveSeriesPlan = (sid: string, body: SeriesPlanBody) =>
  send<{ series: SeriesData; card: SeriesRow }>('put', `/series/${enc(sid)}/plan`, body);
export const seriesAction = (sid: string, body: SeriesActionBody) => send<SeriesActionResult>('post', `/series/${enc(sid)}/action`, body);

// engine Agent chat, way 2: the full task to copy · the agent's answer pasted back (QA → plan)
export const seriesPlanPrompt = (sid: string) => get<{ prompt: string }>(`/series/${enc(sid)}/plan/prompt`);
export const seriesPlanAnswer = (sid: string, text: string) =>
  send<{ ok: boolean; issues: string[]; state: string; series: SeriesData }>('post', `/series/${enc(sid)}/plan/answer`, { text });

/** captions.md of every finished episode, in posting order */
export const seriesCaptions = (sid: string) => get<{ text: string; episodes: number }>(`/series/${enc(sid)}/captions`);

export const getSeriesPublish = (sid: string) => get<SeriesPublishView>(`/series/${enc(sid)}/publish`);
export const setSeriesPublish = (sid: string, body: SeriesPublishBody) => send<SeriesPublishView>('put', `/series/${enc(sid)}/publish`, body);
export const seriesPublishAct = (sid: string, action: string, n: number | null) =>
  send<SeriesPublishView>('post', `/series/${enc(sid)}/publish/${enc(action)}`, { n });

/** the director skill a story outline feeds (story_single: Truyện ngắn lẻ · series_story: series truyện), read-only */
export type OutlineSkill = 'story_single' | 'series_story';
export const outlineSkill = (which: OutlineSkill) =>
  get<{ name: string; path: string; text: string; chars: number }>(`/outline/skill/${enc(which)}`);

/** Nhân vật & phác thảo from a .txt / .md / .docx file → its text (nothing saved) */
export const outlineFromFile = (file: Blob & { name: string }) =>
  upload<{ name: string; text: string; chars: number; max: number }>('/outline/extract', file, { name: file.name });

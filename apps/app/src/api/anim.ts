// Làm hoạt hình 2D (services/bff/routes/anim.py, EP-108…117 · ui/js/api.js anim): the overview, drawing a puppet with the
// agent in the chat (task → answer), voice + approve, an episode's lines. Drawing with Claude / voices / render = tasks
// anim_character / anim_voices / anim_render; a new cartoon video / series = POST /jobs · /series with pipeline animation.
import { get, send } from './client';
import type { AnimCardEdit, AnimCardReply, AnimEpisode, AnimLineEdit, AnimOverview, AnimSaveReply, NewJobBody, SeriesRow, TaskRow } from './types';

const enc = encodeURIComponent;

export const animOverview = () => get<AnimOverview>('/anim');
/** engine Agent chat: the task to paste into the agent's chat (the agent opens the sheet itself) */
export const animSheetPrompt = (name: string, note = '') =>
  get<{ sheet: string; prompt: string }>(`/anim/sheet/${enc(name)}/prompt`, note ? { note } : undefined);
/** the agent's answer (2 FILE blocks) → a draft puppet, cleaned + checked */
export const animSheetAnswer = (name: string, text: string, force = false) =>
  send<{ ok: boolean; id?: string; errors?: string[] }>('post', `/anim/sheet/${enc(name)}/answer`, { text, force });
/** {voice} | {voice, approve: true} · voice_en: the English (Kokoro) voice, '' = none (ADR-0062) */
export const setPuppet = (pid: string, body: { voice: string | null; voice_en?: string; approve?: boolean }) =>
  send<{ voice?: string | null; voice_en?: string | null }>('put', `/anim/puppet/${enc(pid)}`, body);
/** the PROMPT folder chosen in the app (ADR-0035): where it comes from; editable = this machine (ops.machine) and not .env */
export interface PromptDir { path: string | null; source: 'env' | 'local' | 'config' | 'none'; editable: boolean }
export interface FsDirs { path: string | null; parent: string | null; dirs: { name: string; path: string }[]; images: number; more?: number }
export const promptDir = () => get<PromptDir>('/anim/prompt-dir');
export const setPromptDir = (path: string) => send<PromptDir>('put', '/anim/prompt-dir', { path });
export const clearPromptDir = () => send<PromptDir>('delete', '/anim/prompt-dir');
/** sub-folder names of one folder (no path → the starting points: home, the drives) */
export const fsDirs = (path: string | null) => get<FsDirs>('/fs/dirs', path ? { path } : undefined);
export const animEpisode =(job: string) => get<AnimEpisode>(`/anim/jobs/${enc(job)}`);
/** ADR-0053 K2: another picture / no card / a text card for one card of the scene plan */
export const editAnimCard = (job: string, edit: AnimCardEdit) => send<AnimCardReply>('put', `/anim/jobs/${enc(job)}/card`, edit);
export const saveAnimLines = (job: string, lines: AnimLineEdit[]) => send<AnimSaveReply>('put', `/anim/jobs/${enc(job)}/lines`, { lines });

/** POST /api/series for a cartoon series (NewSeries: pipeline animation, cast, aspect; start false = the series page asks
 * which engine / model plans it first) */
export interface AnimSeriesBody {
  theme: string; episodes: number; review_plan: boolean; start: boolean; audience: string | null; duration: number;
  channel: string | null; pipeline: 'animation'; cast: string[]; aspect: string; auto_approve: boolean;
  /** the kind of the series (ADR-0053 K6): not sent for Giải mã */
  mode?: 'story' | 'lesson' | 'values'; lesson_kind?: 'letters' | 'numbers' | 'math' | 'recognize';
}
export const createAnimSeries = (body: AnimSeriesBody) => send<{ series: SeriesRow; task: TaskRow | null; chat: boolean }>('post', '/series', body);
export type AnimJobBody = NewJobBody & { pipeline: 'animation'; cast: string[] };

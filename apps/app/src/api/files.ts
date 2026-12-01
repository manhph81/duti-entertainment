// URLs of job media for <Image> / <video> / <audio> (same as ui/js/api.js fileUrl). Web: same origin, the session
// cookie goes with them. iOS / Android get the gateway address + Bearer header with device pairing (PLAN U4).
import { Platform } from 'react-native';

import { animPagePath } from '@/lib/webview';
import { useSession } from '@/stores/session';

const base = () => (Platform.OS === 'web' ? '' : (useSession.getState().gatewayUrl ?? '').replace(/\/+$/, ''));
const parts = (rel: string) => rel.split('/').map(encodeURIComponent).join('/');

/** v = files_v of the job (newest media mtime): a picture redrawn under the same name gets a new URL. */
export function fileUrl(jobId: string, rel: string, v?: string | number | null): string {
  return `${base()}/api/jobs/${encodeURIComponent(jobId)}/file/${parts(rel)}${v ? `?v=${v}` : ''}`;
}

export const musicFileUrl = (name: string) => `${base()}/api/music/file/${encodeURIComponent(name)}`;

/** A try of the voice library (projects/_tts_ab/<name>.wav); v = its mtime, so a new take under the same name reloads. */
export const voiceSampleUrl = (name: string, v?: number | null) =>
  `${base()}/api/voices/sample/${encodeURIComponent(name)}${v ? `?v=${Math.round(v)}` : ''}`;

export const characterFileUrl = (cid: string, rel: string, v?: string | number | null) =>
  `${base()}/api/characters/${encodeURIComponent(cid)}/file/${parts(rel)}${v ? `?v=${v}` : ''}`;

/** site/ for GitHub Pages (docs/PUBLISH-SETUP.md mục 0): the whole folder as a zip, or one file — both downloads */
export const siteZipUrl = () => `${base()}/api/publish/guide/site.zip`;
export const siteFileUrl = (name: string) => `${base()}/api/publish/guide/file/${encodeURIComponent(name)}`;

/** Làm hoạt hình 2D: a design sheet of the PROMPT folder · a puppet's picture (preview | compare | avatar; v = its mtime) ·
 * a background (square SVG) · the episode's page (build/anim/index.html, preview=1: plays with its voices, no music) */
export const animSheetUrl = (name: string) => `${base()}/api/anim/sheet/${encodeURIComponent(name)}`;
export const animPuppetImg = (pid: string, which: 'preview' | 'compare' | 'avatar', v?: number | null) =>
  `${base()}/api/anim/puppet/${encodeURIComponent(pid)}/image/${which}${v ? `?v=${v}` : ''}`;
export const animBackgroundUrl = (bg: string) => `${base()}/api/anim/background/${encodeURIComponent(bg)}`;
export const animPageUrl = (job: string, v?: number | null) => `${base()}${animPagePath(job, v)}`;

const qs = (p: Record<string, string | number | undefined | null | false>) => {
  const s = Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== '' && v !== false).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&');
  return s ? `?${s}` : '';
};

/** a file of a song of Tách beat. which: source | beat | beat_wav | removed | video | karaoke | karaoke_audio · v: changes
 * after a new separation (same name, new sound) · dl: download · version: one of the versions instead of the beat in use */
export const beatFileUrl = (id: string, which: string, o: { v?: string; dl?: boolean; version?: string } = {}) =>
  `${base()}/api/beat/${encodeURIComponent(id)}/file/${encodeURIComponent(which)}${qs({ v: o.v, dl: o.dl ? 1 : '', version: o.version })}`;
/** a karaoke take. which: take (your voice) | mix (your voice + the beat, lined up) */
export const beatTakeUrl = (id: string, n: number, which: 'take' | 'mix', o: { v?: string | null; dl?: boolean } = {}) =>
  `${base()}/api/beat/${encodeURIComponent(id)}/takes/${Number(n)}/${which}${qs({ v: o.v, dl: o.dl ? 1 : '' })}`;
export const beatLyricsUrl = (id: string) => `${base()}/api/beat/${encodeURIComponent(id)}/lyrics.lrc`;

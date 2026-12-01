import { get, send, upload } from './client';
import type {
  ChannelsResponse, CharacterSummary, ConfigResponse, EngineCatalog, MusicSuggest, MusicTrack, TtsConfig, VoicesResponse,
  VramResponse,
} from './types';

const enc = encodeURIComponent;

export const listChannels = () => get<ChannelsResponse>('/channels');
export const listCharacters = () => get<CharacterSummary[]>('/characters');
/** refresh = ask local-ai-agent for its models again (not the cached list) */
export const getEngines = (refresh = false) => get<EngineCatalog>('/engines', refresh ? { refresh: true } : undefined);
export const getConfig = () => get<ConfigResponse>('/config');

// Thư viện nhạc (library/music): upload raw body ?name&note · note · delete (→ .trash) · suggested cut for a job
export const listMusic = () => get<MusicTrack[]>('/music');
export const uploadMusic = (file: Blob & { name: string }, note: string, onProgress?: (p: number) => void) =>
  upload<{ name: string; reply: string }>('/music/upload', file, { name: file.name, ...(note ? { note } : {}) }, onProgress);
export const setMusicNote = (name: string, note: string) => send<{ name: string; note: string }>('put', `/music/${enc(name)}/note`, { note });
export const deleteMusic = (name: string) => send<{ trashed: string }>('delete', `/music/${enc(name)}`);
export const suggestMusic = (job: string, name: string) => get<MusicSuggest>('/music/suggest', { job, name });

// Kho giọng: config + cached lists + tries · "Dùng giọng này" rewrites tts.voice (+ provider) in config/studio.yaml
export const getVoices = () => get<VoicesResponse>('/voices');
export const setTtsVoice = (voice: string, provider: string | null) => send<{ tts: TtsConfig }>('put', '/config/tts', { voice, provider: provider || null });

/** Giải phóng VRAM = ollama stop for every loaded model (capability ai.local). */
export const freeVram = () => send<VramResponse>('post', '/ollama/unload');

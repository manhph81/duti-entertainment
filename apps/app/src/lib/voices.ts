// Kho giọng as data (VoicesView.js): engines, the voice in use, the list for a select.
import type { TtsConfig, VoiceList } from '@/api/types';
import type { Option } from '@/components/ui/Fields';
import { KOKORO_VOICES } from '@/lib/createForm';

/** kokoro = the English voice (ADR-0049): a fixed list, "Dùng giọng này" sets tts.en.voice — never tts.provider */
export const ENGINES: Record<string, string> = { vieneu: 'VieNeu-TTS', zerotts: 'ZeroTTS', kokoro: 'Kokoro · English' };

/** the Kokoro voices as a cached list (no task tts_voices: Kokoro has a fixed set) */
export const KOKORO_LIST: VoiceList = { voices: KOKORO_VOICES.map((v) => ({ id: v.id, label: v.label.split(' · ').slice(1).join(' · ') })) };

/** the voice config/studio.yaml uses now (provider '' = vieneu); kokoro: tts.en.voice (default af_heart) */
export const isCurrent = (tts: TtsConfig, provider: string, voice: string) => provider === 'kokoro'
  ? (tts.en?.voice || 'af_heart') === voice
  : (tts.provider || 'vieneu') === provider && tts.voice === voice;

/** the list of one engine: cached by task tts_voices, or the fixed Kokoro list */
export const voiceList = (lists: Record<string, VoiceList | null | undefined>, provider: string): VoiceList | null | undefined =>
  provider === 'kokoro' ? KOKORO_LIST : lists[provider];

/** the cached voices of one engine, for a select (the datalist of the old form) */
export const voiceOptions = (lists: Record<string, VoiceList | null | undefined>, provider: string): Option[] =>
  (voiceList(lists, provider)?.voices ?? []).map((v) => ({ value: v.id, label: v.label && v.label !== v.id ? `${v.id} — ${v.label}` : v.id }));

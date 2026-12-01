// <option>s of the machine's TTS voices (studio/voice_choice.py: job's own voice > character's voice > config tts.voice).
// options = [{id, label}] (GET /api/jobs/<id> → voice_options, or GET /api/voices → lists[provider].voices).
// A value not in the list (list not loaded yet, voice removed) is still shown, so saving never drops it silently.

import { html } from '../util/html.js';

export function VoiceOptions(options, value = '', { blank = 'Theo mặc định', current = '' } = {}) {
  const list = options || [];
  const known = !value || list.some((v) => v.id === value);
  return html`
    <option value="">${blank}</option>
    ${known ? '' : html`<option value="${value}" selected>${value}</option>`}
    ${list.map((v) => html`<option value="${v.id}" ${v.id === value ? 'selected' : ''}>${v.label}${v.id === current ? ' · đang dùng' : ''}</option>`)}`;
}

export const voicesOf = (data) => (data?.lists?.[data?.tts?.provider || 'vieneu']?.voices || []).map((v) => ({ id: v.id, label: v.label || v.id }));

// Duti Paint (apps/game/duti_pain.html, served sandboxed at /ui/duti_pain.html — services/bff/api.py game_page): which phrases
// have the studio's AI voice (games/duti_pain/voice/manifest.js, made by ./scripts/game_voice.sh / task game_voice).
import { ApiError, getStaticText } from './client';

export const GAME_PAGE = '/ui/duti_pain.html';
export const VOICE_MANIFEST = '/ui/games/duti_pain/voice/manifest.js';

/** the manifest's text, or null when the voice was never made (404) */
export async function gameVoiceManifest(): Promise<string | null> {
  try {
    return await getStaticText(VOICE_MANIFEST);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

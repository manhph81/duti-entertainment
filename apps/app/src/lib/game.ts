// Duti Paint (GameView.js): the iframe's sandbox and how many phrases have the studio's AI voice.
export const GAME_SANDBOX = 'allow-scripts allow-pointer-lock allow-modals';

/** manifest.js = "window.DUTI_VOICE = {…};" (services game_voice) → {voice, count}; null when missing / unreadable */
export function voiceInfo(js: string | null | undefined): { voice: string; count: number } | null {
  const m = /window\.DUTI_VOICE\s*=\s*(\{[\s\S]*\})\s*;?\s*$/.exec(String(js ?? ''));
  if (!m) return null;
  try {
    const d = JSON.parse(m[1]!) as { voice?: string; files?: Record<string, unknown> };
    return { voice: d.voice ?? '', count: Object.keys(d.files ?? {}).length };
  } catch {
    return null;
  }
}

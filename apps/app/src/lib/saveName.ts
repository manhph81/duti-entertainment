// Saving a studio file on the phone (components/media/Media.tsx download): a file name the phone accepts and the MIME
// type the share sheet offers apps for.

const MIMES: Record<string, string> = {
  mp4: 'video/mp4', mov: 'video/quicktime', webm: 'audio/webm', mp3: 'audio/mpeg', m4a: 'audio/mp4', wav: 'audio/wav',
  ogg: 'audio/ogg', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', lrc: 'text/plain',
  txt: 'text/plain', json: 'application/json', srt: 'text/plain', md: 'text/markdown',
};

/** "Bài/hát: 1?.mp3" → "Bài_hát_ 1_.mp3": no path or reserved characters, not empty, at most 120 characters (extension kept) */
export function saveName(name: string): string {
  const clean = String(name ?? '').replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '_').replace(/^[.\s]+/, '').trim();
  if (!clean) return 'file';
  if (clean.length <= 120) return clean;
  const dot = clean.lastIndexOf('.');
  const ext = dot > 0 && clean.length - dot <= 8 ? clean.slice(dot) : '';
  return clean.slice(0, 120 - ext.length) + ext;
}

export function mimeOf(name: string): string {
  const ext = name.toLowerCase().split('.').pop() ?? '';
  return MIMES[ext] ?? 'application/octet-stream';
}

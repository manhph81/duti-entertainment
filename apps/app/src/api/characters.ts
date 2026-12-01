// Nhân vật (library/characters/<id>): new / edit (character.json + prompt.txt) / upload a picture / delete one (→ .trash).
// Pictures, dataset, LoRA = background tasks char_* (POST /api/tasks).
import { send, upload } from './client';
import type { CharacterEdit, CharacterSummary } from './types';

const enc = encodeURIComponent;
const parts = (rel: string) => rel.split('/').map(enc).join('/');

export const createCharacter = (body: { id: string; name: string; description: string; identity: string; seed: number }) =>
  send<CharacterSummary>('post', '/characters', body);
export const updateCharacter = (cid: string, body: CharacterEdit) => send<CharacterSummary>('put', `/characters/${enc(cid)}`, body);
export const deleteCharacterFile = (cid: string, rel: string) => send<{ trashed: string }>('delete', `/characters/${enc(cid)}/file/${parts(rel)}`);
/** to: folder (ref / sample candidates) | dataset */
export const uploadCharacterPicture = (cid: string, file: Blob & { name: string }, to: 'folder' | 'dataset') =>
  upload<{ name: string; to: string }>(`/characters/${enc(cid)}/upload`, file, { name: file.name, to });

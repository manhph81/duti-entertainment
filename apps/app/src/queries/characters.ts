// Nhân vật: save / create / upload / delete a picture; the list (useCharacters) polls every 5 s while a char_* task runs.
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { createCharacter, deleteCharacterFile, updateCharacter, uploadCharacterPicture } from '@/api/characters';
import type { CharacterEdit } from '@/api/types';

import { keys } from './keys';

function useReload() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: keys.library.characters });
}

export function useCreateCharacter() {
  const reload = useReload();
  return useMutation({ mutationFn: createCharacter, onSuccess: reload });
}

export function useSaveCharacter(cid: string) {
  const reload = useReload();
  return useMutation({ mutationFn: (body: CharacterEdit) => updateCharacter(cid, body), onSuccess: reload });
}

export function useDeleteCharacterFile(cid: string) {
  const reload = useReload();
  return useMutation({ mutationFn: (rel: string) => deleteCharacterFile(cid, rel), onSettled: reload });
}

/** several files one after another (the old form): {ok, errors} */
export function useUploadCharacterPictures(cid: string) {
  const reload = useReload();
  return useMutation({
    mutationFn: async (v: { files: (Blob & { name: string })[]; to: 'folder' | 'dataset' }) => {
      let ok = 0;
      const errors: string[] = [];
      for (const f of v.files) {
        try { await uploadCharacterPicture(cid, f, v.to); ok += 1; } catch (e) { errors.push(`${f.name}: ${(e as Error).message}`); }
      }
      return { ok, errors };
    },
    onSettled: reload,
  });
}

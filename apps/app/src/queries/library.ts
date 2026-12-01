// Libraries (lists that change rarely): fetched once per minute at most; a background task that ends reloads them all
// (TaskLogHost invalidates keys.library.all), a change made here reloads its own list.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  deleteMusic, freeVram, getConfig, getEngines, getVoices, listChannels, listCharacters, listMusic, setMusicNote,
  setTtsVoice, uploadMusic,
} from '@/api/library';

import { keys } from './keys';

const RARE = 60_000;

export const useChannels = () => useQuery({ queryKey: keys.library.channels, queryFn: listChannels, staleTime: RARE });
/** every 5 s while a char_* task runs for one of them (CharactersView POLL_MS): new pictures, dataset, checkpoint */
export const useCharacters = () => useQuery({
  queryKey: keys.library.characters, queryFn: listCharacters, staleTime: RARE,
  refetchInterval: (q) => ((q.state.data ?? []).some((c) => c.tasks?.length) ? 5000 : false),
});
export const useMusic = () => useQuery({ queryKey: keys.library.music, queryFn: listMusic, staleTime: RARE });
export const useVoices = () => useQuery({ queryKey: keys.library.voices, queryFn: getVoices, staleTime: RARE });
export const useEngines = () => useQuery({ queryKey: keys.library.engines, queryFn: () => getEngines(), staleTime: RARE });

/** "Tải lại danh sách model": ask local-ai-agent again, the answer replaces the cached catalog */
export function useRefreshEngines() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => getEngines(true), onSuccess: (v) => qc.setQueryData(keys.library.engines, v) });
}
export const useConfig = () => useQuery({ queryKey: keys.config, queryFn: getConfig, staleTime: RARE });

function useReload(key: readonly unknown[]) {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: key });
}

export function useUploadMusic() {
  const reload = useReload(keys.library.music);
  return useMutation({
    mutationFn: (v: { file: Blob & { name: string }; note: string; onProgress?: (p: number) => void }) => uploadMusic(v.file, v.note, v.onProgress),
    onSuccess: reload,
  });
}

export function useMusicNote() {
  const reload = useReload(keys.library.music);
  return useMutation({ mutationFn: (v: { name: string; note: string }) => setMusicNote(v.name, v.note), onSuccess: reload });
}

export function useDeleteMusic() {
  const reload = useReload(keys.library.music);
  return useMutation({ mutationFn: (name: string) => deleteMusic(name), onSettled: reload });
}

export function useSetVoice() {
  const reload = useReload(keys.library.voices);
  return useMutation({ mutationFn: (v: { voice: string; provider: string }) => setTtsVoice(v.voice, v.provider), onSuccess: reload });
}

export const useFreeVram = () => useMutation({ mutationFn: freeVram });

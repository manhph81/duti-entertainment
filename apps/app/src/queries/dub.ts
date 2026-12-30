// Lồng tiếng truyện (ADR-0059): the job's source.json / lines.json for its step panels, and the story-dub jobs of the list.
// The keys sit under 'jobs' (keys.jobs.all): a job change or the end of a task (TaskLogHost) reads them again; `v` is
// what changes when the step is made again (the step's updated time), so the new file is asked for at once.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  dubLines, dubSource, lyricSource, lyricWords, redoMusicLyric, saveLyricStyle, saveLyricWords, setDubMusic,
} from '@/api/dub';
import type { DubMusicBody, MusicLyricStyleEditBody, MusicLyricWordsEditBody } from '@/api/types';
import { useJobs } from './jobs';
import { keys } from './keys';

export const useDubSource = (id: string, v?: string | number | null) =>
  useQuery({ queryKey: keys.jobs.dubSource(id, v), queryFn: () => dubSource(id), enabled: !!id });

export const useDubLines = (id: string, v?: string | number | null) =>
  useQuery({ queryKey: keys.jobs.dubLines(id, v), queryFn: () => dubLines(id), enabled: !!id });

/** the newest 200 jobs (one page, the API's largest), story-dub ones kept by the screen (lib/dub dubCards) */
export const DUB_LIST = { size: 200 } as const;
export const useDubJobs = () => useJobs(DUB_LIST);

/** ADR-0061: đổi nhạc nền → the job's page / lists read again (render "chưa làm") */
export function useSetDubMusic(id: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (body: DubMusicBody) => setDubMusic(id, body), onSettled: () => qc.invalidateQueries({ queryKey: keys.jobs.all }) });
}

/** ADR-0065: what the "source" step of a music-lyric job prepared */
export const useLyricSource = (id: string, v?: string | number | null) =>
  useQuery({ queryKey: keys.jobs.lyricSource(id, v), queryFn: () => lyricSource(id), enabled: !!id && typeof window !== 'undefined' });

/** ADR-0065: the timed lines of a music-lyric job */
export const useLyricWords = (id: string, v?: string | number | null) =>
  useQuery({ queryKey: keys.jobs.lyricWords(id, v), queryFn: () => lyricWords(id), enabled: !!id && typeof window !== 'undefined' });

/** a change of a music-lyric job → its page, its files and the lists read again */
function useLyricChange<V>(mutationFn: (v: V) => Promise<{ reply: string }>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn, onSettled: () => qc.invalidateQueries({ queryKey: keys.jobs.all }) });
}

export const useRedoLyric = (id: string) => useLyricChange((stage: string) => redoMusicLyric(id, stage));
export const useSaveLyricWords = (id: string) => useLyricChange((body: MusicLyricWordsEditBody) => saveLyricWords(id, body));
export const useSaveLyricStyle = (id: string) => useLyricChange((body: MusicLyricStyleEditBody) => saveLyricStyle(id, body));

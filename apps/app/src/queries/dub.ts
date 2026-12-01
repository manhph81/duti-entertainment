// Lồng tiếng truyện (ADR-0059): the job's source.json / lines.json for its step panels, and the story-dub jobs of the list.
// The keys sit under 'jobs' (keys.jobs.all): a job change or the end of a task (TaskLogHost) reads them again; `v` is
// what changes when the step is made again (the step's updated time), so the new file is asked for at once.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { dubLines, dubSource, setDubMusic } from '@/api/dub';
import type { DubMusicBody } from '@/api/types';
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

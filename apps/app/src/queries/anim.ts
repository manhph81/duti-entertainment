// Làm hoạt hình 2D: the overview (polls while a cartoon job / an anim_* task runs — AnimView POLL_MS), one episode
// (polls while the runner / a task works on it, so the edit lock lifts by itself), and the actions.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  animEpisode, animOverview, animSheetAnswer, animSheetPrompt, clearPromptDir, createAnimSeries, editAnimCard, fsDirs, promptDir, saveAnimLines,
  setPromptDir, setPuppet,
  type AnimJobBody, type AnimSeriesBody,
} from '@/api/anim';
import { createJob } from '@/api/jobs';
import type { AnimCardEdit, AnimLineEdit } from '@/api/types';
import { animBusy, episodeBusy } from '@/lib/anim';

import { POLL } from './intervals';
import { keys } from './keys';

export const useAnim = () => useQuery({
  queryKey: keys.anim.overview,
  queryFn: animOverview,
  refetchInterval: (q) => (animBusy(q.state.data) ? POLL.anim : false),
});

export const useAnimEpisode = (job: string) => useQuery({
  queryKey: keys.anim.episode(job),
  queryFn: () => animEpisode(job),
  enabled: !!job,
  refetchInterval: (q) => (q.state.data && episodeBusy(q.state.data) ? POLL.anim : false),
});

function useReloadAnim() {
  const qc = useQueryClient();
  return () => Promise.all([
    qc.invalidateQueries({ queryKey: keys.anim.all }),
    qc.invalidateQueries({ queryKey: keys.jobs.all }),
    qc.invalidateQueries({ queryKey: keys.series.all }),
  ]);
}

export function useSetPuppet() {
  const reload = useReloadAnim();
  return useMutation({
    mutationFn: (a: { pid: string; voice: string | null; voice_en?: string; approve?: boolean }) =>
      setPuppet(a.pid, { voice: a.voice, approve: !!a.approve, ...(a.voice_en !== undefined ? { voice_en: a.voice_en } : {}) }),
    onSuccess: () => reload(),
  });
}

export const useSheetPrompt = () => useMutation({ mutationFn: (a: { name: string; note: string }) => animSheetPrompt(a.name, a.note) });

export function useSheetAnswer() {
  const reload = useReloadAnim();
  return useMutation({ mutationFn: (a: { name: string; text: string }) => animSheetAnswer(a.name, a.text), onSettled: () => reload() });
}

export function useNewAnim() {
  const reload = useReloadAnim();
  return useMutation({
    mutationFn: async (r: { kind: 'video'; body: AnimJobBody } | { kind: 'series'; body: AnimSeriesBody }) =>
      (r.kind === 'series' ? { kind: 'series' as const, ...(await createAnimSeries(r.body)) } : { kind: 'video' as const, ...(await createJob(r.body)) }),
    onSuccess: () => reload(),
  });
}

// ---- thư mục PROMPT chọn trên app (ADR-0035)
export const usePromptDir = () => useQuery({ queryKey: keys.anim.promptDir, queryFn: promptDir });

/** the folder picker: one folder's sub-folders (null = the starting points); only while the picker is open */
export const useFsDirs = (path: string | null, enabled: boolean) => useQuery({
  queryKey: keys.fs.dirs(path),
  queryFn: () => fsDirs(path),
  enabled,
  staleTime: 10_000,
});

export function useSetPromptDir() {
  const reload = useReloadAnim();
  return useMutation({
    mutationFn: (path: string | null) => (path ? setPromptDir(path) : clearPromptDir()),
    onSuccess: () => reload(),
  });
}

export function useEditAnimCard(job: string) {
  const reload = useReloadAnim();
  return useMutation({ mutationFn: (edit: AnimCardEdit) => editAnimCard(job, edit), onSuccess: () => reload() });
}

export function useSaveAnimLines(job: string) {
  const reload = useReloadAnim();
  return useMutation({ mutationFn: (lines: AnimLineEdit[]) => saveAnimLines(job, lines), onSuccess: () => reload() });
}

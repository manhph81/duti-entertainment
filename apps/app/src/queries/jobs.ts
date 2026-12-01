import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';

import {
  approvePublishAuto, getPublishAuto, stopPublishAuto,
  createJob, deleteJob, discardDraft, getJob, jobAction, jobFileText, listJobs, postCancel, postCheck, postRefresh, postReschedule, publishRelease,
  restoreVersion, saveStep, seriesAction, setCharacter, setJobAuto, setJobChannel, setJobEngine, setMusicLicence, stepImpact, stepVersions, youtubePlaylists,
} from '@/api/jobs';
import type {
  EnginePlan, JobActionBody, JobDetail, JobListParams, JobListResponse, MusicLicenceBody, NewJobBody, PostCheckBody, PostHistoryReply,
} from '@/api/types';

import { POLL } from './intervals';
import { keys } from './keys';

const FINISHED = new Set(['done', 'failed', 'cancelled']);
const inProgress = (d: JobListResponse | undefined) => !!d?.items.some((j) => !FINISHED.has(j.view));

/**
 * One page of jobs (server pagination, ADR-0034 §4): the table keeps the previous page while the next one loads
 * (no skeleton), the next page is fetched ahead, and the list polls only while a job on it is still in progress
 * (VideosView: every view but done / failed / cancelled).
 */
export function useJobs(p: JobListParams, opts: { poll?: number | false } = {}) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: keys.jobs.list(p),
    queryFn: () => listJobs(p),
    placeholderData: keepPreviousData,
    refetchInterval: opts.poll !== undefined ? opts.poll : (query) => (inProgress(query.state.data) ? POLL.videos : false),
  });
  const pages = q.data?.pages ?? 0;
  const page = p.page ?? 1;
  useEffect(() => {
    if (page < pages) {
      const next = { ...p, page: page + 1 };
      void qc.prefetchQuery({ queryKey: keys.jobs.list(next), queryFn: () => listJobs(next) });
    }
  }, [qc, p, page, pages]);
  return q;
}

/** Job counts per tab for the sidebar (old ui/js/app.js pollCounts: GET /api/jobs?size=1 every 15 s). */
export const useJobCounts = () =>
  useQuery({
    queryKey: keys.jobs.counts,
    queryFn: () => listJobs({ size: 1 }),
    select: (d) => d.counts,
    refetchInterval: POLL.counts,
  });

/**
 * One job (JobDrawer load()): every 5 s while it is not finished, every 3 s while a background task of it runs, and
 * once more after that task ends (new pictures / contact sheet show without F5).
 */
export function useJob(id: string) {
  const hadTasks = useRef(false);
  return useQuery({
    queryKey: keys.jobs.detail(id),
    queryFn: () => getJob(id),
    enabled: !!id && typeof window !== 'undefined',
    refetchInterval: (query) => {
      const d = query.state.data as JobDetail | undefined;
      if (!d) return false;
      const busy = (d.tasks ?? []).length > 0;
      const again = !FINISHED.has(d.card.view) || busy || hadTasks.current;
      hadTasks.current = busy;
      return again ? (busy ? POLL.jobTask : POLL.job) : false;
    },
  });
}

/** After any change to a job: its page, every list and the counts (the server is the truth, no optimistic update). */
function useRefreshJobs() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: keys.jobs.all });
}

/** POST /api/jobs/{id}/action — approve, pick, feedback, resume, pause, cancel, fix… */
export function useJobAction(id: string) {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (body: JobActionBody) => jobAction(id, body), onSettled: refresh });
}

export function useCreateJob() {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (body: NewJobBody) => createJob(body), onSuccess: refresh });
}

export function useDeleteJob() {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (id: string) => deleteJob(id), onSettled: refresh });
}

export function useSetAuto(id: string) {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (on: boolean) => setJobAuto(id, on), onSettled: refresh });
}

export function useRelease(id: string) {
  const refresh = useRefreshJobs();
  return useMutation({
    mutationFn: (kind: 'publish' | 'discard') => (kind === 'publish' ? publishRelease(id) : discardDraft(id)),
    onSettled: refresh,
  });
}

export function useSeriesAction() {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (v: { sid: string; action: string }) => seriesAction(v.sid, v.action), onSettled: refresh });
}

// ---- step edit / versions (the editor checks with a dry run; only a real save refreshes the job)
export function useSaveStep(id: string) {
  const refresh = useRefreshJobs();
  return useMutation({
    mutationFn: (v: { stage: string; data: Record<string, unknown> | string; dryRun?: boolean }) => saveStep(id, v.stage, v.data, v.dryRun),
    onSuccess: (_r, v) => { if (!v.dryRun) void refresh(); },
  });
}

export const useStepVersions = (id: string, stage: string, enabled: boolean) =>
  useQuery({ queryKey: keys.jobs.versions(id, stage), queryFn: () => stepVersions(id, stage), enabled });

/** a version file and the current one, as text (the compare view) */
export const useFileText = (id: string, rel: string, enabled: boolean) =>
  useQuery({ queryKey: keys.jobs.file(id, rel), queryFn: () => jobFileText(id, rel), enabled, staleTime: 0, gcTime: 0 });

export const useStepImpact = (id: string, stage: string) => useMutation({ mutationFn: () => stepImpact(id, stage) });

export function useRestoreVersion(id: string, stage: string) {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (vid: string) => restoreVersion(id, stage, vid), onSettled: refresh });
}

// ---- channel / character / engine of one job
export function useSetJobChannel(id: string) {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (v: { channel: string | null; redo?: boolean }) => setJobChannel(id, v.channel, v.redo), onSuccess: refresh });
}

export function useSetCharacter(id: string) {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (preset: string | null) => setCharacter(id, preset), onSuccess: refresh });
}

export function useSetJobEngine(id: string) {
  const refresh = useRefreshJobs();
  return useMutation({ mutationFn: (body: EnginePlan) => setJobEngine(id, body), onSuccess: refresh });
}

// ---- Đăng bài: the check is a query keyed by what is picked, so a late answer of an older choice never wins
export function usePostCheck(id: string, body: PostCheckBody | null, enabled: boolean) {
  return useQuery({
    queryKey: keys.jobs.post(id, body),
    queryFn: () => postCheck(id, body ?? {}),
    enabled,
    placeholderData: keepPreviousData,
    retry: false,
    refetchInterval: (q) => ((q.state.data?.history ?? []).some((p) => ['processing', 'inbox'].includes(p.state)) ? POLL.postWaiting : false),
  });
}

export const usePlaylists = (job: string, enabled: boolean) =>
  useQuery({ queryKey: keys.publish.playlists(job), queryFn: () => youtubePlaylists(job), enabled, retry: false, staleTime: 5 * 60_000, select: (d) => d.items });

/** refresh / cancel / reschedule a post, save the music licence: the dialog's check is asked again after each */
export function usePostAct(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { kind: 'refresh' } | { kind: 'cancel'; pid: string } | { kind: 'reschedule'; pid: string; at: string } | { kind: 'licence'; body: MusicLicenceBody }) =>
      v.kind === 'refresh' ? postRefresh(id) : v.kind === 'cancel' ? postCancel(id, v.pid)
        : v.kind === 'reschedule' ? postReschedule(id, v.pid, v.at) : setMusicLicence(id, v.body).then(() => ({ history: [] }) as PostHistoryReply),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.jobs.postAll(id) }),
  });
}

// ---- tự đăng chọn lúc tạo (ADR-0036): polled like the job (JobDrawer rhythm) until the posting task is given
export const usePublishAuto = (id: string) => useQuery({
  queryKey: keys.jobs.publishAuto(id),
  queryFn: () => getPublishAuto(id),
  enabled: !!id,
  refetchInterval: (q) => (q.state.data?.enabled && !['started', 'blocked', 'off'].includes(q.state.data.state ?? '') ? POLL.job : false),
});

export function usePublishAutoAct(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (kind: 'approve' | 'stop') => (kind === 'approve' ? approvePublishAuto(id) : stopPublishAuto(id)),
    onSuccess: (v) => qc.setQueryData(keys.jobs.publishAuto(id), v),
  });
}

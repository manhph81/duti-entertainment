// Series: list (+ estimate), one series (polled while it plans / runs / waits on the agent), plan edit, actions,
// agent-chat answer, auto-publish (PB8).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  createSeries, getSeries, getSeriesPublish, listSeries, outlineSkill, type OutlineSkill, saveSeriesPlan, seriesAction, seriesPlanAnswer, seriesPublishAct,
  setSeriesPublish,
} from '@/api/series';
import type { SeriesActionBody, SeriesPlanBody, SeriesPublishBody } from '@/api/types';
import { seriesPoll } from '@/lib/series';

import { POLL } from './intervals';
import { keys } from './keys';

/** the whole list response (items + estimate) — the channel page uses useSeriesList (items only) */
export const useSeriesPage = (channel = '') =>
  useQuery({ queryKey: keys.series.list(channel), queryFn: () => listSeries(channel || undefined) });

export const useSeries = (sid: string) =>
  useQuery({
    queryKey: keys.series.detail(sid), queryFn: () => getSeries(sid), enabled: !!sid,
    refetchInterval: (q) => seriesPoll(q.state.data),
  });

export const useSeriesPublish = (sid: string) =>
  useQuery({
    queryKey: keys.series.publish(sid), queryFn: () => getSeriesPublish(sid), enabled: !!sid,
    refetchInterval: (q) => (q.state.data?.on ? POLL.seriesPublish : false),
  });

/** the skill shown by "Xem prompt mẫu" of the outline box — read when the window opens, kept (it changes with the code) */
export const useOutlineSkill = (which: OutlineSkill, open: boolean) =>
  useQuery({ queryKey: keys.series.skill(which), queryFn: () => outlineSkill(which), enabled: open, staleTime: Infinity });

function useReloadSeries() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: keys.series.all });
}

export function useCreateSeries() {
  const reload = useReloadSeries();
  return useMutation({ mutationFn: createSeries, onSuccess: reload });
}

export function useSeriesAct(sid: string) {
  const reload = useReloadSeries();
  return useMutation({ mutationFn: (body: SeriesActionBody) => seriesAction(sid, body), onSettled: reload });
}

export function useSavePlan(sid: string) {
  const reload = useReloadSeries();
  return useMutation({ mutationFn: (body: SeriesPlanBody) => saveSeriesPlan(sid, body), onSettled: reload });
}

export function usePlanAnswer(sid: string) {
  const reload = useReloadSeries();
  return useMutation({ mutationFn: (text: string) => seriesPlanAnswer(sid, text), onSettled: reload });
}

/** Tự đăng các tập ticked in a create form (ADR-0036 §3): turned on right after the series is made */
export function useEnableSeriesPublish() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { sid: string; body: SeriesPublishBody }) => setSeriesPublish(a.sid, a.body),
    onSuccess: (v, a) => qc.setQueryData(keys.series.publish(a.sid), v),
  });
}

export function useSetSeriesPublish(sid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SeriesPublishBody) => setSeriesPublish(sid, body),
    onSuccess: (v) => qc.setQueryData(keys.series.publish(sid), v),
  });
}

export function useSeriesPublishAct(sid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { action: string; n: number | null }) => seriesPublishAct(sid, v.action, v.n),
    onSuccess: (v) => qc.setQueryData(keys.series.publish(sid), v),
  });
}

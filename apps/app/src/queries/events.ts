import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef } from 'react';

import { cancelTask, getTaskLog, listEvents, listTasks, startTask, type TaskParams } from '@/api/events';
import type { EventParams } from '@/api/types';

import { POLL } from './intervals';
import { keys } from './keys';

/** GET /api/events — `poll` = ms or false (Dashboard 10 s, Queue 5 s while something is active). */
export const useEvents = (p: EventParams, poll: number | false = false) =>
  useQuery({ queryKey: keys.events(p), queryFn: () => listEvents(p), refetchInterval: poll });

export const useTasks = (limit = 20, poll: number | false = false) =>
  useQuery({ queryKey: keys.tasks.list(limit), queryFn: () => listTasks(limit), refetchInterval: poll });

/** POST /api/tasks — then the task list + the job pages know about it. */
export function useStartTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { kind: string; params: TaskParams }) => startTask(v.kind, v.params),
    onSettled: () => Promise.all([qc.invalidateQueries({ queryKey: keys.tasks.all }), qc.invalidateQueries({ queryKey: keys.jobs.all })]),
  });
}

export function useCancelTask() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: number) => cancelTask(id), onSettled: () => qc.invalidateQueries({ queryKey: keys.tasks.all }) });
}

const TASK_OVER = new Set(['done', 'failed', 'cancelled', 'interrupted']);

/**
 * The live log of one task (TaskLog.js): polls GET /api/tasks/{id}?since every second, appending the new bytes, until
 * the task is over. The text accumulates in a ref of the hook (one task per open window).
 */
export function useTaskLog(id: number | null) {
  const acc = useRef({ id: -1, text: '', since: 0 });
  return useQuery({
    queryKey: keys.tasks.log(id ?? -1),
    enabled: id !== null,
    gcTime: 0,
    queryFn: async () => {
      if (acc.current.id !== id) acc.current = { id: id ?? -1, text: '', since: 0 };
      const r = await getTaskLog(id ?? -1, acc.current.since);
      acc.current.text += r.log;
      acc.current.since = r.next;
      return { task: r.task, text: acc.current.text, over: TASK_OVER.has(r.task.state) };
    },
    refetchInterval: (q) => (q.state.data?.over ? false : POLL.taskLog),
  });
}

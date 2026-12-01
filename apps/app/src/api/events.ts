import { get, send } from './client';
import type { EventParams, EventRow, TaskListResponse, TaskLogResponse, TaskRow } from './types';

/** GET /api/events?limit&job — the runner's event log, newest first. */
export const listEvents = (p: EventParams = {}) => get<EventRow[]>('/events', { limit: p.limit, job: p.job });

/** GET /api/tasks?limit — recent background tasks. */
export const listTasks = (limit = 20) => get<TaskListResponse>('/tasks', { limit });

/** GET /api/tasks/{id}?since — the task + its log from byte `since`. */
export const getTaskLog = (id: number, since = 0) => get<TaskLogResponse>(`/tasks/${id}`, { since });

/** POST /api/tasks {kind, params}: the server builds the command from a whitelist (never a shell line from here). */
/** task params: strings, except the publish task's privacy / edits maps (NewTask.params is a dict) */
export type TaskParams = Record<string, string | Record<string, unknown>>;

export const startTask = (kind: string, params: TaskParams = {}) => send<TaskRow>('post', '/tasks', { kind, params });

export const cancelTask = (id: number) => send<TaskRow>('post', `/tasks/${id}/cancel`);

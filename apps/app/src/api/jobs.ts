import { get, getText, send } from './client';
import type {
  AutoPublishView, CreateJobReply, EnginePlan, JobActionBody, JobChannelReply, JobDetail, JobListParams, JobListResponse, MusicLicenceBody, NewJobBody,
  Playlist, PostCheck, PostCheckBody, PostHistoryReply, ReplyResponse, StepCheck, StepImpact, StepVersion,
} from './types';

const enc = encodeURIComponent;

/** GET /api/jobs?view&q&page&size&series&channel — `view=all` is the default, not sent (same URLs as the old UI). */
export const listJobs = (p: JobListParams = {}) =>
  get<JobListResponse>('/jobs', { ...p, view: p.view === 'all' ? undefined : p.view });

/** GET /api/jobs/{id} — card, stages, artifacts, files, events, tasks of one job. */
export const getJob = (id: string) => get<JobDetail>(`/jobs/${enc(id)}`);

/** POST /api/jobs (same as LINE "video <chủ đề> | <đối tượng> | <giây>"). */
export const createJob = (body: NewJobBody) => send<CreateJobReply>('post', '/jobs', body);

/** POST /api/jobs/{id}/action → façade handle() shared with LINE (AGENTS.md rule 10). */
export const jobAction = (id: string, body: JobActionBody) => send<ReplyResponse>('post', `/jobs/${enc(id)}/action`, body);

/** DELETE /api/jobs/{id} → the folder goes to projects/_trash/. */
export const deleteJob = (id: string) => send<{ trashed: string }>('delete', `/jobs/${enc(id)}`);

/** PUT /api/jobs/{id}/auto — tự duyệt on / off. */
export const setJobAuto = (id: string, on: boolean) => send<ReplyResponse>('put', `/jobs/${enc(id)}/auto`, { on });

/** Bản nháp → bản phát hành / huỷ nháp (studio/releases.py). */
export const publishRelease = (id: string) => send<{ current: number }>('post', `/jobs/${enc(id)}/publish`);
export const discardDraft = (id: string) => send<{ current: number }>('post', `/jobs/${enc(id)}/discard`);

/** Episode of a series: pause / resume the whole series from the job page. */
export const seriesAction = (sid: string, action: string) => send<ReplyResponse>('post', `/series/${enc(sid)}/action`, { action });

// ---- one step: edit (dry run = check), impact, versions, restore (docs/STEP-EDIT-PLAN.md E2)
const step = (id: string, stage: string) => `/jobs/${enc(id)}/steps/${enc(stage)}`;
export const saveStep = (id: string, stage: string, data: Record<string, unknown> | string, dryRun = false) =>
  send<StepCheck>('put', step(id, stage), { data, dry_run: dryRun });
export const stepImpact = (id: string, stage: string, change: 'structure' | 'text' = 'structure') =>
  get<StepImpact>(`${step(id, stage)}/impact`, { change });
export const stepVersions = (id: string, stage: string) => get<StepVersion[]>(`${step(id, stage)}/versions`);
export const restoreVersion = (id: string, stage: string, vid: string) => send<StepCheck>('post', `${step(id, stage)}/versions/${enc(vid)}/restore`);
/** a file of the job as text (the version compare); '' when it is not there */
export const jobFileText = (id: string, rel: string) =>
  getText(`/jobs/${enc(id)}/file/${rel.split('/').map(enc).join('/')}`).catch(() => '');

// ---- the job's channel / character / engine & model
export const setJobChannel = (id: string, channel: string | null, redo = false) =>
  send<JobChannelReply>('put', `/jobs/${enc(id)}/channel`, { channel: channel || null, redo });
export const setCharacter = (id: string, preset: string | null) =>
  send<{ character: { name: string } | null }>('put', `/jobs/${enc(id)}/character`, { preset: preset || null });
export const setJobEngine = (id: string, body: EnginePlan) => send<unknown>('put', `/jobs/${enc(id)}/engine`, body);

// ---- Đăng bài (docs/PUBLISH-PLAN.md §6): check what would be sent; posting itself = task "publish"
export const postCheck = (id: string, body: PostCheckBody = {}) => send<PostCheck>('post', `/jobs/${enc(id)}/post/check`, body);
export const postRefresh = (id: string) => send<PostHistoryReply>('post', `/jobs/${enc(id)}/post/refresh`);
export const postCancel = (id: string, pid: string) => send<PostHistoryReply>('post', `/jobs/${enc(id)}/post/${enc(pid)}/cancel`);
export const postReschedule = (id: string, pid: string, at: string) =>
  send<PostHistoryReply>('post', `/jobs/${enc(id)}/post/${enc(pid)}/reschedule`, { at });
export const setMusicLicence = (id: string, body: MusicLicenceBody) => send<unknown>('put', `/jobs/${enc(id)}/music-licence`, body);
export const youtubePlaylists = (job: string) => get<{ items: Playlist[] }>('/publish/youtube/playlists', { job });

// ---- tự đăng chọn lúc tạo (ADR-0036): state on the job page, "Duyệt & đăng", turn off
export const getPublishAuto = (id: string) => get<AutoPublishView>(`/jobs/${encodeURIComponent(id)}/publish-auto`);
export const approvePublishAuto = (id: string) => send<AutoPublishView>('post', `/jobs/${encodeURIComponent(id)}/publish-auto/approve`);
export const stopPublishAuto = (id: string) => send<AutoPublishView>('delete', `/jobs/${encodeURIComponent(id)}/publish-auto`);

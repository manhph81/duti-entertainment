// Polling rhythm kept from the old UI (ADR-0034 §2) — the only place these numbers live.
export const POLL = {
  /** ui/js/app.js STATUS_EVERY_MS */
  status: 5_000,
  /** ui/js/app.js COUNTS_EVERY_MS */
  counts: 15_000,
  /** DashboardView: jobs + events */
  dashboard: 10_000,
  /** VideosView POLL_MS — only while something on the page is still in progress */
  videos: 10_000,
  /** QueueView POLL_MS — only while a job or a task is active */
  queue: 5_000,
  /** JobDrawer POLL_MS — while the job is not finished */
  job: 5_000,
  /** JobDrawer: while a background task of the job runs (assets / render) */
  jobTask: 3_000,
  /** TaskLog: the open log window */
  taskLog: 1_000,
  /** screens waiting on a background task (series_plan, LoRA, beat…) */
  task: 5_000,
  /** SeriesView POLL_MS: planning / approved (runner makes episode 1) */
  series: 3_000,
  /** SeriesView: episodes being made */
  seriesRunning: 5_000,
  /** SeriesView: waiting on the agent chat */
  seriesAgent: 10_000,
  /** SeriesView: auto-publish states change on their own */
  seriesPublish: 30_000,
  /** PublishDialog POLL_MS: a post still processing / waiting in the TikTok inbox */
  postWaiting: 30_000,
  /** AnimView POLL_MS: a cartoon job / an anim_* task running */
  anim: 4_000,
  /** BeatView POLL_MS: a song downloading / separating, the tool installing */
  beat: 3_000,
  /** Karaoke POLL_MS: lyrics being made; a take scoring (POLL_MS x 2 when the page reopens) */
  karaoke: 2_000,
  /** ScoreModal POLL_MS: the score of the take just sung */
  score: 1_500,
} as const;

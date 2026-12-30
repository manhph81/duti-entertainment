// Response shapes of /api that have no JSON Schema in the contracts yet (the bff returns dicts): written by hand from
// services/bff, only the fields the app reads. Request bodies + artifacts come from types.gen.ts (tools/app_types.py).
import type { AssetProgress } from '@/lib/progress';

import type { Brief, DubOptionsBody, EnginePlanBody, MusicLicenceBody, NewJobBody, PostCheckBody } from './types.gen';

export type { NewJobBody, JobActionBody, PublishAutoBody } from './types.gen';
/** lồng tiếng truyện (ADR-0059): projects/<job>/source.json · lines.json */
export type { DubLines, DubMusicBody, DubOptionsBody, Source as DubSource } from './types.gen';
export type { MusicLyricStyleEditBody, MusicLyricWordsEditBody } from './types.gen';

/** Tabs of "Video của tôi" (services/bff/api.py TABS) + "all". */
export const JOB_VIEWS = ['all', 'running', 'pending', 'review', 'paused', 'done', 'failed', 'draft', 'cancelled'] as const;
export type JobView = (typeof JOB_VIEWS)[number];

/** GET /api/status (services/bff/api.py status()) — the shell reads a few fields; the rest stays opaque. */
export interface StatusResponse extends StatusExtra {
  time?: number;
  ui_version?: number;
  line_configured?: boolean;
  creative_mode?: string;
  quota?: { today?: number; limit?: number | null } | null;
  runner?: { busy?: boolean; job?: string | null; stage?: string | null; active?: number } | null;

  ollama?: { up?: boolean; disabled?: boolean; loaded?: string[] } | null;
  [key: string]: unknown;
}

/** GET /api/capabilities (ADR-0011 layer 4). */
/** GET /api/config/claude-api — Claude API on / off + budget (ADR-0013, PLAN G8.6); never the key itself */
export interface ClaudeApiStatus {
  enabled: boolean;
  key_set: boolean;
  sdk: boolean;
  daily_budget_usd: number;
  monthly_budget_usd: number;
  spent_today_usd: number;
  spent_month_usd: number;
  left_today_usd: number;
  left_month_usd: number;
  default_model: string;
  models: Record<string, string>;
  /** the machine's Claude CLI wins: the API is not used on this machine */
  cli_first: boolean;
  set_by?: string | null;
  set_at?: string | null;
}

/** GET /api/workers — studio machines connected to hosting as media workers (ADR-0014, G8.7) */
export interface WorkersStatus {
  queue: string;
  online: boolean;
  workers: { identity: string; last_seen: number }[];
  updated_at: number | null;
  /** false where this process has the media models itself (the studio machine): no pill */
  needed: boolean;
}

export interface CapabilitiesResponse {
  profile: 'local' | 'hosted' | 'compose';
  capabilities: Record<string, { enabled: boolean; reason?: string; label?: string; description?: string; [key: string]: unknown }>;
  /** task kind → the capability it needs (kinds not listed need core.studio) */
  tasks?: Record<string, string>;
  warnings: string[];
}

/** One card of GET /api/jobs (services/bff/api.py job_card()). */
export interface JobCard {
  id: string;
  topic: string;
  audience: string | null;
  target_s: number | null;
  duration_s: number | null;
  view: Exclude<JobView, 'all'>;
  state: string | null;
  reason: string | null;
  stage: string | null;
  stage_status: string | null;
  done: number;
  total: number;
  who: string | null;
  has_final: boolean;
  qa_passed: boolean | null;
  thumbnail: string | null;
  character: string | null;
  files_v: string | number | null;
  auto_approve: boolean;
  progress?: AssetProgress | null;
  release?: { current: number | null; draft: number | null } | null;
  usage?: { calls: number; tokens: number; input_tokens: number; output_tokens: number; cost_usd: number | null; no_count: number } | null;
  timing?: { total_s: number; wait_s: number; work_s: number; done: boolean } | null;
  series: {
    id: string; n: number; total?: number; title?: string; state?: string;
    prev_job?: string | null; next_job?: string | null; warnings?: string[];
  } | null;
  channel: string | null;
  via: 'line' | 'local';
  created: number;
  updated: number;
  [key: string]: unknown;
}

/** GET /api/jobs — server pagination (ADR-0034 §4). */
export interface JobListResponse {
  items: JobCard[];
  total: number;
  page: number;
  pages: number;
  size: number;
  counts: Record<JobView, number>;
}

export interface JobListParams {
  view?: JobView;
  q?: string;
  page?: number;
  size?: number;
  series?: string;
  channel?: string;
}

// ---------------------------------------------------------------------------------------------- U1: job page, lists

/** GET /api/status — extra fields read by Dashboard / Create (services/bff/api.py status()). */
export interface StatusExtra {
  gates?: string[];
  gpu?: { name: string; mem_used_mb: number; mem_total_mb: number; util_pct: number } | null;
  tasks?: { running: unknown[]; queued: number } | null;
  /** public address (VS Code → Ports) */
  tunnel?: PublicUrlState | null;
  line_webhook?: LineWebhook | null;
  line_console?: string;
  /** studio work running outside this gateway (capability ops.machine) */
  orphans?: Orphan[];
}

/** GET / PUT /api/public-url */
export interface PublicUrlState {
  url: string | null;
  webhook: string | null;
  source: string | null;
  port: number | null;
  up: boolean;
  line_webhook?: LineWebhook | null;
  /** PUT with line=true: LINE's answer to setting the webhook */
  line?: { ok: boolean; error?: string } | null;
}

/** LINE's side of the webhook: the URL it calls + the "Use webhook" switch */
export interface LineWebhook {
  endpoint?: string | null;
  active?: boolean;
  matches?: boolean;
  error?: string;
  console?: string;
}

export interface Orphan {
  pid: number;
  kind: 'orphan' | 'manual' | string;
  what: string;
  job: string | null;
  etime: string;
  gpu: boolean;
  children?: string[];
}

/** GET /api/services (RPC services run by the gateway) */
export interface ServiceState {
  state?: 'up' | 'starting' | 'failed' | string;
  pid?: number | null;
  port?: number | null;
  restarts?: number;
}

/** what a creative step will really use (runner.engine_for) */
export interface EffectiveEngine {
  engine: string;
  model?: string | null;
  source?: string;
  model_source?: string;
}

/** config/studio.yaml → creative (PUT /api/config/creative) */
export interface CreativePlan {
  engine?: string;
  model?: string;
  claude_model?: string;
  fallback_models?: string[];
  stages?: Record<string, { engine?: string; model?: string; claude_model?: string }>;
}

/** A row of GET /api/events (runner event log). */
export interface EventRow {
  id: number;
  ts: number;
  job_id: string | null;
  kind: string;
  detail: string | null;
}

export interface EventParams {
  limit?: number;
  job?: string;
}

/** A background task (services/bff/tasks.py, saga OpsTask): GET /api/tasks items, GET /api/tasks/{id} → task. */
export interface TaskRow {
  id: number;
  kind: string;
  title: string;
  job_id: string | null;
  gpu: boolean;
  state: 'queued' | 'running' | 'done' | 'failed' | 'cancelled' | 'interrupted' | string;
  rc: number | null;
  note: string | null;
  created: number;
  started: number | null;
  ended: number | null;
  waiting?: { text: string; job?: string | null } | null;
}

export interface TaskListResponse {
  items: TaskRow[];
  kinds: Record<string, string>;
}

/** GET /api/tasks/{id}?since=… — the log from byte `since`, `next` = where to go on. */
export interface TaskLogResponse {
  task: TaskRow;
  log: string;
  next: number;
}

/** One pipeline stage of a job (GET /api/jobs/{id} → stages). */
export interface StageRow {
  stage: string;
  status: 'completed' | 'awaiting_human' | 'in_progress' | 'failed' | 'paused' | string | null;
  by?: string | null;
  gate?: boolean;
  approved?: boolean;
  updated?: string | null;
  feedback?: string | null;
  reason?: string | null;
  engine?: { engine: string; model?: string; at?: string } | null;
  planned?: { engine: string; model?: string } | string | null;
  versions?: number;
}

/** GET /api/jobs/{id} → release (studio/releases.py). */
export interface ReleaseInfo {
  current: number | null;
  releases: { v: number; at: string; by: string; note: string }[];
  draft: { v: number; from: number } | null;
  all_done: boolean;
  left: string[];
  video?: string | null;
}

/** A failure in words (bff _failure): label, failed checks, hints, ways out (studio/fixes.py). */
export interface FailureInfo {
  label: string;
  lines: string[];
  hints: string[];
  fixes: { id: string; label: string; cost: string; time: string; effect: string; recommended?: boolean; button?: string }[];
}

/** Why a queued job waits (runner.queue_info). */
export interface QueueInfo {
  next?: string | null;
  agent?: boolean;
  blocked?: 'task' | 'orphan' | 'gpu' | string | null;
  busy?: { job: string; stage?: string | null } | null;
  ahead?: string[];
}

export interface ScriptSection {
  id: string;
  kind: string;
  start_s: number;
  end_s: number;
  narration: string;
  subtitle_text?: string;
  on_screen_text?: string;
  curiosity_beat?: boolean;
}

export interface SceneRow {
  id: string;
  section_id?: string;
  start_s: number;
  end_s: number;
  visual_type: string;
  description: string;
  prompt?: string;
  image?: string | null;
}

/** GET /api/jobs/{id} (services/bff/api.py job_detail) — only the fields the app reads. */
export interface JobDetail {
  /** sườn kịch bản & nhân vật typed on Tạo video (ADR-0048); absent when none */
  outline?: string;
  card: JobCard;
  store: { state: string; reason: string | null; updated: number } | null;
  stages: StageRow[];
  agent: { stage: string; prompt: string } | null;
  release: ReleaseInfo | null;
  failure: FailureInfo | null;
  queue: QueueInfo | null;
  brief: { topic?: string; audience?: string; duration_s?: number; goal?: string; tone?: string; platforms?: string[]; pipeline?: string;
    /** story-dub (ADR-0059): frame + the video and how it is used */
    aspect?: string; dub?: Brief['dub'] } | null;
  research: { facts?: { id: string; claim_vi: string; caveats?: string; source?: { citation?: string; url?: string } }[]; avoid?: { claim: string }[] } | null;
  proposal: { concept_options: { id: string; title: string; hook: string }[]; selected_concept?: string | null; approval?: { status: string; notes?: string } | null } | null;
  script: { title?: string; duration_s?: number; voice_direction?: string; sections: ScriptSection[] } | null;
  qa_script: { score: number; min_score?: number; passed: boolean; issues: { level: string; message: string }[] } | null;
  qa_captions: { passed: boolean; issues: string[]; warnings?: string[] } | null;
  scene_plan: { style_bible?: { look?: string; palette?: string; characters?: { name: string; description: string }[] }; scenes: SceneRow[] } | null;
  assets: {
    complete: boolean;
    missing?: string[];
    voice?: { provider: string; voice: string; sections: { section_id: string; file: string; duration_s: number; estimated_s: number }[] } | null;
    music?: { file: string; duration_s: number; source: string } | null;
  } | null;
  asset_status: AssetStatus | null;
  /** projects/<job>/engine_plan.json: the job's own engine & model ({} = the defaults of Trạng thái) */
  engine_plan?: EnginePlan | null;
  speaking_rate?: number | null;
  ai_image_min?: number | null;
  voice_options?: { id: string; label: string }[];
  render: { passed: boolean; checks: { name: string; pass: boolean; warn?: boolean; value: string }[] } | null;
  captions: string | null;
  summaries: Record<string, string> | null;
  /** preset = library/characters/<id> the job uses */
  character: { name: string; description?: string; preset?: string } | null;
  files_v: string | number | null;
  files: { final?: string; contact_sheet?: string; music?: string } | null;
  /** music of the job can be picked from the library (bff _music_pick) */
  music_pick?: { mode: 'choose' | 'switch' | string; need_s?: number | null } | null;
  music_ai?: boolean | null;
  events: EventRow[];
  tasks: TaskRow[];
}

/** POST /api/jobs → the new job + what the bot would answer on LINE. */
export interface CreateJobReply {
  job: string;
  reply: string;
  notes: string[];
}

/** Actions on a job answer like LINE does. */
export interface ReplyResponse {
  reply: string;
  [key: string]: unknown;
}

/** GET /api/channels (hồ sơ kênh). */
export interface ChannelDefaults {
  audience?: string;
  duration_s?: number;
  character?: string;
  music?: string;
  music_track?: string;
  auto_approve?: boolean;
}

/** library/channels/<id>/channel.json (schemas/channel.schema.json) as GET /api/channels lists it. */
export interface ChannelSummary {
  id: string;
  name?: string;
  handle?: string;
  draft?: boolean;
  error?: string;
  audience?: string;
  voice?: { tone?: string; words_use?: string[]; words_never?: string[]; never_claim?: string[]; cta?: string };
  visual?: { look?: string; palette?: string };
  tts_voice?: string | null;
  hashtags?: string[];
  notes?: string;
  defaults?: ChannelDefaults;
  /** Dành cho trẻ em (ADR-0053 K5): YouTube selfDeclaredMadeForKids — only its owner turns it on */
  made_for_kids?: boolean;
}

/** PUT /api/channels/{cid} {profile} — the form's fields (the API trims + validates). */
export type ChannelProfile = Omit<ChannelSummary, 'id' | 'draft' | 'error'>;

export interface ChannelLearnings {
  file: string;
  entries: string[];
  shared: number;
}

/** GET /api/publish/accounts[?channel] — names and states only, never a key or a token. */
export interface PublishAccount {
  label: string;
  connected: boolean;
  account?: { name?: string; [k: string]: unknown } | null;
  app: boolean;
  missing: string[];
  last?: { ok: boolean; message?: string } | null;
  page_id?: string | null;
}

export interface PublishAccounts {
  platforms: Record<string, PublishAccount>;
  tiktok_mode?: string;
  channel: string | null;
  studio?: Record<string, { connected: boolean; account?: { name?: string } | null }>;
}

/** GET /api/publish/guide — docs/PUBLISH-SETUP.md + what this machine lacks (names / states / public address only). */
export interface PublishGuide {
  markdown: string;
  status: Record<string, PublishAccount>;
  tiktok_mode?: string;
  public_url: string | null;
  public_port?: number | null;
  redirects: { youtube?: string; facebook?: string; tiktok?: string };
  site_files: string[];
}

/** settings of a series (libs/contracts/series.py check_settings). */
export interface SeriesSettings {
  episodes: number;
  mode?: 'facts' | 'story' | 'lesson' | 'values';                              // lesson / values: cartoon only (ADR-0053 K6)
  lesson_kind?: 'letters' | 'numbers' | 'math' | 'recognize' | null;
  duration_s: number;
  audience?: string;
  character?: string | null;
  voice?: string | null;
  channel?: string | null;
  music?: string | null;
  engine?: string | null;
  model?: string | null;
  claude_model?: string | null;
  fallback_models?: string[];
  auto_approve?: boolean;
  review_plan?: boolean;
  max_tokens?: number | null;
  auto_retry?: number;
  on_fail?: 'pause' | 'skip';
  pipeline?: string;
  cast?: string[];
  aspect?: string | null;
  [k: string]: unknown;
}

/** GET /api/series — one row of the list (series_card). */
export interface SeriesRow {
  id: string;
  title?: string | null;
  theme: string;
  hashtag?: string | null;
  state: string;
  settings: SeriesSettings;
  created: string;
  updated?: string | null;
  episodes: number;
  done: number;
  issues: number;
  approved_by?: string | null;
}

/** "N tập × ~11 phút": averages of finished jobs (series_estimate). */
export interface SeriesEstimate {
  work_s: number;
  tokens: number;
  jobs: number;
  limit: number | null;
}

export interface SeriesEpisode {
  n: number;
  title: string;
  question?: string;
  angle: string;
  fact_ids?: string[];
  beats?: string[];
  /** lesson course (ADR-0053 K6): what this lesson teaches */
  lesson?: { goal: string; items: string[] } | null;
  recap?: string;
  open_loop?: string;
  status?: 'planned' | 'created' | 'running' | 'done' | 'failed' | 'skipped' | string;
  job?: string | null;
  retries?: number;
}

export interface SeriesAdvice {
  id: string;
  text: string;
  fix: string;
}

/** series.json */
export interface SeriesData {
  id: string;
  theme: string;
  title?: string | null;
  hashtag?: string | null;
  outline?: string | null;
  state: string;
  settings: SeriesSettings;
  episodes: SeriesEpisode[];
  plan_issues?: string[];
  plan_warnings?: string[];
  plan_advice?: SeriesAdvice[];
  created: string;
  updated?: string | null;
}

export interface SeriesFact {
  id: string;
  claim_vi: string;
  source?: { citation?: string; url?: string };
}

export interface StoryCharacter {
  name: string;
  role: string;
  traits: string;
  want?: string;
  look: string;
  outfit?: string;
}

export interface StoryBible {
  logline: string;
  genre: string;
  tone: string;
  setting: string;
  characters: StoryCharacter[];
  rules?: string[];
  ending: string;
}

/** an episode's job on the series page (a part of job_card) */
export interface SeriesJob {
  view: string;
  state: string;
  stage: string | null;
  done: number;
  total: number;
  thumbnail?: string | null;
  files_v?: number | string | null;
  duration_s?: number | null;
  progress?: JobCard['progress'];
  timing?: JobCard['timing'];
  usage?: JobCard['usage'];
}

export interface SeriesTotals {
  work_s: number;
  total_s: number;
  tokens: number;
  cost_usd: number | null;
  left_s: number | null;
  done: number;
  episodes: number;
}

/** GET /api/series/{sid} */
export interface SeriesDetail {
  series: SeriesData;
  card: SeriesRow;
  research: { facts?: SeriesFact[] } | null;
  story: StoryBible | null;
  advice_rev: string;
  tasks: { id: number; kind: string; title: string; state: string }[];
  jobs: Record<string, SeriesJob>;
  usage: { calls?: number; tokens?: number; cost_usd?: number | null } | null;
  estimate: SeriesEstimate;
  totals: SeriesTotals;
  link_warnings: { job: string; text: string }[];
  music_label: string;
  channel: { id: string | null; name: string | null; own: boolean };
  plan_chat: { agent_prompt: string; answer_file: string } | null;
  agent_chat: { prompt: string; waiting: { job: string; stage: string }[] } | null;
  runner_busy: { job: string; stage: string | null } | null;
  budget: { max_tokens: number | null; used: number; left: number | null };
}

/** POST /api/series */
export interface NewSeriesBody {
  theme: string;
  outline: string | null;
  mode: 'facts' | 'story';
  episodes: number;
  duration: number;
  audience: string | null;
  character: string | null;
  channel: string | null;
  voice: string | null;
  music: 'ai' | 'library' | null;
  music_track: string | null;
  engine: string | null;
  model: string | null;
  claude_model: string | null;
  fallback_models: string[];
  auto_approve: boolean;
  review_plan: boolean;
  max_tokens: number | null;
  auto_retry: number;
  on_fail: 'pause' | 'skip';
}

/** PUT /api/series/{sid}/plan — episodes from the first one not made yet */
export interface SeriesPlanBody {
  title: string;
  hashtag: string;
  episodes: {
    title: string; question: string; angle: string; recap: string; open_loop: string; fact_ids: string[]; beats: string[];
    lesson?: { goal: string; items: string[] };                                // lesson course (ADR-0053 K6)
  }[];
}

/** POST /api/series/{sid}/action */
export interface SeriesActionBody {
  action: string;
  [k: string]: unknown;
}

export interface SeriesActionResult {
  series: SeriesData;
  card: SeriesRow;
  task?: TaskRow | null;
  reply?: string;
}

/** series tự đăng (PB8): GET /api/series/{sid}/publish */
export interface SeriesPublishPost {
  id?: string;
  state: string;
  url?: string | null;
  publish_at?: string | null;
  error?: string | null;
  note?: string | null;
}

export interface SeriesPublishRow {
  n: number;
  title: string;
  job: string | null;
  ready: boolean;
  at: string;
  planned: string;
  fixed: boolean;
  shifted_from?: string | null;
  posts?: Record<string, SeriesPublishPost>;
}

export interface SeriesPublishSettings {
  auto?: boolean;
  platforms: string[];
  interval_h: number;
  when: 'all_done' | 'rolling';
  playlist: boolean;
  start?: string | null;
}

export interface SeriesPublishView {
  settings: SeriesPublishSettings;
  on: boolean;
  paused: string | null;
  playlist_url: string | null;
  wait_quota: { n: number } | null;
  wait_limit?: { n: number; until?: string; tries?: number } | null;
  skipped: number[];
  rows: SeriesPublishRow[];
  waiting: boolean;
  accounts: Record<string, { connected?: boolean }>;
  result?: { cancelled?: number; problems?: string[] } & Record<string, unknown>;
}

export interface SeriesPublishBody {
  auto: boolean;
  platforms: string[];
  interval_h: number;
  when: 'all_done' | 'rolling';
  playlist: boolean;
  confirmed?: boolean;
  start: string | null;
}

export interface ChannelsResponse {
  default: string | null;
  channels: ChannelSummary[];
}

/** GET /api/characters — the fields the job pages read. */
export interface CharacterSummary {
  id: string;
  name?: string;
  description?: string;
  lora?: string | null;
  voice?: string | null;
  identity?: string;
  prompt?: string;
  seed?: number;
  strength?: number;
  lora_scale?: number;
  lora_from?: string | null;
  trigger?: string | null;
  /** the reference picture (a file name in the character folder) */
  ref?: string | null;
  images?: { name: string; mtime: number }[];
  /** number of pictures in dataset/ */
  dataset?: number;
  dataset_files?: { name: string; mtime: number; caption?: string }[];
  train?: { min_images?: number; last_step?: number | null; steps_total?: number | null; prepared?: boolean; res?: number | null; previews?: string[] };
  /** background tasks running / queued for it (char_*) */
  tasks?: { id: number; kind: string; title: string; state: string }[];
}

/** PUT /api/characters/{cid} — only the fields sent change. */
export interface CharacterEdit {
  name?: string;
  description?: string;
  identity?: string;
  prompt?: string;
  seed?: number;
  strength?: number;
  lora_scale?: number;
  voice?: string;
  ref?: string;
}

/** GET /api/music — a track of the library. */
export interface MusicTrack {
  name: string;
  size: number;
  mtime: number;
  note?: string;
  duration_s?: number | null;
}

/** GET /api/music/suggest — best window of a track for a job's video length. */
export interface MusicSuggest {
  name: string;
  job: string;
  total_s: number;
  from_s: number;
  length_s: number;
  reason: string;
  label: string;
  needed_s: number;
}

export interface TtsConfig {
  provider?: string;
  fallback?: string;
  voice?: string;
  sample_rate?: number;
  syllables_per_s?: number;
  /** English video (ADR-0049): Kokoro voice + speaking rate in words */
  en?: { provider?: string; voice?: string; words_per_s?: number } | null;
}

/** A try of task tts_try (projects/_tts_ab/result.json). */
export interface VoiceSample {
  provider: string;
  voice: string;
  chars?: number;
  elapsed_s?: number;
  audio_s?: number;
  rtf?: number;
  name: string;
  mtime: number;
}

export interface VoiceList {
  voices: { id: string; label?: string }[];
  listed?: number;
}

/** GET /api/voices — tts config + voice lists cached by task tts_voices (null = not listed yet) + the tries. */
export interface VoicesResponse {
  tts?: TtsConfig | null;
  lists?: Record<string, VoiceList | null>;
  samples?: VoiceSample[];
}

/** GET /api/config — config/studio.yaml (no secrets) + where things are on disk. */
export interface ConfigResponse {
  config: Record<string, unknown>;
  paths: { project: string; data: string; music: string; characters: string };
}

/** POST /api/ollama/unload */
export interface VramResponse {
  freed?: string[];
  note?: string;
  gpu?: { mem_used_mb: number; mem_total_mb: number } | null;
}

/** GET /api/engines (docs/ENGINE-PLAN.md) — the catalog of engines / models. */
export interface EngineModel {
  id: string;
  label: string;
  tier?: 'strong' | 'medium' | 'small' | string;
  avoid?: string | null;
  blocked?: boolean;
  flags?: string[];
  note?: string;
  /** what the model is for (local-ai-agent's rule, ADR-0058): Chuyên code · Tài liệu / Knowledge · Visual Docs · Multimodal · Đa năng / Reasoning */
  tags?: string[];
  /** ⛔ day · ⏳ minute · 💳 credit (local-ai-agent's record, or the studio's own day-quota record) — absent = nothing known */
  quota?: { state: 'day' | 'minute' | 'credit' | string; text: string };
}

export interface EngineCatalog {
  /** available: false = turned off in this deploy profile (absent when every engine is on) */
  engines: { id: string; label: string; available?: boolean }[];
  /** logged_in: `claude auth status` of the studio machine (null / absent = no Claude CLI there, or it did not answer) */
  claude: { models: { id: string; label: string }[]; available?: boolean; logged_in?: boolean | null };
  local: {
    sources: { id: string; label: string; external?: boolean; provider?: string; hidden?: number; models: EngineModel[] }[];
    /** local-ai-agent gateway (:8888) answers */
    gateway?: boolean;
    agent_dir?: string;
  };
  stage_need?: Record<string, string>;
  default?: { engine?: string; detected?: string; local_model?: string; creative?: CreativePlan } | null;
  /** each creative step: what it will really use */
  stages?: Record<string, EffectiveEngine>;
}

// ---- one job: engine plan, asset status, step edits / versions (docs/STEP-EDIT-PLAN.md), Đăng bài (PUBLISH-PLAN.md §6)
export type EnginePlan = EnginePlanBody;
export type { MusicLicenceBody, PostCheckBody };

/** studio/asset_status.py: which voice sections / AI images / music exist and are still valid */
export interface AssetStatus {
  error?: string;
  progress?: AssetProgress | null;
  voice?: {
    total: number; ok: string[]; stale: string[]; missing: string[]; provider: string; voice: string;
    source?: 'job' | 'character' | 'channel' | 'config' | string; character?: string | null; character_voice?: string | null; config_voice?: string | null;
    made_with?: { voice: string; provider: string } | null; seconds?: number | null;
  } | null;
  images?: {
    total: number; ok: string[]; stale: string[]; missing: string[]; text_cards?: number;
    reused?: string[];                                      // ADR-0050: scenes showing an earlier picture again
    character?: { name: string; scenes: string[]; seed: number | string; lora?: boolean } | null;
  } | null;
  music?: { file?: string | null; label?: string | null; cut?: { from_s: number; length_s: number } | null; duration_s?: number | null; default_source?: string } | null;
  image_s?: number | null;
  image_min?: number | null;
  contact_sheet?: boolean | string | null;
}

/** what saving a step changes (orchestrator invalidate_impact / steps_preview) */
export interface StepImpact {
  draft?: boolean;
  draft_v?: number | null;
  release?: number | null;
  reset?: { stage: string; label: string }[];
  voice_sections?: string[] | null;
  image_scenes?: string[] | null;
  media?: string[];
  change?: 'text' | 'structure' | 'motion' | string;
}

/** PUT /api/jobs/{id}/steps/{stage} (dry_run or not) */
export interface StepCheck {
  impact?: StepImpact | null;
  qa?: { score?: number | null; passed: boolean; min_score?: number | null; issues?: string[] } | null;
}

/** GET /api/jobs/{id}/steps/{stage}/versions — newest first */
export interface StepVersion {
  id: string;
  note?: string | null;
  by?: string | null;
  at: string;
  files?: string[];
}

export interface JobChannelReply {
  job: string;
  channel: string | null;
  redo: boolean;
  reply: string;
}

/** one post of a job (publish.json) */
export interface PostRecord {
  id: string;
  platform: string;
  state: string;
  release?: number | null;
  at?: string | null;
  publish_at?: string | null;
  url?: string | null;
  text?: string | null;
  error?: string | null;
  note?: string | null;
  thumbnail?: string | null;
  thumbnail_set?: boolean;
  playlist?: { title: string; added?: boolean } | null;
}

/** what would be sent to one platform */
export interface PlatformCheck {
  ok: boolean;
  blocks?: string[];
  warnings?: string[];
  requests?: unknown[];
  post?: {
    title?: string; text: string; privacy?: string; caption?: number | string; edited?: boolean; ai_label?: boolean;
    publish_at?: string | null; thumbnail?: string | null; mode?: string;
    /** youtube: the channel is "Dành cho trẻ em" (ADR-0053 K5) — only sent when true */
    made_for_kids?: boolean;
  } | null;
}

/** POST /api/jobs/{id}/post/check */
export interface PostCheck {
  job: string;
  release?: number | null;
  blocks?: string[];
  warnings?: string[];
  checklist?: string[];
  posts: Record<string, PlatformCheck>;
  history: PostRecord[];
  accounts: Record<string, { connected?: boolean; account?: { name?: string } | null; channel?: string | null }>;
  defaults: { platforms: string[]; caption: number; privacy?: Record<string, string>; tiktok_mode?: string };
  pictures?: { id: string; file: string }[];
  music_licence?: { name?: string; suggest_ai?: boolean; hint?: string } | null;
  ai_label?: { made?: string; platforms?: Record<string, string> } | null;
  after?: string[];
}

export interface PostHistoryReply {
  history: PostRecord[];
  problems?: string[];
  post?: PostRecord & { note?: string };
}

export interface Playlist {
  id: string;
  title: string;
  count?: number | null;
}

// ---------------------------------------------------------------- Tách beat + karaoke (docs/BEAT-PLAN.md, KARAOKE-PLAN.md)

/** a model that takes the voice out (services/beat SEPARATORS) */
export interface BeatSeparator {
  key: string;
  label: string;
  note: string;
  downloaded?: boolean;
}

/** one separation (result of a model): the beat in use, or one of the versions */
export interface BeatResult {
  key?: string;
  label?: string;
  at?: string;
  seconds?: number | null;
  crowd?: boolean;
  denoise?: boolean;
}

export interface BeatItem {
  id: string;
  title: string;
  created_at: string;
  source?: { kind?: 'youtube' | 'file' | string; url?: string; name?: string; duration_s?: number | null };
  source_size?: number | null;
  busy: boolean;
  has_source: boolean;
  has_beat: boolean;
  has_video?: boolean;
  has_karaoke?: boolean;
  has_karaoke_audio?: boolean;
  result?: BeatResult | null;
  versions?: Record<string, BeatResult>;
  active_version?: string | null;
  library?: string | null;
  takes?: number;
  best_score?: number | null;
  karaoke?: { pitch?: boolean } | null;
}

/** GET /api/beat */
export interface BeatList {
  status: { installed?: boolean; separators?: BeatSeparator[]; max_mb?: number; max_minutes?: number };
  installing: boolean;
  items: BeatItem[];
}

/** score of a take (services/beat score) */
export interface TakeScore {
  total: number;
  pitch: number | null;
  rhythm: number | null;
  completeness: number | null;
  pitched?: boolean;
  comment?: string;
  offset_ms?: number | null;
  worst?: { from_s: number; to_s: number; text: string }[];
  chart?: { ref: (number | null)[]; take: (number | null)[]; step_s: number; from_s: number } | null;
}

export interface BeatTake {
  n: number;
  singer?: string;
  created_at: string;
  scored_at?: string | null;
  start_s: number;
  duration_s: number;
  has_mix?: boolean;
  scoring?: boolean;
  score?: TakeScore | null;
}

/** GET /api/beat/{id}/takes — newest first */
export interface BeatTakes {
  item: BeatItem;
  takes: BeatTake[];
}

export interface BeatHistoryFilter {
  day_from: string;
  day_to: string;
  singer: string;
}

/** GET /api/beat-history */
export interface BeatHistory {
  rows: {
    id: string; title: string; n: number; singer: string; created_at: string; start_s: number; duration_s: number; has_mix: boolean;
    total: number | null; pitch: number | null; rhythm: number | null; completeness: number | null;
  }[];
  singers: { singer: string; takes: number; scored: number; avg: number | null; best: number | null; last_at: string }[];
  names: string[];
}

/** a line of karaoke lyrics: words timed (s) */
export interface LyricLine {
  start: number;
  end: number;
  text: string;
  heard?: boolean;
  words?: { w: string; start: number; end: number }[];
}

/** GET /api/beat/{id}/lyrics */
export interface BeatLyrics {
  lyrics: { lines: LyricLine[]; source?: string; note?: string; offset_s?: number } | null;
  text: string;
  text_from?: string | null;
  lrc: string;
  making: boolean;
}

// ---- Làm hoạt hình 2D (GET /api/anim, services/bff/api.py anim_overview; GET /api/anim/jobs/<job>, media anim_edit.episode)
export interface Puppet {
  id: string;
  name: string;
  error?: string;
  status?: 'draft' | 'approved' | string;
  voice?: string | null;
  /** Kokoro voice for an English cartoon (ADR-0062) */
  voice_en?: string | null;
  species?: string | null;
  tagline?: string | null;
  description?: string | null;
  personality?: string[];
  traits?: string[];
  sheet?: string | null;
  preview_v?: number;
  compare_v?: number;
  avatar_v?: number;
}
export interface AnimSheet { name: string; puppet: string | null; busy: boolean }
export interface AnimJobRow {
  id: string;
  topic: string | null;
  cast: string[];
  aspect: string;
  channel?: string | null;
  done: number;
  total: number;
  next: { stage: string; status: string; by?: string | null } | null;
  state?: string | null;
  final: boolean;
  episode?: number | null;
}
export interface AnimSeriesRow { id: string; theme: string; state: string; episodes: number; made: number; cast: string[] }
export interface AnimTask { id: number; kind: string; title: string; state: string; job_id?: string | null; params: Record<string, string> }
export interface AnimOverview {
  puppets: Puppet[];
  sheets: AnimSheet[];
  sheet_error: string | null;
  prompt_dir: string | null;
  backgrounds: string[];
  engine: string;
  voices: { id: string; label: string }[];
  jobs: AnimJobRow[];
  series: AnimSeriesRow[];
  samples: Record<string, { name: string; mtime: number }>;
  tasks: AnimTask[];
}
export interface AnimCast {
  puppet: string;
  name: string;
  role?: string;
  voice?: string | null;
  status?: string | null;
  poses: string[];
  expressions: string[];
}
export interface AnimLine {
  id: string;
  kind?: string;
  who: string | null;
  narration: string;
  subtitle_text: string;
  emotion?: string | null;
  pose?: string | null;
  action?: string | null;
  scene: number | null;
  line: number | null;
  background?: string | null;
  voice_s?: number | null;
  voice_ok: boolean;
}
export interface AnimEpisode {
  job: string;
  title?: string | null;
  cast: AnimCast[];
  lines: AnimLine[];
  steps: { stage: string; status: string; by?: string | null; gate?: boolean }[];
  scenes: { background?: string | null; label?: string | null; lines: number }[];
  actions: string[];
  width: number;
  height: number;
  page: boolean;
  page_v: number;
  final: boolean;
  state?: string | null;
  tasks?: AnimTask[];
  /** the cards of the scene plan (ADR-0053 K2): đổi / bỏ ảnh trên app */
  cards?: AnimCard[];
  missing_pictures?: { section: string; subject: string; reason: string }[];
}
/** a card of a scene: a real picture (commons = fetched from Wikimedia Commons: another one can be fetched) or big text */
export interface AnimCard {
  scene: number;
  index: number;
  kind: 'photo' | 'note';
  image?: string;
  /** K2b: a clip of ≤ 6 s played in the card (image = its last frame) */
  video?: string;
  video_s?: number;
  text?: string;
  caption?: string;
  credit?: string;
  source_url?: string;
  license?: string;
  commons: boolean;
  subject?: string;
  section?: string;
  query?: string;
  by?: string;
}
/** PUT /api/anim/jobs/<job>/card: other = another picture (query: the words to search) · remove · note (text) */
export interface AnimCardEdit { scene: number; index: number; action: 'other' | 'remove' | 'note'; query?: string; text?: string }
export interface AnimCardReply { changed: string; cards: AnimCard[]; reset: string[]; voices: string[]; page: boolean; warnings: string[] }
/** one edited line: only the fields that changed (PUT /api/anim/jobs/<job>/lines) */
export type AnimLineEdit = { id: string } & Partial<Record<'who' | 'narration' | 'subtitle_text' | 'emotion' | 'pose' | 'action', string>>;
export interface AnimSaveReply {
  changed: string[];
  voices: string[];
  reset?: string[];
  page: boolean;
  qa?: { passed: boolean; score: number; issues: string[] } | null;
}

/** GET /api/jobs/{id}/publish-auto — tự đăng chọn lúc tạo video (ADR-0036) */
export interface AutoPublishView {
  job: string; enabled: boolean; state: string | null; platforms?: string[]; privacy?: Record<string, string>; at?: string | null;
  note?: string | null; done?: boolean; final_by_human?: boolean; approved_by?: string | null;
}

/** a phone paired with the studio (PLAN U4) — GET /api/devices; never a token */
export interface PairedDevice {
  id: string;
  name: string;
  platform: 'ios' | 'android' | 'other';
  created_at: number;
  last_used: number;
  /** registered an Expo push token */
  push: boolean;
}
/** POST /api/devices/pair — a single-use code for 10 minutes; qr_svg null when segno is not installed */
export interface DevicePairing {
  code: string;
  expires_at: number;
  gateway: string;
  link: string;
  qr_svg: string | null;
}
/** POST /api/devices/claim — the token is shown this once */
export interface DeviceClaim {
  device: PairedDevice;
  token: string;
}

// ---------------------------------------------------------------- Lồng tiếng truyện (ADR-0059, docs/STORY-DUB-PLAN.md)
// source.json / lines.json / NewJob.dub come from types.gen.ts (schemas/source.schema.json, dub_lines.schema.json,
// services/bff/api.py DubOptions); here only the narrower types the form sends.

/** nguồn quyền dùng của video: video của tôi · có giấy phép · chỉ dùng riêng (không bao giờ đăng) */
export type DubLicence = 'mine' | 'licensed' | 'private';

/** NewJob.dub as the form sends it — exactly one of link / beat_id */
export type DubOptions = Omit<DubOptionsBody, 'licence' | 'fit_mode' | 'music'> & {
  licence: DubLicence; fit_mode?: 'blur' | 'crop' | null; music?: 'video' | 'library' | null;
};

/** POST /api/jobs for a story-dub job: no mode / outline / character / music / cast / language en */
export type DubJobBody = Omit<NewJobBody, 'pipeline' | 'aspect' | 'story' | 'dub'> & {
  pipeline: 'story-dub';
  story: string;
  aspect: '9:16' | '16:9';
  dub: DubOptions;
};

export type LyricStyleId = 'typewriter_left' | 'karaoke_amber' | 'scroll_3line' | 'pop_center' | 'minimal_box';
export type LyricPosId = 'auto' | 'top' | 'middle' | 'bottom';
export type MusicLyricBgKind = 'youtube' | 'beat' | 'upload_video' | 'upload_image';
export type MusicLyricAudioKind = 'video' | 'library' | 'upload';

export type MusicLyricOptions = {
  bg_kind: MusicLyricBgKind;
  link?: string | null;
  beat_id?: string | null;
  bg_file?: string | null;
  audio_kind: MusicLyricAudioKind;
  music_track?: string | null;
  audio_file?: string | null;
  lyric_style: LyricStyleId;
  lyric_pos?: LyricPosId;
  strip_accents?: boolean;
  overlay_dim?: number;
  ken_burns?: boolean;
  fit_mode?: 'blur' | 'crop';
  music_db?: number;
  start_s?: number | null;
  end_s?: number | null;
  licence: DubLicence;
};

/** projects/<job>/source.json of a music-lyric job (services/media/music_lyric.py source) */
export interface MusicLyricSource { bg_type: string; bg_file: string; audio_file: string; duration_s: number }

/** projects/<job>/assets/voice/words.json of a music-lyric job: the timed lines, and where they come from */
export interface MusicLyricLine { start: number; end: number; text: string }
export interface MusicLyricWords { lines: MusicLyricLine[]; source?: string }

export type MusicLyricJobBody = Omit<NewJobBody, 'pipeline' | 'aspect' | 'story' | 'dub'> & {
  pipeline: 'music-lyric';
  aspect: '9:16' | '16:9';
  lyrics?: string | null;
  music_lyric: MusicLyricOptions;
};

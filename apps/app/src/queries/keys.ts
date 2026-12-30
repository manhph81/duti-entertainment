// Every query key of the app, in one place (ADR-0034 §2): invalidate by prefix (keys.jobs.all invalidates lists +
// details). Add a key here before using it in a hook.
import type { BeatHistoryFilter, EventParams, JobListParams, PostCheckBody } from '@/api/types';

export const keys = {
  status: ['status'] as const,
  capabilities: ['capabilities'] as const,
  services: ['services'] as const,
  claudeApi: ['claude-api'] as const,
  workers: ['workers'] as const,
  devices: ['devices'] as const,
  webSession: (next: string) => ['web-session', next] as const,
  jobs: {
    all: ['jobs'] as const,
    list: (p: JobListParams) => ['jobs', 'list', p] as const,
    counts: ['jobs', 'counts'] as const,
    detail: (id: string) => ['jobs', 'detail', id] as const,
    versions: (id: string, stage: string) => ['jobs', 'detail', id, 'versions', stage] as const,
    file: (id: string, rel: string) => ['jobs', 'file', id, rel] as const,
    postAll: (id: string) => ['jobs', 'post', id] as const,
    post: (id: string, body: PostCheckBody | null) => ['jobs', 'post', id, body] as const,
    publishAuto: (id: string) => ['jobs', 'publish-auto', id] as const,
    /** lồng tiếng truyện (ADR-0059): source.json / lines.json of the job (under 'jobs': refreshed with the job) */
    dubSource: (id: string, v: string | number | null | undefined) => ['jobs', 'dub', id, 'source', v ?? ''] as const,
    dubLines: (id: string, v: string | number | null | undefined) => ['jobs', 'dub', id, 'lines', v ?? ''] as const,
    /** lồng nhạc + lyric (ADR-0065): source.json / words.json of the job */
    lyricSource: (id: string, v: string | number | null | undefined) => ['jobs', 'music-lyric', id, 'source', v ?? ''] as const,
    lyricWords: (id: string, v: string | number | null | undefined) => ['jobs', 'music-lyric', id, 'words', v ?? ''] as const,
  },
  events: (p: EventParams) => ['events', p] as const,
  tasks: {
    all: ['tasks'] as const,
    list: (limit: number) => ['tasks', 'list', limit] as const,
    log: (id: number) => ['tasks', 'log', id] as const,
  },
  config: ['config'] as const,
  channel: {
    all: ['channel'] as const,
    learnings: (cid: string) => ['channel', cid, 'learnings'] as const,
    preview: (cid: string) => ['channel', cid, 'preview'] as const,
  },
  series: {
    all: ['series'] as const,
    list: (channel: string) => ['series', 'list', channel] as const,
    detail: (sid: string) => ['series', 'detail', sid] as const,
    publish: (sid: string) => ['series', 'publish', sid] as const,
    skill: (which: string) => ['series', 'skill', which] as const,
  },
  publish: {
    all: ['publish'] as const,
    accounts: (channel: string) => ['publish', 'accounts', channel] as const,
    guide: ['publish', 'guide'] as const,
    playlists: (job: string) => ['publish', 'playlists', job] as const,
  },
  game: { voice: ['game', 'voice'] as const },
  anim: {
    all: ['anim'] as const,
    overview: ['anim', 'overview'] as const,
    episode: (job: string) => ['anim', 'episode', job] as const,
    promptDir: ['anim', 'prompt-dir'] as const,
  },
  fs: {
    dirs: (path: string | null) => ['fs', 'dirs', path ?? ''] as const,
  },
  beat: {
    all: ['beat'] as const,
    list: ['beat', 'list'] as const,
    takes: (id: string) => ['beat', 'takes', id] as const,
    lyrics: (id: string) => ['beat', 'lyrics', id] as const,
    history: (f: BeatHistoryFilter) => ['beat', 'history', f] as const,
  },
  library: {
    all: ['library'] as const,
    channels: ['library', 'channels'] as const,
    characters: ['library', 'characters'] as const,
    music: ['library', 'music'] as const,
    voices: ['library', 'voices'] as const,
    engines: ['library', 'engines'] as const,
  },
};

// Every call to the gateway goes through here (components never fetch). The API is local-only and needs the
// studio_token cookie, which GET /api/session sets; a 401 (gateway restarted → new token) re-opens the session once.

let session = null;

// opened from another device (the Vercel copy, a dev tunnel): no local trust — the gateway wants the remote login
export const isRemote = (host = location.hostname) => !['127.0.0.1', 'localhost', '::1', '[::1]'].includes(host);

function toLogin(status) {
  if (status === 403 && isRemote()) {
    location.assign('/remote/login');                       // gateway/remote.py (proxied by the Vercel copy too)
    return true;
  }
  return false;
}

function ensureSession(force = false) {
  if (!session || force) {
    session = fetch('/api/session', { credentials: 'same-origin' }).then((r) => {
      if (!r.ok) {
        toLogin(r.status);
        throw new ApiError(r.status, isRemote() ? 'Cần đăng nhập từ xa — đang chuyển sang trang đăng nhập'
          : 'Không mở được phiên làm việc (UI chỉ dùng trên máy local)');
      }
      return true;
    });
  }
  return session;
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(method, path, body, retried = false) {
  await ensureSession();
  const res = await fetch(`/api${path}`, {
    method,
    credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !retried) {
    await ensureSession(true);
    return request(method, path, body, true);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
    detail = detailText(detail);
    // the remote session ended (12 h, password changed, gateway restarted): the guard's 403 points at /remote/login
    if (String(detail).includes('/remote/login') && toLogin(res.status)) throw new ApiError(403, 'Phiên đăng nhập từ xa đã hết — đăng nhập lại');
    throw new ApiError(res.status, detail);
  }
  return res.status === 204 ? null : res.json();
}

// FastAPI's 422 (a field the server refused) gives a LIST of {loc, msg} — never show "[object Object]"
export function detailText(detail) {
  if (Array.isArray(detail)) {
    return detail.map((d) => (d && typeof d === 'object' ? `${(d.loc || []).filter((x) => x !== 'body').join('.')}: ${d.msg || ''}`.replace(/^: /, '') : String(d))).join(' · ')
      || 'Dữ liệu gửi lên không hợp lệ';
  }
  return detail && typeof detail === 'object' ? (detail.message || JSON.stringify(detail)) : String(detail);
}

const qsOf = (params = {}) => {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''));
  return q.toString() ? `?${q}` : '';
};

export const api = {
  status: () => request('GET', '/status'),
  serviceStatus: () => request('GET', '/services'),
  jobs: (params) => request('GET', `/jobs${qsOf(params)}`),
  job: (id) => request('GET', `/jobs/${encodeURIComponent(id)}`),
  characters: () => request('GET', '/characters'),
  channels: () => request('GET', '/channels'),
  createChannel: (body) => request('POST', '/channels', body),
  updateChannel: (cid, profile) => request('PUT', `/channels/${encodeURIComponent(cid)}`, { profile }),
  channelPreview: (cid) => request('GET', `/channels/${encodeURIComponent(cid)}/preview`),
  channelLearnings: (cid) => request('GET', `/channels/${encodeURIComponent(cid)}/learnings`),
  setDefaultChannel: (cid) => request('PUT', `/channels/${encodeURIComponent(cid)}/default`),
  setJobChannel: (id, channel, redo = false) => request('PUT', `/jobs/${encodeURIComponent(id)}/channel`, { channel: channel || null, redo }),
  music: () => request('GET', '/music'),
  musicSuggest: (job, name) => request('GET', `/music/suggest?job=${encodeURIComponent(job)}&name=${encodeURIComponent(name)}`),
  events: (params) => request('GET', `/events${qsOf(params)}`),
  config: () => request('GET', '/config'),
  // background tasks (gateway/tasks.py): {kind, params} only — the server builds the command
  tasks: (params) => request('GET', `/tasks${qsOf(params)}`),
  task: (id, since = 0) => request('GET', `/tasks/${id}?since=${since}`),
  startTask: (kind, params = {}) => request('POST', '/tasks', { kind, params }),
  cancelTask: (id) => request('POST', `/tasks/${id}/cancel`),
  publicUrl: () => request('GET', '/public-url'),                         // VS Code Ports address (LINE webhook / media)
  setPublicUrl: (url, line = true) => request('PUT', '/public-url', { url, line }),
  orphans: () => request('GET', '/orphans'),                              // studio work running outside this gateway
  stopOrphan: (pid) => request('POST', `/orphans/${encodeURIComponent(pid)}/stop`),
  freeVram: () => request('POST', '/ollama/unload'),                     // = ollama stop <every loaded model>
  // write (step 5): same commands as LINE, run by the gateway's Runner
  createJob: (body) => request('POST', '/jobs', body),
  // series (docs/SERIES-PLAN.md S1)
  seriesList: (params) => request('GET', `/series${qsOf(params)}`),   // {channel}
  series: (sid) => request('GET', `/series/${encodeURIComponent(sid)}`),
  createSeries: (body) => request('POST', '/series', body),
  saveSeriesPlan: (sid, body) => request('PUT', `/series/${encodeURIComponent(sid)}/plan`, body),
  seriesAction: (sid, body) => request('POST', `/series/${encodeURIComponent(sid)}/action`, body),
  // engine Agent chat: the full planning task (to copy) · the agent's answer pasted back → QA → plan
  seriesPlanPrompt: (sid) => request('GET', `/series/${encodeURIComponent(sid)}/plan/prompt`),
  seriesPlanAnswer: (sid, text) => request('POST', `/series/${encodeURIComponent(sid)}/plan/answer`, { text }),
  seriesCaptions: (sid) => request('GET', `/series/${encodeURIComponent(sid)}/captions`),
  // series tự đăng (PB8): settings + lịch đăng; pause / resume / retry {n} / skip {n} / cancel
  seriesPublish: (sid) => request('GET', `/series/${encodeURIComponent(sid)}/publish`),
  setSeriesPublish: (sid, body) => request('PUT', `/series/${encodeURIComponent(sid)}/publish`, body),
  seriesPublishAct: (sid, action, n = null) => request('POST', `/series/${encodeURIComponent(sid)}/publish/${action}`, { n }),
  setJobAuto: (id, on) => request('PUT', `/jobs/${encodeURIComponent(id)}/auto`, { on }),   // chế độ tự duyệt
  act: (id, body) => request('POST', `/jobs/${encodeURIComponent(id)}/action`, body),
  deleteJob: (id) => request('DELETE', `/jobs/${encodeURIComponent(id)}`),
  setCharacter: (id, preset) => request('PUT', `/jobs/${encodeURIComponent(id)}/character`, { preset: preset || null }),
  // Nhân vật: new / edit (character.json + prompt.txt) / delete a picture (→ <character>/.trash/)
  createCharacter: (body) => request('POST', '/characters', body),
  updateCharacter: (cid, body) => request('PUT', `/characters/${encodeURIComponent(cid)}`, body),
  deleteCharacterFile: (cid, rel) => request('DELETE', `/characters/${encodeURIComponent(cid)}/file/${rel.split('/').map(encodeURIComponent).join('/')}`),
  // bản nháp / phát hành + one step's impact, versions, edit (docs/STEP-EDIT-PLAN.md E2)
  openDraft: (id) => request('POST', `/jobs/${encodeURIComponent(id)}/draft`),
  publishRelease: (id) => request('POST', `/jobs/${encodeURIComponent(id)}/publish`),
  discardDraft: (id) => request('POST', `/jobs/${encodeURIComponent(id)}/discard`),
  stepImpact: (id, stage, change = 'structure') => request('GET', `/jobs/${encodeURIComponent(id)}/steps/${stage}/impact?change=${change}`),
  stepVersions: (id, stage) => request('GET', `/jobs/${encodeURIComponent(id)}/steps/${stage}/versions`),
  restoreVersion: (id, stage, vid) => request('POST', `/jobs/${encodeURIComponent(id)}/steps/${stage}/versions/${encodeURIComponent(vid)}/restore`),
  saveStep: (id, stage, data, dryRun = false) => request('PUT', `/jobs/${encodeURIComponent(id)}/steps/${stage}`, { data, dry_run: dryRun }),
  // Engine & model (docs/ENGINE-PLAN.md): catalog, default in config/studio.yaml → creative, one job's plan
  engines: (refresh = false) => request('GET', `/engines${refresh ? '?refresh=true' : ''}`),
  setCreative: (body) => request('PUT', '/config/creative', body),
  setJobEngine: (id, body) => request('PUT', `/jobs/${encodeURIComponent(id)}/engine`, body),
  // Kho giọng: config + cached voice lists + tries; "Dùng giọng này" rewrites tts.voice in config/studio.yaml
  voices: () => request('GET', '/voices'),
  setTtsVoice: (voice, provider) => request('PUT', '/config/tts', { voice, provider: provider || null }),
  // đăng bài (docs/PUBLISH-PLAN.md §6): accounts, connect (→ login URL), check what would be sent; posting = task "publish"
  publishAccounts: (channel) => request('GET', `/publish/accounts${qsOf({ channel })}`),   // channel: that channel's own accounts
  publishGuide: () => request('GET', '/publish/guide'),                   // docs/PUBLISH-SETUP.md + what this machine lacks
  publishConnect: (platform, body) => request('POST', `/publish/connect/${encodeURIComponent(platform)}`, body || {}),   // {channel, page_id}
  publishDisconnect: (platform, channel) => request('POST', `/publish/disconnect/${encodeURIComponent(platform)}${qsOf({ channel })}`),
  postCheck: (id, body = {}) => request('POST', `/jobs/${encodeURIComponent(id)}/post/check`, body),
  postRefresh: (id) => request('POST', `/jobs/${encodeURIComponent(id)}/post/refresh`),
  youtubePlaylists: (job) => request('GET', `/publish/youtube/playlists${qsOf({ job })}`),   // [{id, title, count, privacy}] of the account the job posts with
  setMusicLicence: (id, body) => request('PUT', `/jobs/${encodeURIComponent(id)}/music-licence`, body),   // nguồn nhạc nền (file có sẵn)
  postCancel: (id, pid) => request('POST', `/jobs/${encodeURIComponent(id)}/post/${encodeURIComponent(pid)}/cancel`),
  postReschedule: (id, pid, at) => request('POST', `/jobs/${encodeURIComponent(id)}/post/${encodeURIComponent(pid)}/reschedule`, { at }),
};

// Upload a file as the raw request body (no multipart): PUT /api<path>?name=…
async function upload(path, file, params = {}, retried = false) {
  await ensureSession();
  const res = await fetch(`/api${path}${qsOf({ name: file.name, ...params })}`, {
    method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': 'application/octet-stream' }, body: file,
  });
  if (res.status === 401 && !retried) { await ensureSession(true); return upload(path, file, params, true); }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
    throw new ApiError(res.status, detailText(detail));
  }
  return res.json();
}

export const library = {
  uploadMusic: (file, note = '') => upload('/music/upload', file, { note }),
  outlineFromFile: (file) => upload('/outline/extract', file),             // .txt / .md / .docx → {text, chars, max}
  setMusicNote: (name, note) => request('PUT', `/music/${encodeURIComponent(name)}/note`, { note }),
  deleteMusic: (name) => request('DELETE', `/music/${encodeURIComponent(name)}`),
  suggestMusic: (job, name) => request('GET', `/music/suggest${qsOf({ job, name })}`),
  uploadCharacterPicture: (cid, file, to = 'folder') => upload(`/characters/${encodeURIComponent(cid)}/upload`, file, { to }),
};

// Tách beat (docs/BEAT-PLAN.md): add / list / copy / delete. Downloading + separating = tasks beat_fetch / beat_split.
export const beat = {
  list: () => request('GET', '/beat'),
  upload: (file) => upload('/beat/upload', file),
  fromLink: (link) => request('POST', '/beat/youtube', { link }),
  toLibrary: (id, note = '') => request('POST', `/beat/${encodeURIComponent(id)}/library`, { note }),
  useVersion: (id, model) => request('POST', `/beat/${encodeURIComponent(id)}/version`, { model }),   // a version separated before becomes the beat
  remove: (id) => request('DELETE', `/beat/${encodeURIComponent(id)}`),
  // karaoke (docs/KARAOKE-PLAN.md): recordings of a song; scoring = task beat_score
  takes: (id) => request('GET', `/beat/${encodeURIComponent(id)}/takes`),
  uploadTake: (id, file, start = 0, singer = '') => upload(`/beat/${encodeURIComponent(id)}/takes`, file, { start: Number(start).toFixed(2), singer }),
  setSinger: (id, n, singer) => request('PUT', `/beat/${encodeURIComponent(id)}/takes/${Number(n)}/singer`, { singer }),
  history: (params = {}) => request('GET', `/beat-history${qsOf(params)}`),        // {day_from, day_to, singer} → {rows, singers, names}
  removeTake: (id, n) => request('DELETE', `/beat/${encodeURIComponent(id)}/takes/${Number(n)}`),
  setKaraoke: (id, pitch) => request('PUT', `/beat/${encodeURIComponent(id)}/karaoke`, { pitch: !!pitch }),   // score pitch or not (rap)
  lyrics: (id) => request('GET', `/beat/${encodeURIComponent(id)}/lyrics`),                 // {lyrics, text, lrc, making}
  saveLyrics: (id, body) => request('PUT', `/beat/${encodeURIComponent(id)}/lyrics`, body),   // {lrc} | {text} | {offset_s}
};
// Làm hoạt hình 2D (docs/ANIMATION-PLAN.md A6–A7): characters from the PROMPT sheets, backgrounds, cartoon jobs, the episode
// editor. Drawing a character with Claude / voices / render = tasks anim_character / anim_voices / anim_render.
export const anim = {
  overview: () => request('GET', '/anim'),
  sheetPrompt: (name, note = '') => request('GET', `/anim/sheet/${encodeURIComponent(name)}/prompt${qsOf({ note })}`),   // Agent chat task
  sheetAnswer: (name, text, force = false) => request('POST', `/anim/sheet/${encodeURIComponent(name)}/answer`, { text, force }),
  setPuppet: (pid, body) => request('PUT', `/anim/puppet/${encodeURIComponent(pid)}`, body),   // {voice} | {voice, approve: true}
  episode: (job) => request('GET', `/anim/jobs/${encodeURIComponent(job)}`),
  saveLines: (job, lines) => request('PUT', `/anim/jobs/${encodeURIComponent(job)}/lines`, { lines }),
};
export const animSheetUrl = (name) => `/api/anim/sheet/${encodeURIComponent(name)}`;
export const animPuppetImg = (pid, which, v = '') => `/api/anim/puppet/${encodeURIComponent(pid)}/image/${which}${v ? `?v=${v}` : ''}`;
export const animBackgroundUrl = (bg) => `/api/anim/background/${encodeURIComponent(bg)}`;
export const animPageUrl = (job, v = '') => `/api/anim/jobs/${encodeURIComponent(job)}/page/index.html?preview=1${v ? `&v=${v}` : ''}`;
export const beatLyricsUrl = (id) => `/api/beat/${encodeURIComponent(id)}/lyrics.lrc`;
// which: take (your voice) | mix (your voice + the beat, lined up)
export const beatTakeUrl = (id, n, which, { v = '', dl = false } = {}) =>
  `/api/beat/${encodeURIComponent(id)}/takes/${Number(n)}/${encodeURIComponent(which)}${qsOf({ v, dl: dl ? 1 : '' })}`;
// which: source | beat | beat_wav | removed · v: changes after a new separation (same name, new sound) · dl: download
// version: one of the versions (demucs | demucs_ft | mdx | roformer) instead of the beat in use (beat / removed only)
export const beatFileUrl = (id, which, { v = '', dl = false, version = '' } = {}) =>
  `/api/beat/${encodeURIComponent(id)}/file/${encodeURIComponent(which)}${qsOf({ v, dl: dl ? 1 : '', version })}`;
// URLs for <img>/<video>/<audio>: same origin, so the session cookie is sent automatically.
// v = files_v of the job (newest media mtime): a picture redrawn / video re-rendered under the same name gets a new URL
export const fileUrl = (jobId, rel, v = '') => `/api/jobs/${encodeURIComponent(jobId)}/file/${rel.split('/').map(encodeURIComponent).join('/')}${v ? `?v=${v}` : ''}`;
export const characterFileUrl = (cid, rel, v = '') => `/api/characters/${encodeURIComponent(cid)}/file/${rel.split('/').map(encodeURIComponent).join('/')}${v ? `?v=${v}` : ''}`;
export const voiceSampleUrl = (name, v = '') => `/api/voices/sample/${encodeURIComponent(name)}${v ? `?v=${Math.round(v)}` : ''}`;   // ?v: same name, new take
export const musicFileUrl = (name) => `/api/music/file/${encodeURIComponent(name)}`;
export const siteZipUrl = '/api/publish/guide/site.zip';                 // site/ for GitHub Pages (docs/PUBLISH-SETUP.md mục 0)
export const siteFileUrl = (name) => `/api/publish/guide/file/${encodeURIComponent(name)}`;
export { ensureSession };

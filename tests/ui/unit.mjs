// Unit tests for the browser UI modules (pure parts), run by tests/test_ui.py with node.
const root = process.argv[2];
const { html, raw, cls } = await import(`${root}/ui/js/util/html.js`);
const { duration, timeAgo } = await import(`${root}/ui/js/util/format.js`);
const { findRoute, NAV } = await import(`${root}/ui/js/routes.js`);
const assert = (c, m) => { if (!c) { console.error('FAIL', m); process.exit(1); } };
assert(String(html`<b>${'<img onerror=x>'}</b>`) === '<b>&lt;img onerror=x&gt;</b>', 'escape');
assert(String(html`<i>${html`<u>${'&'}</u>`}</i>`) === '<i><u>&amp;</u></i>', 'nested safe');
assert(String(html`${['a', '<']}${null}${false}`) === 'a&lt;', 'arrays/null');
assert(String(html`${raw('<br>')}`) === '<br>', 'raw');
assert(cls('a', false && 'b', { c: true, d: false }) === 'a c', 'cls');
assert(duration(56.88) === '0:57' && duration(15) === '0:15', 'duration');
assert(timeAgo(1000 - 7200, 1000) === '2 giờ trước', 'timeAgo');
assert(findRoute('/videos/0003').id === 'videos' && findRoute('/nope') === null, 'routes');
const views = NAV.flatMap((g) => g.items.map((i) => i.view));
const fs = await import('node:fs');
for (const v of views) assert(fs.existsSync(`${root}/ui/js/views/${v}.js`), `view file ${v}`);
const { Sidebar } = await import(`${root}/ui/js/components/Sidebar.js`);
const { Topbar, TopbarStatus } = await import(`${root}/ui/js/components/Topbar.js`);
const status = { runner: { busy: true, job: '0002', stage: 'assets', active: 1 }, creative_mode: 'local', line_configured: true,
  quota: { today: 1, limit: 3 }, ollama: { up: true, loaded: ['qwen3:4b'] } };
const sb = String(Sidebar({ nav: NAV, active: 'videos', counts: { all: 164 }, status }));
assert(sb.includes('Video của tôi') && sb.includes('>164<') && sb.includes('HOT'), 'sidebar');
const tb = String(Topbar({ route: { ...findRoute('/videos'), group: 'Quản lý' }, params: ['0003'], query: { q: '<x>' }, status, theme: 'dark' }));
assert(tb.includes('#0002 · Giọng · ảnh · nhạc') && tb.includes('Quản lý · Video của tôi · #0003') && tb.includes('value="&lt;x&gt;"'), 'topbar');

// ---- step 3: Videos view components
const { VideoCard } = await import(`${root}/ui/js/components/VideoCard.js`);
const { VideoGrid } = await import(`${root}/ui/js/components/VideoGrid.js`);
const { StatusTabs } = await import(`${root}/ui/js/components/StatusTabs.js`);
const { Pagination } = await import(`${root}/ui/js/components/Pagination.js`);
const { Toolbar } = await import(`${root}/ui/js/components/Toolbar.js`);
const job = { id: '0001', topic: 'Thức trắng <script>alert(1)</script>', audience: 'Gen Z', view: 'done', stage: null, done: 9, total: 9,
  has_final: true, thumbnail: 'qa/hook.jpg', duration_s: 56.88, character: 'An', via: 'local', created: Date.now() / 1000 - 3600, qa_passed: true };
const card = String(VideoCard(job));
assert(!card.includes('<script>') && card.includes('&lt;script&gt;'), 'card escapes topic');
assert(card.includes('data-action="play"') && card.includes('/api/jobs/0001/file/qa/hook.jpg') && card.includes('0:57') && card.includes('👤 An'), 'card done');
assert(card.includes('download="video-0001.mp4"') && card.includes('>1 giờ trước<'), 'card footer');
const running = String(VideoCard({ ...job, view: 'running', has_final: false, thumbnail: null, done: 3, stage: 'script', who: 'agent' }));
assert(!running.includes('data-action="play"') && running.includes('3/9 · Kịch bản · agent') && running.includes('width:33%'), 'card progress');
const sel = String(VideoGrid([job], { selecting: true, selected: new Set(['0001']) }));
assert(sel.includes('data-action="select"') && sel.includes('ring-indigo-500/40'), 'grid selection');
const tabs = String(StatusTabs({ counts: { all: 3, done: 2, failed: 1, draft: 0 }, active: 'done' }));
assert(tabs.includes('Hoàn tất') && !tabs.includes('Nháp') && tabs.includes('bg-indigo-600'), 'tabs');
const pg = String(Pagination({ page: 2, pages: 4, size: 50, total: 164 }));
assert(pg.includes('51–100 / 164') && pg.includes('Trang 2/4') && pg.includes('value="50" selected'), 'pagination');
assert(String(Toolbar({ selecting: true, selectedCount: 2 })).includes('Đã chọn <b>2</b>'), 'toolbar select mode');
assert(String(Toolbar({ q: '"x' })).includes('value="&quot;x"'), 'toolbar escapes q');

// ---- step 4: job drawer pieces
const { PipelineSteps, stepState } = await import(`${root}/ui/js/components/job/PipelineSteps.js`);
const { ArtifactTabs } = await import(`${root}/ui/js/components/job/ArtifactTabs.js`);
const P = await import(`${root}/ui/js/components/job/panels.js`);
const { NextStep, DrawerHeader, QueueLine } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
const stages = ['intake', 'research', 'proposal', 'script'].map((s, i) => ({ stage: s, status: i < 2 ? 'completed' : i === 2 ? 'awaiting_human' : null, by: 'agent' }));
assert(stepState(stages[0], 'proposal')[0] === 'passed' && stepState(stages[2], 'proposal')[0] === 'waiting', 'step states');
assert(stepState(stages[3], 'script', true)[0] === 'active' && stepState(stages[3], 'proposal')[2] === 'Chưa làm', 'step current');
const steps = String(PipelineSteps({ stages, current: 'proposal' }));
assert(steps.includes('stage-step') && steps.includes('Góc video') && steps.includes('Chờ duyệt'), 'pipeline html');
const detail = {
  card: { ...job, id: '0003', view: 'review', stage: 'proposal', via: 'local', who: 'bạn duyệt' },
  stages, brief: { topic: 'Ngủ', audience: 'Gen Z', duration_s: 60, platforms: ['tiktok'] },
  proposal: { concept_options: [{ id: 'a1', title: 'Sốc', hook: '<b>x</b>' }], selected_concept: 'a1' },
  research: { facts: [{ id: 'f01', claim_vi: 'c', caveats: 'v', source: { citation: 'evil', url: 'javascript:alert(1)' } },
                      { id: 'f02', claim_vi: 'd', source: { citation: 'WHO', url: 'https://who.int' } }], avoid: [] },
  script: { title: 'T', duration_s: 57, sections: [{ id: 'hook', kind: 'hook', start_s: 0, end_s: 3.5, narration: 'n', subtitle_text: 's', curiosity_beat: true }] },
  qa_script: { score: 90, min_score: 85, passed: true, issues: [] },
  scene_plan: { style_bible: { look: 'l' }, scenes: [{ id: 's01', start_s: 0, end_s: 3, visual_type: 'ai_image', description: 'd', prompt: 'p', image: 'assets/images/s01.png' }] },
  assets: null, files: {}, captions: null, summaries: { script: 'tóm tắt', local_script: 'raw' }, events: [], store: null,
};
const ov = String(P.OverviewPanel(detail));
assert(!ov.includes('javascript:') && ov.includes('href="https://who.int"') && ov.includes('&lt;b&gt;x&lt;/b&gt;') && ov.includes('✓ đã chọn'), 'overview: safe links + escaped hook');
assert(String(P.ScriptPanel(detail)).includes('90/100 (cần ≥ 85)') && String(P.ScriptPanel(detail)).includes('📝 s'), 'script panel');
assert(String(P.ScenesPanel(detail)).includes('/api/jobs/0003/file/assets/images/s01.png'), 'scenes panel');
assert(String(P.MediaPanel(detail)).includes('Chưa có'), 'media missing hint');
assert(String(P.CaptionPanel(detail)).includes('Chưa có') && !String(P.CaptionPanel(detail)).includes('sao chép'), 'caption missing');
const log = String(P.LogPanel(detail));
assert(log.includes('tóm tắt') && !log.includes('>raw<') && log.includes('local_*.log'), 'log panel');
const tabsHtml = String(ArtifactTabs(detail, 'scenes'));
assert(tabsHtml.includes('data-tab="scenes"') && tabsHtml.includes('s01 · 0:00–0:03'), 'artifact tabs');
const ns = String(NextStep(detail));
assert(ns.includes('bạn duyệt') && ns.includes('./scripts/stage.sh approve 0003 --angle a1'), 'next step review');
assert(String(NextStep({ ...detail, card: { ...detail.card, view: 'done' } })) === '', 'next step done');
{
  const pend = { ...detail, card: { ...detail.card, view: 'pending', stage: 'scene_plan' } };
  const q = String(NextStep({ ...pend, queue: { next: 'assets', busy: { job: '0020', stage: 'script' }, ahead: [], blocked: null, agent: false } }));
  assert(q.includes('Xếp hàng') && q.includes('#0020') && q.includes('runner đang bận') && q.includes('tự chạy'), 'queued: next step + busy runner');
  assert(String(QueueLine({ next: 'assets', busy: null, ahead: ['0019'], blocked: 'gpu', agent: false }, 'x')).includes('GPU đang bận')
    && String(QueueLine({ next: 'assets', busy: null, ahead: ['0019'], blocked: null }, 'x')).includes('#0019'), 'queued: gpu / jobs ahead');
  assert(String(NextStep({ ...pend, agent: { stage: 'package', prompt: 'p' } })).includes('agent chat'), 'waiting agent: says so');
  const { StepPanel } = await import(`${root}/ui/js/components/job/StepPanel.js`);
  const wa = { ...pend, card: { ...pend.card, via: 'line', stage: 'intake', state: 'waiting_agent' }, agent: { stage: 'intake', prompt: 'Làm tiếp job 0024 …' } };
  const sp = String(StepPanel(wa, 'intake', {}));
  assert(sp.includes('data-copy="Làm tiếp job 0024 …"') && sp.includes('Chờ agent chat làm bước') && !sp.includes('Job do runner điều khiển'), 'step waiting for the agent: prompt to copy there');
  assert(String(StepPanel(wa, 'research', {})).includes('Job do runner điều khiển'), 'other steps: runner note');
  assert(String(VideoCard({ ...job, state: 'waiting_agent', view: 'pending' })).includes('💬 Chờ agent chat') && !String(VideoCard(job)).includes('Chờ agent chat'), 'card: waiting for the agent');
}
assert(String(DrawerHeader(detail)).includes('#0003') && !String(DrawerHeader(detail)).includes('Xem video'), 'drawer header');
assert(P.safeUrl(' JAVASCRIPT:x') === '' && P.safeUrl('http://a.b') === 'http://a.b', 'safeUrl');

// ---- step 5: actions + create form
const { ApprovalPanel, JobActions } = await import(`${root}/ui/js/components/job/ApprovalPanel.js`);
{
  const run = String(JobActions({ card: { id: '0020', via: 'line', view: 'running', stage: 'script', series: { id: 'S07', state: 'running' } } }));
  assert(run.includes('data-act="pause"') && run.includes('Tạm dừng job') && run.includes('Tạm dừng series') && run.includes('Tạm dừng job)'), 'job pause beside series pause');
  assert(!String(JobActions({ card: { id: '0020', via: 'line', view: 'paused', stage: 'script' } })).includes('data-act="pause"')
    && !String(JobActions({ card: { id: '0020', via: 'ui-local', view: 'running', stage: 'script' } })).includes('data-act="pause"'), 'no pause when paused / local job');
}
const { CreateVideoForm } = await import(`${root}/ui/js/components/forms/CreateVideoForm.js`);
const propDetail = { ...detail, card: { ...detail.card, view: 'review', stage: 'proposal', via: 'line' },
  proposal: { concept_options: [{ id: 'a1', title: 'Sốc', hook: 'h1' }, { id: 'a2', title: 'Phá mẹo', hook: '<i>h2</i>' }], selected_concept: 'a2' } };
const ap = String(ApprovalPanel(propDetail));
assert(ap.includes('data-act="pick" data-angle="a1"') && ap.includes('a2 · Phá mẹo ⭐ đề xuất') && ap.includes('&lt;i&gt;h2'), 'approval: angles');
assert(ap.includes('data-act="feedback"') && ap.includes('data-act="cancel"') && ap.includes('data-action="job-delete"'), 'approval: line job has feedback + cancel');
const apLocal = String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, via: 'local' } }));
assert(!apLocal.includes('data-act="feedback"') && !apLocal.includes('data-act="cancel"'), 'approval: local job has no runner-only actions');
assert(apLocal.includes('data-task-form="stage_run"') && apLocal.includes('name="stage" value="proposal"') && apLocal.includes('Viết lại 3 góc bằng model local'), 'approval: local proposal → redo with local model');
const apLocalScript = String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, via: 'local', stage: 'script' } }));
assert(apLocalScript.includes('Duyệt Kịch bản') && apLocalScript.includes('name="stage" value="script"') && apLocalScript.includes('Làm lại Kịch bản bằng model local') && apLocalScript.includes('name="auto"'), 'approval: local script → approve or redo');
const apLocalAssets = String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, via: 'local', stage: 'assets' } }));
assert(apLocalAssets.includes('data-then="render"') && !apLocalAssets.includes('data-pick="ai"'), 'approval: local assets → approve then render');
assert(!String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, stage: 'assets' } })).includes('data-then'), 'approval: runner renders by itself');
const apLocalCompose = String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, via: 'local', stage: 'compose' } }));
assert(apLocalCompose.includes('Duyệt Render') && apLocalCompose.includes('Render lại') && !apLocalCompose.includes('data-task-form="stage_run"'), 'approval: local compose');
const apAssets = String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, stage: 'assets' } }));
assert(apAssets.includes('Duyệt → render') && apAssets.includes('data-pick="ai"'), 'approval: assets gate');
const apDraft = String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, view: 'draft', via: 'local', stage: 'script' } }));
assert(apDraft.includes('Giao cho runner') && apDraft.includes('data-act="resume"'), 'approval: draft → hand to runner');
const apRun = String(ApprovalPanel({ ...propDetail, card: { ...propDetail.card, view: 'running' } }));
assert(apRun.includes('disabled title="Đang chạy') && apRun.includes('data-act="cancel"'), 'approval: running cannot be deleted');
const form = String(CreateVideoForm({ characters: [{ id: 'an-kinh-den', name: 'An', lora: 'lora/anvn.safetensors' }],
  status: { creative_mode: 'local', quota: { today: 3, limit: 3 }, gates: ['proposal', 'assets'] }, values: { topic: '"x' } }));
assert(form.includes('value="an-kinh-den"') && form.includes('An · có LoRA') && form.includes('Model local'), 'create form: characters + mode');
assert(form.includes('đã đủ, job mới xếp hàng') && form.includes('value="&quot;x"') && form.includes('name="music" value="ai"'), 'create form: quota + escape + music');

// ---- step 6: overview pages
const C = await import(`${root}/ui/js/components/common.js`);
const { Stats } = await import(`${root}/ui/js/views/DashboardView.js`);
const { CharacterCard } = await import(`${root}/ui/js/views/CharactersView.js`);
const { TrackList, UploadForm, UseForm } = await import(`${root}/ui/js/views/MusicView.js`);
const V = await import(`${root}/ui/js/views/VoicesView.js`);
const { VoiceSamples } = V;
const { StatusCard, ServiceStatusCard, ConfigCard, PublicUrlCard, PublicState } = await import(`${root}/ui/js/views/SystemView.js`);
const st = String(Stats({ ...status, gpu: { name: 'RTX 3050', util_pct: 98, mem_used_mb: 5900, mem_total_mb: 6144 } }, { all: 8, running: 1, review: 2, done: 5, failed: 1, paused: 0 }));
assert(st.includes('1/3') && st.includes('#0002 · Giọng · ảnh · nhạc') && st.includes('98%') && st.includes('href="#/videos?view=review"'), 'dashboard stats');
const jt = String(C.JobTable([{ ...job, topic: '<b>x</b>', updated: Date.now() / 1000 }]));
assert(jt.includes('href="#/videos/0001"') && jt.includes('&lt;b&gt;x') && jt.includes('Hoàn tất'), 'job table');
const evl = String(C.EventList([{ ts: Date.now() / 1000, job_id: '0002', kind: 'state:running', detail: '<img onerror=1>' }]));
assert(evl.includes('state:running') && evl.includes('&lt;img') && evl.includes('arrow-right-left'), 'event list');
assert(String(C.CommandBlock('./run.sh "x"')).includes('data-copy="./run.sh &quot;x&quot;"'), 'command block copy attr');
const An = { id: 'an-kinh-den', name: 'An', description: 'An, a woman', identity: '', prompt: 'An smiling', trigger: 'anvn', seed: 4, strength: 0, lora_scale: 1,
  ref: 'sample-seed4-ref0.5.png', images: [{ name: 'sample-seed4-ref0.5.png', mtime: 11 }, { name: 'a"b.png', mtime: 12 }], samples: [],
  dataset: 22, dataset_files: [{ name: 'shot_01.png', mtime: 5, caption: 'photo of anvn woman, <b>' }], lora: null, tasks: [],
  train: { prepared: true, res: 384, steps_total: 594, last_step: 150, previews: [], min_images: 10, good_images: 15 } };
const cc = String(CharacterCard(An));
assert(cc.includes('href="#/characters/an-kinh-den"') && cc.includes('/api/characters/an-kinh-den/file/sample-seed4-ref0.5.png?v=11'), 'character card: link + cover');
assert(cc.includes('✔ Ảnh ref') && cc.includes('✔ Dataset') && cc.includes('bước 150/594') && cc.includes('4 LoRA'), 'character card: steps');
const cc2 = String(CharacterCard({ ...An, ref: null, images: [], dataset: 3, dataset_files: [], lora: 'lora/xvn.safetensors', train: { min_images: 10 },
  tasks: [{ id: 9, kind: 'char_train', title: 'Train LoRA x', state: 'running' }] }));
assert(cc2.includes('3 ảnh (cần ≥ 10)') && cc2.includes('✔ LoRA') && cc2.includes('data-task-open="9"') && cc2.includes('user-round'), 'character card: lora + task chip');
{
  const CP = await import(`${root}/ui/js/components/character/PictureGallery.js`);
  const DP = await import(`${root}/ui/js/components/character/DatasetPanel.js`);
  const LP = await import(`${root}/ui/js/components/character/LoraPanel.js`);
  const CF = await import(`${root}/ui/js/components/character/CharacterForm.js`);
  const g = String(CP.PictureGallery(An));
  assert(g.includes('>ref<') && g.includes('data-char-act="unref"') && g.includes('data-name="a&quot;b.png"') && g.includes('data-path="a&quot;b.png"'), 'gallery: ref + escaped actions');
  assert(!g.includes('data-path="sample-seed4-ref0.5.png"'), 'gallery: no delete on the ref');
  const pf = String(CP.PreviewForm(An));
  assert(pf.includes('data-task-form="char_preview"') && pf.includes('name="character" value="an-kinh-den"') && pf.includes('sample-seed4-ref0.5.png (ref)'), 'preview form');
  const dg = String(DP.DatasetGrid(An));
  assert(dg.includes('file/dataset/shot_01.png?v=5') && dg.includes('data-path="dataset/shot_01.png"') && dg.includes('&lt;b&gt;'), 'dataset grid');
  assert(String(DP.DatasetGrid({ ...An, tasks: [{ kind: 'char_train' }] })).includes('disabled'), 'dataset locked while training');
  assert(String(DP.DatasetForm({ ...An, ref: null })).includes('Cần ảnh ref trước'), 'dataset needs ref');
  const lt = String(LP.LoraTools(An));
  assert(lt.includes('data-task-form="char_train"') && lt.includes('Train tiếp') && lt.includes('data-task-confirm="Train chạy hàng chục giờ'), 'lora tools: train confirm');
  assert(lt.includes('data-task-kind="char_check"') && lt.includes('Chuẩn bị lại') && lt.includes('Export LoRA'), 'lora tools: prepare/check/export');
  assert(String(LP.LoraTools({ ...An, dataset: 3, train: { min_images: 10 } })).includes('Dataset cần ≥ 10 ảnh'), 'lora: prepare needs dataset');
  const ls = String(LP.LoraState(An));
  assert(ls.includes('bước <b>150</b> / 594') && ls.includes('width:25%') && ls.includes('chưa có'), 'lora state');
  const ef = String(CF.EditCharacterForm({ ...An, description: 'An, "x"' }));
  assert(ef.includes('data-char-form="edit"') && ef.includes('An, &quot;x&quot;') && ef.includes('>An smiling<'), 'edit form');
  assert(String(CF.NewCharacterForm()).includes('name="id"') && String(CF.NewCharacterForm()).includes('đã đồng ý'), 'new form');
  const { CharacterDetail } = await import(`${root}/ui/js/views/CharactersView.js`);
  const cd = String(CharacterDetail(An));
  assert(cd.includes('Tạo ảnh mẫu') && cd.includes('Tải vào dataset') && cd.includes('LoRA nhân vật') && !cd.includes('CommandBlock'), 'character detail');
}
const tl = String(TrackList([{ name: 'lofi #1.wav', size: 11136078, mtime: Date.now() / 1000, note: 'Nguồn: AI' }]));
assert(tl.includes('/api/music/file/lofi%20%231.wav') && tl.includes('10.6 MB') && tl.includes('mới nhất'), 'track list');
assert(String(VoiceSamples(null)).includes('Chưa có video'), 'voice samples empty');
const vs = String(VoiceSamples({ card: { id: '0001' }, assets: { voice: { provider: 'vieneu', voice: 'Trúc Ly', sections: [{ section_id: 'hook', file: 'assets/voice/hook.wav', duration_s: 3.5 }] } } }));
assert(vs.includes('/api/jobs/0001/file/assets/voice/hook.wav') && vs.includes('Trúc Ly'), 'voice samples');
const sc = String(StatusCard({ ...status, gates: ['proposal'], gpu: null, ollama: { up: false, loaded: [] } }));
assert(sc.includes('Model local') && sc.includes('Không chạy') && sc.includes('Không có GPU'), 'system status');
assert(String(StatusCard(null, 'down')).includes('Mất kết nối'), 'system status error');
const svc = String(ServiceStatusCard({ catalog: { state: 'up', pid: 123, port: 8101, restarts: 0 },
  creative: { state: 'failed', pid: null, port: 8102, restarts: 3 } }));
assert(svc.includes('Danh mục') && svc.includes('Đang chạy') && svc.includes('pid 123') && svc.includes('Lỗi')
  && svc.includes('khởi động lại 3 lần'), 'service process status');
const cf = String(ConfigCard({ paths: { data: '/p/projects' }, config: { limits: { max_videos_per_day: 3 }, tts: { voice: '<v>' } } }));
assert(cf.includes('max_videos_per_day') && cf.includes('&lt;v&gt;') && cf.includes('Thư mục job'), 'config card');

// ---- phase 2 step 1: background tasks
const { cleanLog, TaskBadge } = await import(`${root}/ui/js/components/TaskLog.js`);
const { TaskButton, EquivalentCommand } = await import(`${root}/ui/js/components/TaskButton.js`);
const { TaskTable } = await import(`${root}/ui/js/components/TaskTray.js`);
assert(cleanLog('\x1b[32m✔\x1b[0m ok\n 10%\r 50%\r100%\nend') === '✔ ok\n100%\nend', 'cleanLog: ansi + progress bars');
assert(String(TaskBadge('running')).includes('Đang chạy') && String(TaskBadge('failed')).includes('Lỗi'), 'task badge');
const taskBtn = String(TaskButton({ kind: 'render', params: { job: '0003', preview: 15 }, label: 'Render', confirm: 'Chạy "render"?' }));
assert(taskBtn.includes('data-task-kind="render"') && taskBtn.includes('data-task-params="{&quot;job&quot;:&quot;0003&quot;,&quot;preview&quot;:15}"'), 'task button params');
assert(taskBtn.includes('data-task-confirm="Chạy &quot;render&quot;?"'), 'task button confirm escaped');
assert(String(EquivalentCommand('make check')).includes('lệnh tương đương'), 'equivalent command');
const tt = String(TaskTable([{ id: 7, title: 'make check', state: 'done', gpu: false, job_id: null, created: Date.now() / 1000, started: Date.now() / 1000 - 65, ended: Date.now() / 1000 }]));
assert(tt.includes('data-task-open="7"') && tt.includes('1:05') && tt.includes('Xong'), 'task table');
const tbar = String(TopbarStatus({ status: { ...status, tasks: { running: [{ id: 3, title: 'Render #0003' }], queued: 2 } } }));
assert(tbar.includes('data-action="open-tasks"') && tbar.includes('1 tác vụ · 2 chờ') && tbar.includes('Render #0003'), 'topbar tasks pill');

// ---- phase 2 step 2: job tools
const { JobTools } = await import(`${root}/ui/js/components/job/JobTools.js`);
const localDetail = { ...detail, card: { ...detail.card, view: 'draft', via: 'local', stage: 'script' }, assets: null, files: {},
  character: { name: 'An', preset: '/x/library/characters/an-kinh-den' } };
const jt2 = String(JobTools(localDetail, { characters: [{ id: 'an-kinh-den', name: 'An' }, { id: 'b', name: 'B', lora: 'l' }] }));
assert(jt2.includes('data-task-form="stage_run"') && jt2.includes('name="stage" value="script"') && jt2.includes('Làm Kịch bản bằng model') && jt2.includes('data-task-form="assets"'), 'job tools forms');
assert(jt2.includes('value="an-kinh-den" selected') && jt2.includes('B · có LoRA') && jt2.includes('đang dùng: <b>An</b>'), 'job tools character');
assert(jt2.includes('data-task-kind="render"') && /data-task-kind="render"[^>]*disabled/s.test(jt2), 'render disabled without assets');
assert(String(JobTools({ ...localDetail, card: { ...localDetail.card, via: 'line' } })).includes('Job do runner điều khiển'), 'line job: no tools');
const nsLocal = String(NextStep(localDetail));
assert(nsLocal.includes('data-task-kind="stage_run"') && nsLocal.includes('Làm Kịch bản bằng model local') && nsLocal.includes('lệnh tương đương'), 'next step button');
const nsAssets = String(NextStep({ ...localDetail, card: { ...localDetail.card, stage: 'assets' } }));
assert(nsAssets.includes('data-task-kind="assets"'), 'next step assets button');
const scLocal = String(P.ScenesPanel({ ...localDetail, scene_plan: detail.scene_plan }));
assert(scLocal.includes('data-task-form="assets"') && scLocal.includes('name="redo" value="s01"') && scLocal.includes('data-task-require="redo"') && scLocal.includes('name="only" value="images"'), 'scene picker');
assert(!String(P.ScenesPanel({ ...detail, card: { ...detail.card, via: 'line' } })).includes('name="redo"'), 'no scene picker for runner jobs');

// ---- phase 2 step 3: music library
const tl3 = String(TrackList([{ name: 'a "b".mp3', size: 100, mtime: Date.now() / 1000, note: '', duration_s: 127 }]));
assert(tl3.includes('data-music="use" data-name="a &quot;b&quot;.mp3"') && tl3.includes('2:07') && tl3.includes('Chưa ghi nguồn'), 'track actions');
assert(String(UploadForm(50)).includes('data-music-form="upload"') && String(UploadForm(50)).includes('≤ 50 MB'), 'upload form');
const uf = String(UseForm('lofi.mp3', [{ id: '0003', topic: 'T', via: 'local' }, { id: '0005', topic: 'L', via: 'line' }],
  { job: '0003', label: '0:21 → 1:23 (62s)', reason: 'đoạn đều', from_s: 21, length_s: 62, needed_s: 61.2, total_s: 100 }));
assert(uf.includes('value="0003" selected') && uf.includes('#0005 · L (LINE)') && uf.includes('value="0:21"') && uf.includes('value="62"'), 'use form prefilled');

// ---- phase 2 step 4: Kho giọng by button
{
  const tts = { provider: 'vieneu', fallback: 'zerotts', voice: 'Trúc Ly', sample_rate: 48000, syllables_per_s: 4.75 };
  const lists = { vieneu: { listed: Date.now() / 1000, voices: [{ id: 'Trúc Ly', label: 'Nữ · miền Nam' }, { id: 'Hải "Đăng"', label: 'Hải "Đăng"' }] }, zerotts: null };
  const vl = String(V.VoiceList('vieneu', lists.vieneu, tts));
  assert(vl.includes('đang dùng') && vl.includes('data-voice-act="use" data-provider="vieneu" data-voice="Hải &quot;Đăng&quot;"'), 'voice list: current + escaped use button');
  assert(vl.includes('data-voice-act="try"') && vl.includes('data-task-kind="tts_voices"') && vl.includes('Tải lại danh sách'), 'voice list: try + refresh task');
  const empty = String(V.VoiceList('zerotts', null, tts));
  assert(empty.includes('Lấy danh sách giọng') && empty.includes('&quot;provider&quot;:&quot;zerotts&quot;'), 'voice list: empty → task button');
  const tf = String(V.TryForm(tts, lists));
  assert(tf.includes('data-voice-form="try"') && tf.includes('value="Trúc Ly"') && tf.includes('<option value="vieneu" selected') && tf.includes('maxlength="600"'), 'try form');
  assert(!tf.includes('CommandBlock') && tf.includes('lệnh tương đương'), 'try form: command folded away');
  const sl = String(V.SampleList([{ provider: 'zerotts', voice: 'maichi', name: 'zerotts-maichi.wav', mtime: 1700000000.7, audio_s: 21.4, rtf: 0.5 }], tts));
  assert(sl.includes('/api/voices/sample/zerotts-maichi.wav?v=1700000001') && sl.includes('data-voice="maichi"') && sl.includes('RTF 0.5'), 'sample list');
  assert(String(V.SampleList([], tts)).includes('Chưa có bản đọc thử'), 'sample list empty');
  assert(String(V.CurrentVoice(tts)).includes('VieNeu-TTS') && String(V.CurrentVoice(tts)).includes('Phần: chỉ giọng'), 'current voice');
}

// ---- phase 2 step 6: Giải phóng VRAM + no mandatory command left
{
  const VB = await import(`${root}/ui/js/components/VramButton.js`);
  assert(String(VB.VramButton()).includes('data-action="free-vram"'), 'vram button');
  assert(VB.vramMessage({ freed: ['qwen3:4b'], gpu: { mem_used_mb: 900, mem_total_mb: 6144 } }) === 'Đã dỡ qwen3:4b khỏi VRAM · GPU 900/6144 MB', 'vram message freed');
  assert(VB.vramMessage({ freed: [], note: 'Ollama không nạp model nào', gpu: null }) === 'Ollama không nạp model nào', 'vram message nothing');
  const sc = String(StatusCard({ ...status, gates: ['proposal'], gpu: null, ollama: { up: true, loaded: ['qwen3:4b'] } }));
  assert(sc.includes('qwen3:4b') && sc.includes('data-action="free-vram"'), 'status card: unload button when a model is loaded');
  const { NextStep } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  const failedAssets = String(NextStep({ card: { ...job, via: 'local', view: 'failed', stage: 'assets' }, store: null, assets: null }));
  assert(failedAssets.includes('data-task-kind="assets"') && failedAssets.includes('Chạy lại'), 'next step: failed assets → button');
  const failedLine = String(NextStep({ card: { ...job, via: 'line', view: 'failed', stage: 'assets' }, store: null }));
  assert(failedLine.includes('Chạy tiếp') && !failedLine.includes('data-task-kind'), 'next step: LINE job → Hành động');
}

{
  const { Outcome } = await import(`${root}/ui/js/components/TaskLog.js`);
  assert(String(Outcome({ state: 'done', rc: 0 }, 0)).includes('Đã xong (exit 0)'), 'outcome done fast');
  assert(String(Outcome({ state: 'done', rc: 0 }, 95)).includes('sau 1 phút 35s'), 'outcome done duration');
  assert(String(Outcome({ state: 'failed', rc: 2 }, 3)).includes('exit 2'), 'outcome failed');
}

{
  const { MusicChoice } = await import(`${root}/ui/js/components/forms/CreateVideoForm.js`);
  const tracks = [{ name: 'lofi "đêm".mp3', duration_s: 95 }, { name: 'b.wav' }];
  const m = String(MusicChoice(tracks, {}));
  assert(m.includes('value="track" checked') && m.includes('Chọn bài trong thư viện') && m.includes('lofi &quot;đêm&quot;.mp3 · 1:35'), 'music: track default when library has songs');
  assert(m.includes('/api/music/file/lofi%20%22%C4%91%C3%AAm%22.mp3'), 'music: preview of the first track');
  const m2 = String(MusicChoice(tracks, { music_mode: '', music_track: 'b.wav' }));
  assert(m2.includes('<input type="radio" name="music" value="" checked') && m2.includes('value="b.wav" selected') && m2.includes('hidden'), 'music: user choice kept');
  const m3 = String(MusicChoice([], {}));
  assert(!m3.includes('value="track"') && m3.includes('Thư viện nhạc trống') && m3.includes('value="" checked'), 'music: empty library → ask');
}

{
  const E = await import(`${root}/ui/js/components/EngineBadge.js`);
  assert(E.stageEngine('script', { engine: 'local', model: 'qwen3:4b' }, 'claude').key === 'local', 'engine: what really made it wins');
  assert(E.stageEngine('script', null, 'claude').key === 'claude' && !E.stageEngine('script', null, 'claude').actual, 'engine: planned');
  assert(E.stageEngine('assets', null, 'claude').key === 'tool', 'engine: assets = machine');
  const b = String(E.EngineBadge('research', null, 'local'));
  assert(b.includes('Model local') && b.includes('border-dashed') && b.includes('sẽ làm bằng'), 'badge planned');
  assert(String(E.EngineBadge('research', { engine: 'claude' }, 'local')).includes('đã làm bằng Claude CLI'), 'badge actual');
  const t = String(E.EngineTable('claude'));
  assert(t.includes('Claude') && t.includes('VieNeu-TTS') && t.includes('Model local') && t.includes('Agent chat'), 'engine table');
  const { PipelineSteps } = await import(`${root}/ui/js/components/job/PipelineSteps.js`);
  const ps = String(PipelineSteps({ stages: [{ stage: 'research', status: 'completed', engine: { engine: 'local' } }, { stage: 'script', status: null }, { stage: 'assets', status: null }], current: 'script', planned: 'claude' }));
  assert(ps.includes('Model local') && ps.includes('Claude') && ps.includes('Máy'), 'pipeline steps show engines');
}

// ---- engine & model (docs/ENGINE-PLAN.md P2)
{
  const EP = await import(`${root}/ui/js/components/EnginePicker.js`);
  const EE = await import(`${root}/ui/js/components/EngineEditor.js`);
  const E = await import(`${root}/ui/js/components/EngineBadge.js`);
  const { JobEngine } = await import(`${root}/ui/js/components/job/JobEngine.js`);
  const cat = {
    engines: [{ id: 'claude', label: 'Claude' }, { id: 'local', label: 'Local-AI' }, { id: 'chat', label: 'Agent chat' }],
    claude: { available: true, models: [{ id: '', label: 'Mặc định của Claude CLI' }, { id: 'opus', label: 'Claude Opus' }] },
    local: { gateway: true, agent_dir: '/x', sources: [
      { id: 'ollama', label: 'Ollama · máy này', external: false, models: [{ id: 'qwen3:4b', label: 'qwen3:4b' }] },
      { id: 'a1', label: 'Google Gemini · Acc', external: true, models: [{ id: 'api:a1:gemini-x', label: 'gemini-x' }, { id: 'api:a1:busy', label: 'busy', note: '⛔ hết quota hôm nay', blocked: true }] }] },
    default: { engine: 'claude', detected: 'claude', creative: {}, local_model: '' },
    stages: { intake: { engine: 'claude', model: '', source: 'máy' }, research: { engine: 'local', model: 'api:a1:gemini-x', source: 'config · bước', model_source: 'config · bước' },
      proposal: { engine: 'claude', model: '', source: 'máy' }, script: { engine: 'claude', model: 'opus', source: 'config', model_source: 'config' },
      scene_plan: { engine: 'claude', model: '', source: 'máy' }, package: { engine: 'claude', model: '', source: 'máy' } },
  };
  const f = String(EP.EngineFields(cat, { prefix: 'job_', value: { engine: 'local', model: 'api:a1:gemini-x' }, inherit: { engine: 'claude' } }));
  assert(f.includes('name="job_engine"') && f.includes('<option value="local" selected') && f.includes('Theo mặc định (Claude)'), 'picker: engine');
  assert(f.includes('<option value="a1" selected') && f.includes('value="api:a1:gemini-x"') && /value="api:a1:gemini-x"[^>]*selected/.test(f) && /value="api:a1:busy"[^>]*disabled>busy ⛔/.test(f), 'picker: source → models, blocked disabled');
  assert(!/data-ep="note" class="[^"]*hidden/.test(f) && /data-ep="claude" class="[^"]*hidden/.test(f), 'picker: external note shown, claude hidden');
  const lo = String(EP.EngineFields(cat, { localOnly: true, value: {}, inherit: { engine: 'local', model: 'qwen3:4b' } }));
  assert(!lo.includes('name="engine"') && lo.includes('name="model"') && lo.includes('Theo mặc định (qwen3:4b)'), 'picker: local only (run button)');
  assert(EP.sourceOf(cat, 'api:zz:gone') === 'zz' && EP.sourceOf(cat, '') === 'ollama', 'picker: source of a model');
  assert(String(EP.ModelOptions(cat, 'a1', 'api:a1:old')).includes('api:a1:old (không còn trong danh sách)'), 'picker: keeps an unknown saved model');
  const ed = String(EE.CreativeEditor(cat, cat));
  assert(ed.includes('data-action="save-creative"') && ed.includes('name="research.engine"') && ed.includes('theo config · bước') && ed.includes('Lưu vào config'), 'creative editor');
  assert(String(EE.CreativeEditor({ ...cat, local: { ...cat.local, gateway: false } }, cat)).includes('bash scripts/dev_ui.sh'), 'creative editor: gateway down hint');
  const b = String(E.EngineBadge('research', null, { engine: 'local', model: 'api:a1:gemini-x' }));
  assert(b.includes('>gemini-x<') && b.includes('sẽ làm bằng Ollama') && b.includes('api:a1:gemini-x'), 'badge: planned model, short label');
  assert(E.shortModel('qwen3:14b') === 'qwen3:14b' && E.shortModel('api:a:google/gemini-4:free') === 'gemini-4:free', 'badge: short model names');
  const je = String(JobEngine({ engine_plan: { engine: 'claude', claude_model: 'opus' }, stages: [{ stage: 'script', status: null, planned: cat.stages.script }] }, cat));
  assert(je.includes('name="je_engine"') && je.includes('value="opus" selected') && je.includes('Lưu cho job') && je.includes('Kịch bản'), 'job engine');
  assert(je.includes('name="je_fallback_0_model"') && !je.includes('Lưu &amp; chạy tiếp') && !je.includes('Lưu & chạy tiếp'), 'job engine: fallbacks, no resume while running');
  {
    const P = await import(`${root}/ui/js/components/job/panels.js`);
    const lib = [{ name: 'lofi.wav', duration_s: 58 }, { name: 'cute.mp3', duration_s: 97 }];
    const mai = String(P.MusicAiStop({ music_ai: { tracks: ['cute.mp3'] }, music_pick: { mode: 'switch', need_s: 67 }, music_library: lib,
      asset_status: { progress: { steps: { music: 'running' } } } }));
    assert(mai.includes('data-act="music_switch"') && mai.includes('data-pick="track"') && mai.includes('value="cute.mp3"')
      && mai.includes('Tự chọn bài hợp nhất') && mai.includes('ACE-Step đang tạo nhạc') && mai.includes('/api/music/file/cute.mp3'), 'stop AI music → pick a track');
    assert(mai.includes('ngắn hơn video ~9s') && mai.includes('đủ dài') && mai.includes('name="music_from"'), 'picker: length vs video, cut fields');
    const ch = String(P.MusicPicker({ music_pick: { mode: 'choose', need_s: 67 }, music_library: lib, files: { music: 'assets/music/music.wav' } }));
    assert(ch.includes('data-act="music"') && ch.includes('Dùng bài này') && /value="lofi.wav" checked/.test(ch) && ch.includes('render lại'), 'picker: change music of a made video');
    assert(String(P.MusicPicker({ music_pick: { mode: 'choose' }, music_library: [] })).includes('Thư viện nhạc trống') && P.MusicPicker({}) === '', 'picker: empty / not now');
  }
  const jq = String(JobEngine({ card: { view: 'paused', reason: 'model_quota' }, engine_plan: { engine: 'local', model: 'api:a1:gemini-x' }, stages: [] }, cat));
  assert(jq.includes('value="resume"') && jq.includes('hết quota'), 'job engine: quota-paused → save & run on');
}

// ---- E1 (docs/STEP-EDIT-PLAN.md): clickable steps + detail of one step
{
  const SP = await import(`${root}/ui/js/components/job/StepPanel.js`);
  const { PipelineSteps } = await import(`${root}/ui/js/components/job/PipelineSteps.js`);
  const ps = String(PipelineSteps({ stages, current: 'proposal', selected: 'script' }));
  assert(ps.includes('data-action="select-step" data-stage="script" role="button" tabindex="0" aria-pressed="true"') && ps.includes('ring-indigo-500'), 'steps: clickable, selected ring');
  assert(SP.defaultStep(detail) === 'proposal' && SP.defaultStep({ ...detail, card: { ...detail.card, view: 'done', stage: null } }) === 'compose', 'default step: waiting / video');
  assert(SP.defaultStep({ ...detail, card: { ...detail.card, stage: null, view: 'draft' } }) === 'proposal', 'default step: first not done');
  assert(SP.TAB_TO_STEP.scenes === 'scene_plan' && SP.TAB_TO_STEP.media === 'assets', 'old tab links');
  const prop = String(SP.StepPanel(detail, 'proposal'));
  assert(prop.includes('3. Góc video') && prop.includes('Chờ duyệt') && prop.includes('data-act="pick" data-angle="a1"') && prop.includes('border-amber-500/40'), 'step: waiting step shows approval');
  assert(prop.includes('name="stage" value="proposal"') && prop.includes('Làm Góc video bằng model'), 'step: redo with model for that step');
  const script = String(SP.StepPanel(detail, 'script'));
  assert(script.includes('90/100') && !script.includes('data-act="pick"') && script.includes('name="stage" value="script"'), 'step: script content, no approval of another step');
  const brief = String(SP.StepPanel(detail, 'intake', { characters: [{ id: 'an', name: 'An' }] }));
  assert(brief.includes('Chủ đề') && brief.includes('data-action="set-character"'), 'step: brief + character tool');
  const assets = String(SP.StepPanel(detail, 'assets'));
  assert(assets.includes('data-task-form="assets"') && assets.includes('Giải phóng VRAM'), 'step: assets tool');
  assert(String(SP.StepPanel(detail, 'compose')).includes('data-task-kind="render"'), 'step: render tool');
  assert(String(SP.StepPanel(detail, 'edit')).includes('Dựng và Render chạy cùng'), 'step: edit explains it renders with compose');
  const line = String(SP.StepPanel({ ...detail, card: { ...detail.card, via: 'line' } }, 'script'));
  assert(line.includes('Job do runner điều khiển') && !line.includes('data-task-form'), 'step: runner job has no local tools');
  const { DrawerHeader } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  const dh = String(DrawerHeader(detail));
  assert(dh.includes('data-action="open-log"') && dh.includes('data-action="job-delete"'), 'header: log + job actions');
}

// ---- E2: bản phát hành / bản nháp, redo confirm, history
{
  const RB = await import(`${root}/ui/js/components/job/ReleaseBar.js`);
  const { VersionList, DrawerHeader } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  const { VideoCard } = await import(`${root}/ui/js/components/VideoCard.js`);
  const doneStages = RB.ORDER.map((s) => ({ stage: s, status: 'completed' }));
  const rel1 = { current: 1, releases: [{ v: 1 }], draft: null, all_done: true, left: [], video: 'releases/v1/final.mp4' };
  assert(String(RB.ReleaseBar({ release: rel1 })).includes('Bản phát hành v1') && String(RB.ReleaseBar({ release: rel1 })).includes('mở bản nháp v2'), 'release bar: released');
  const draft = { ...rel1, draft: { v: 2, from: 1 }, all_done: false, left: ['assets', 'compose'] };
  const rb = String(RB.ReleaseBar({ release: draft }));
  assert(rb.includes('Bản nháp v2') && rb.includes('còn 2 bước') && /data-action="release-publish"[^>]*disabled/.test(rb) && rb.includes('data-action="play-release"') && rb.includes('Huỷ nháp'), 'release bar: draft');
  assert(!/release-publish" disabled/.test(String(RB.ReleaseBar({ release: { ...draft, all_done: true, left: [] } }))), 'release bar: publish when all done');
  assert(String(RB.ReleaseBar({ release: { current: null, releases: [], draft: null, all_done: true } })).includes('bản phát hành v1'), 'release bar: done before releases');
  assert(String(RB.ReleaseBar({ release: { current: null, releases: [], draft: null, all_done: false } })) === '', 'release bar: unfinished job');
  const rc = RB.redoConfirm({ stages: doneStages, release: rel1 }, 'script');
  assert(rc.includes('Cảnh, Giọng · ảnh · nhạc, Dựng, Render, Caption') && rc.includes('mở bản nháp v2'), 'redo confirm: later steps + draft');
  assert(RB.redoConfirm({ stages: [{ stage: 'intake', status: 'completed' }], release: { current: null, releases: [], all_done: false } }, 'intake') === '', 'redo confirm: nothing after → no confirm');
  const SP = await import(`${root}/ui/js/components/job/StepPanel.js`);
  const sp = String(SP.StepPanel({ ...detail, stages: doneStages.map((s) => (s.stage === 'script' ? { ...s, versions: 2 } : s)), release: rel1 }, 'script'));
  assert(sp.includes('data-action="step-history" data-stage="script"') && sp.includes('Lịch sử (2)') && sp.includes('data-task-confirm="Làm lại Kịch bản.'), 'step: history + confirm');
  const vl = String(VersionList('script', [{ id: '2026x', at: '2026-11-22T10:00:00', by: 'UI', note: 'sửa tay trên UI', files: ['script.json'] }]));
  assert(vl.includes('data-version="2026x" data-stage="script"') && vl.includes('sửa tay trên UI'), 'version list');
  assert(String(DrawerHeader({ ...detail, release: draft })).includes('Bản nháp v2'), 'header shows the draft');
  assert(String(VideoCard({ ...job, release: { current: 1, draft: 2 } })).includes('Nháp v2'), 'card: draft badge');
  const E = await import(`${root}/ui/js/components/EngineBadge.js`);
  assert(String(E.EngineBadge('script', { engine: 'human' }, 'claude')).includes('Bạn sửa'), 'badge: edited by hand');
}

// ---- E3: script editor
{
  const SE = await import(`${root}/ui/js/components/job/ScriptEditor.js`);
  const SP = await import(`${root}/ui/js/components/job/StepPanel.js`);
  assert(SE.syllables('Chỉ hai mươi tư giờ [cười] thức.') === 6 && SE.syllables('24h — 10%!') === 2, 'syllables like the server');
  const sc = { title: 'T "x"', sections: [{ id: 'hook', kind: 'hook', start_s: 0, end_s: 3, narration: 'Một hai ba bốn', on_screen_text: '<b>', sources: ['f01'] },
    { id: 'cta', kind: 'cta', start_s: 3, end_s: 5, narration: 'Theo dõi nhé', curiosity_beat: true }] };
  const d = { ...detail, script: sc, speaking_rate: 4, brief: { duration_s: 1 }, research: { facts: [{ id: 'f01' }, { id: 'f02' }] } };
  const ed = String(SE.ScriptEditor(d, sc));
  assert(ed.includes('data-step-form="script"') && ed.includes('name="s.0.narration"') && ed.includes('>Một hai ba bốn<') && ed.includes('value="T &quot;x&quot;"'), 'editor: fields + escaping');
  assert(ed.includes('4 âm tiết ≈ 1.0s') && ed.includes('value="f01"') && ed.includes('<option value="f02">') && ed.includes('name="s.1.curiosity_beat" value="1" checked'), 'editor: counts, sources, beat');
  assert(/data-se="up" data-i="0"[^>]*disabled/.test(ed) && /data-se="down" data-i="1"[^>]*disabled/.test(ed), 'editor: no move past the ends');
  assert(ed.includes('mục tiêu 0:01 (+1s)') && ed.includes('text-amber-600'), 'editor: total vs target warns');
  const added = SE.editSections(sc, 'add');
  assert(added.sections.length === 3 && added.sections[1].id === 'v3' && added.sections[2].id === 'cta', 'add goes before the CTA');
  assert(SE.editSections(sc, 'down', 0).sections[0].id === 'cta' && SE.editSections(sc, 'del', 0).sections.length === 1, 'move / delete');
  assert(SE.editSections({ sections: [sc.sections[0]] }, 'del', 0).sections.length === 1, 'keeps at least one section');
  const lines = SE.impactLines({ impact: { draft: true, draft_v: 2, release: 1, change: 'text', reset: [{ label: 'Dựng' }], voice_sections: ['hook'], media: ['assets/voice/hook.wav', 'final.mp4'] },
    qa: { score: 80, min_score: 85, passed: false, issues: ['[BLOCK] x'] } });
  assert(lines.join('|').includes('mở bản nháp v2') && lines.join('|').includes('1 đoạn: hook') && lines.join('|').includes('Cảnh + ảnh giữ nguyên') && lines.join('|').includes('80/100 ✘'), 'impact lines');
  const view = String(SP.StepPanel(d, 'script'));
  assert(view.includes('data-action="edit-step" data-stage="script"') && view.includes('Sửa tay'), 'step: edit button');
  const editing = String(SP.StepPanel(d, 'script', { edit: { stage: 'script', data: sc } }));
  assert(editing.includes('data-step-form="script"') && !editing.includes('data-action="edit-step"') && !editing.includes('data-task-form="stage_run"'), 'step: editor replaces content + tools');
  assert(!String(SP.StepPanel({ ...d, script: null }, 'script')).includes('edit-step'), 'step: nothing to edit yet');
}

{
  const { PipelineSteps } = await import(`${root}/ui/js/components/job/PipelineSteps.js`);
  const ps = String(PipelineSteps({ stages: [{ stage: 'package', status: null, engine: { engine: 'human' } }], current: 'package', planned: 'claude' }));
  assert(!ps.includes('Bạn sửa') && ps.includes('Claude'), 'step back to "chưa làm": no stale "made by" badge');
}

// ---- E4: scene plan editor
{
  const PE = await import(`${root}/ui/js/components/job/ScenePlanEditor.js`);
  const SP = await import(`${root}/ui/js/components/job/StepPanel.js`);
  const SE = await import(`${root}/ui/js/components/job/ScriptEditor.js`);
  const plan = { style_bible: { look: 'moody "night"', characters: [{ name: 'An', description: 'An, x' }] }, scenes: [
    { id: 's01', section_id: 'hook', start_s: 0, end_s: 3, visual_type: 'ai_image', description: 'd1', prompt: 'An, at a desk', motion: 'zoom_in', image: 'assets/images/s01.png' },
    { id: 's02', section_id: 'cta', start_s: 3, end_s: 5, visual_type: 'text_card', description: 'card' }] };
  const d = { ...detail, scene_plan: plan, script: { sections: [{ id: 'hook' }, { id: 'cta' }] }, ai_image_min: 0.6, character: { name: 'An' } };
  const work = { ...plan, scenes: plan.scenes.map(({ image, ...x }) => x) };
  work.scenes[0] = { ...work.scenes[0], prompt: 'An, at a desk, rain outside' };
  const ed = String(PE.ScenePlanEditor(d, work));
  assert(ed.includes('data-step-form="scene_plan"') && ed.includes('/api/jobs/0003/file/assets/images/s01.png') && ed.includes('>moody &quot;night&quot;<'), 'scene editor: thumb + escaping');
  assert(ed.includes('↻ sẽ vẽ lại') && ed.includes('<option value="zoom_in" selected') && ed.includes('<option value="cta" selected>đoạn cta'), 'scene editor: redraw tag, motion, section');
  assert(ed.includes('ảnh AI 1/2 (cần ≥ 2)') && ed.includes('text-amber-600') && ed.includes('có An: 1/1'), 'scene editor: AI share + character count');
  const kept = String(PE.ScenePlanEditor(d, { ...plan, scenes: plan.scenes.map(({ image, ...x }) => x) }));
  assert(kept.includes('giữ ảnh') && !kept.includes('↻ sẽ vẽ lại'), 'scene editor: unchanged prompt keeps the picture');
  const added = PE.editScenes(plan, 'add');
  assert(added.scenes.length === 3 && added.scenes[2].id === 's03' && added.scenes[2].section_id === 'cta' && !('image' in added.scenes[0]), 'scene add + image field stripped');
  assert(PE.editScenes(plan, 'up', 1).scenes[0].id === 's02', 'scene move');
  assert(PE.usesCharacter('An, reading', 'An') && !PE.usesCharacter('An old clock', 'An'), 'character detection like the server');
  assert(SE.impactLines({ impact: { change: 'structure', reset: [], image_scenes: ['s01'] } }).join().includes('Ảnh vẽ lại 1 cảnh: s01'), 'impact: images');
  assert(SE.impactLines({ impact: { change: 'motion', reset: [] } }).join().includes('chỉ dựng + render lại'), 'impact: motion only');
  assert(String(SP.StepPanel(d, 'scene_plan')).includes('data-action="edit-step" data-stage="scene_plan"'), 'scene step: edit button');
  assert(String(SP.StepPanel(d, 'scene_plan', { edit: { stage: 'scene_plan', data: work } })).includes('Lưu cảnh…'), 'scene step: editor');
}

// ---- E5: brief / research / góc video / caption editors + version diff
{
  const ME = await import(`${root}/ui/js/components/job/MoreEditors.js`);
  const SP = await import(`${root}/ui/js/components/job/StepPanel.js`);
  const { lineDiff, compact } = await import(`${root}/ui/js/util/diff.js`);
  const { DiffView } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  const brief = { topic: 'Ngủ "trưa"', audience: 'Gen Z', duration_s: 45, platforms: ['tiktok', 'shorts'], goal: 'follow', constraints: ['a', 'b'] };
  const be = String(ME.BriefEditor({}, brief));
  assert(be.includes('data-step-form="intake"') && be.includes('value="Ngủ &quot;trưa&quot;"') && be.includes('value="tiktok" checked') && !be.includes('value="reels" checked') && be.includes('>a\nb<'), 'brief editor');
  const res = { facts: [{ id: 'f01', claim_vi: 'c', evidence: 'cohort', caveats: 'v', source: { citation: 'WHO', url: 'javascript:alert(1)' }, fit: ['hook'] }], angles: [{}, {}, {}], avoid: [{ claim: 'x', reason: 'y' }] };
  const re = String(ME.ResearchEditor({ script: { sections: [{ sources: ['f01'] }] } }, res));
  assert(re.includes('kịch bản đang dùng') && re.includes('<option value="cohort" selected') && !re.includes('javascript:') && re.includes('name="f.0.fit" value="hook" checked'), 'research editor: used fact, evidence, no js url');
  assert(re.includes('3 góc giữ nguyên') && re.includes('name="a.0.claim" value="x"'), 'research editor: angles kept, avoid list');
  const r2 = ME.editResearch(res, 'add', 0, 'facts');
  assert(r2.facts[1].id === 'f02' && ME.editResearch(res, 'add', 0, 'avoid').avoid.length === 2 && ME.editResearch(res, 'del', 0, 'avoid').avoid.length === 0, 'research list ops');
  const prop = { concept_options: [{ id: 'a0', title: 'Sốc', hook: 'h0' }, { id: 'a1', title: 'Phá mẹo', hook: 'h1', fact_ids: ['f01'] }], selected_concept: 'a1', production_plan: { voice: 'VieNeu' } };
  const pe = String(ME.ProposalEditor({}, prop));
  assert(pe.includes('name="selected" value="a1" checked') && pe.includes('value="f01"') && pe.includes('name="plan.voice" required value="VieNeu"'), 'proposal editor');
  assert(ME.editProposal(prop, 'add', 0).concept_options[2].id === 'a2', 'proposal add');
  const ce = String(ME.CaptionEditor({}, '# T\n#genz #ngu <b>'));
  assert(ce.includes('2 hashtag') && ce.includes('&lt;b&gt;'), 'caption editor');
  const d = { ...detail, brief, research: res, proposal: prop, captions: 'x' };
  for (const st of ['intake', 'research', 'proposal', 'package']) {
    assert(String(SP.StepPanel(d, st)).includes(`data-action="edit-step" data-stage="${st}"`), `edit button: ${st}`);
  }
  const ops = lineDiff('a\nb\nc\nd', 'a\nB\nc\nd\ne');
  assert(ops.filter((o) => o.t === '-').map((o) => o.line).join() === 'b' && ops.filter((o) => o.t === '+').map((o) => o.line).join() === 'B,e', 'line diff');
  const many = lineDiff(Array.from({ length: 30 }, (_, i) => `l${i}`).join('\n'), Array.from({ length: 30 }, (_, i) => (i === 15 ? 'X' : `l${i}`)).join('\n'));
  assert(compact(many).some((o) => o.t === '…') && compact(many).length < 12, 'diff: long unchanged runs folded');
  assert(String(DiffView(lineDiff('a', 'a'))).includes('Giống hệt') && String(DiffView(ops)).includes('bg-red-500/10'), 'diff view');
}

// ---- model fit per step + fixed-width picker
{
  const EP = await import(`${root}/ui/js/components/EnginePicker.js`);
  const cat = { stage_need: { script: 'strong', package: 'fast' }, engines: [{ id: 'local', label: 'Local-AI' }], claude: { models: [] },
    local: { sources: [{ id: 'g', label: 'Google Gemini · A', external: true, hidden: 40, models: [
      { id: 'api:g:gemini-3.1-pro', label: 'gemini-3.1-pro', tier: 'strong', flags: ['thử nghiệm'] },
      { id: 'api:g:gemini-3.5-flash', label: 'gemini-3.5-flash', tier: 'medium', flags: [] },
      { id: 'api:g:gemma-2b', label: 'gemma-2b', tier: 'small', flags: [] },
      { id: 'api:g:gemini-omni', label: 'gemini-omni', tier: 'medium', flags: [], avoid: 'đa phương tiện' }] }] } };
  const script = String(EP.ModelOptions(cat, 'g', '', { stage: 'script' }));
  const pos = (t) => script.indexOf(t);
  assert(pos('✓ Nên dùng cho Kịch bản (1)') < pos('gemini-3.1-pro (thử nghiệm)') && pos('gemini-3.1-pro') < pos('◐ Dùng được cho Kịch bản (1)'), 'script: pro recommended first');
  assert(pos('◐ Dùng được') < pos('gemini-3.5-flash') && pos('✗ Không nên cho Kịch bản (2)') < pos('gemma-2b') && pos('gemma-2b') < pos('gemini-omni'), 'script: flash ok, small + omni avoid');
  const cap = String(EP.ModelOptions(cat, 'g', '', { stage: 'package' }));
  assert(cap.indexOf('✓ Nên dùng cho Caption (1)') < cap.indexOf('gemini-3.5-flash') && cap.indexOf('◐ Dùng được cho Caption (2)') < cap.indexOf('gemini-3.1-pro'), 'caption: flash recommended, pro ok');
  assert(String(EP.ModelOptions(cat, 'g', '')).includes('mọi bước (theo bước khó nhất'), 'no step: hardest need');
  assert(String(EP.FitHint(cat, 'api:g:gemma-2b', 'script')).includes('✗ Không nên cho Kịch bản: model nhỏ'), 'fit hint');
  const f = String(EP.EngineFields(cat, { value: { engine: 'local', model: 'api:g:gemini-3.5-flash' }, inherit: { engine: 'claude' }, stage: 'script' }));
  assert(f.includes('sm:grid-cols-[12.5rem_minmax(0,15rem)_minmax(0,1fr)]') && f.includes('w-full min-w-0 truncate') && f.includes('data-stage="script"'), 'picker: fixed columns');
  assert(f.includes('Đã ẩn 40 model') && f.includes('◐ Dùng được cho Kịch bản: nhanh'), 'picker: hidden count + fit hint');
}

{
  const EP = await import(`${root}/ui/js/components/EnginePicker.js`);
  const m = (id, tier, extra = {}) => ({ id, label: id, tier, flags: [], ...extra });
  const cat = { stage_need: { script: 'strong', package: 'fast' }, local: { sources: [
    { id: 'cohere', label: 'Cohere · A', models: [m('c-trans', 'strong', { avoid: 'dịch' })] },
    { id: 'gem', label: 'Google Gemini · A', models: [m('pro', 'strong'), m('pro2', 'strong'), m('flash', 'medium'), m('busy', 'strong', { blocked: true })] },
    { id: 'ollama', label: 'Ollama · máy này', models: [m('qwen3:4b', 'small'), m('qwen3:14b', 'medium')] },
    { id: 'groq', label: 'Groq · A', models: [m('oss120', 'strong'), m('oss20', 'medium')] }] } };
  const so = String(EP.SourceOptions(cat, 'gem', 'script'));
  const at = (t) => so.indexOf(t);
  assert(at('Ollama · máy này — ✓0 · ◐1') < at('Google Gemini · A — ✓2 · ◐1') && at('Google Gemini') < at('Groq · A — ✓1 · ◐1') && at('Groq') < at('Cohere · A — không có model hợp bước này'), 'sources: ollama first, then by fit for the step');
  assert(/value="gem" selected/.test(so), 'sources: keeps the selection');
  const cap = String(EP.SourceOptions(cat, '', 'package'));
  assert(cap.includes('Google Gemini · A — ✓1 · ◐2') && cap.includes('Ollama · máy này — ✓1 · ◐1'), 'sources: counts follow the step (caption)');
}


// ---- assets step: "Hiện tại" + what the button will do + music choice hidden for voice / images
{
  const A = await import(`${root}/ui/js/components/job/AssetStatus.js`);
  const T = await import(`${root}/ui/js/components/job/JobTools.js`);
  const st = { voice: { provider: 'vieneu', voice: 'Ngọc', total: 3, ok: ['hook'], stale: ['b1'], missing: ['b2'], made_with: { provider: 'vieneu', voice: 'Ngọc' }, seconds: 4 },
    images: { model: 'z-image', total: 3, ok: ['s01'], stale: ['s02'], missing: ['s03'], text_cards: 1, other: 0, character: { name: 'An', scenes: ['s01'], lora: false, seed: 7 } },
    music: { file: true, source: 'file', label: 'Chill.mp3', duration_s: 58, cut: { from_s: 12, length_s: 58 }, default_source: 'file' },
    contact_sheet: false, image_min: 5 };
  const now = String(A.AssetNow(st));
  assert(now.includes('1/3 đoạn có giọng') && now.includes('1 cần đọc lại (b1)') && now.includes('1 chưa có (b2)'), 'asset now voice');
  assert(now.includes('1/3 cảnh có ảnh') && now.includes('1 cần vẽ lại (s02)') && now.includes('nhân vật An') && now.includes('chưa LoRA'), 'asset now images');
  assert(now.includes('Chill.mp3') && now.includes('cắt 0:12'), 'asset now music');
  assert(A.assetPlan(st) === 'Bấm nút sẽ: đọc 2 đoạn giọng · vẽ 2 ảnh (~10 phút) · giữ nhạc.', 'plan all');
  assert(A.assetPlan(st, { only: 'images', force: true }) === 'Bấm nút sẽ: vẽ 3 ảnh (~15 phút) · nhạc giữ nguyên.', 'plan images force');
  assert(A.assetPlan(st, { only: 'music', music: 'skip' }) === 'Bấm nút sẽ: bỏ qua nhạc.', 'plan music skip');
  assert(A.sceneState(st, 's02') === 'stale' && A.voiceState(st, 'b2') === 'missing' && String(A.StateChip('ok')).includes('✓ khớp'), 'chips');
  const tool = String(T.AssetsTool({ card: { id: '0001' }, assets: {}, asset_status: st }));
  assert(tool.includes('data-asset-now') && tool.includes('data-asset-plan') && tool.includes('data-assets-form') && tool.includes('~10 phút'), 'assets tool status');
  // fake form: only=tts → music select hidden + disabled, plan line updated
  const music = { classList: { hidden: false, toggle(c, v) { this.hidden = v; } }, disabled: false };
  const plan = { textContent: '' };
  const fields = { only: 'tts', music: 'ai' };
  globalThis.FormData = class { constructor(f) { this.f = f; } get(k) { return this.f.fields[k] ?? null; } };
  const vsel = { classList: { hidden: false, toggle(c, v) { this.hidden = v; } }, disabled: false };
  const form = { fields, dataset: { released: '1' }, querySelector: (q) => (q.includes('name="music"') ? music : q.includes('name="voice"') ? vsel : q.includes('asset-plan') ? plan : null) };
  A.syncAssetsForm(form, st);
  assert(music.classList.hidden && music.disabled && plan.textContent === 'Bấm nút sẽ: đọc 2 đoạn giọng · nhạc giữ nguyên.', 'music hidden for voice');
  fields.only = 'music';
  A.syncAssetsForm(form, st);
  assert(!music.classList.hidden && !music.disabled && plan.textContent.includes('tạo nhạc: AI tạo'), 'music shown for music');
  assert(vsel.classList.hidden && vsel.disabled, 'voice hidden for music only');
  // voice choice: other voice → all sections again + later steps redone + draft, and a confirm box
  Object.assign(st.voice, { source: 'character', character: 'An', character_voice: 'Ngọc', config_voice: 'Trúc Ly' });
  Object.assign(fields, { only: 'tts', voice: 'Mai Anh' });
  A.syncAssetsForm(form, st);
  assert(!vsel.classList.hidden && plan.textContent === 'Bấm nút sẽ: đọc lại 3 đoạn bằng giọng Mai Anh (Dựng · Render · Caption thành chưa làm, mở bản nháp) · nhạc giữ nguyên.', 'plan voice change');
  assert(form.dataset.taskConfirm.includes('Ngọc → Mai Anh') && form.dataset.taskConfirm.includes('mở bản nháp'), 'voice confirm');
  fields.voice = 'Ngọc';
  A.syncAssetsForm(form, st);
  assert(form.dataset.taskConfirm === '' && plan.textContent.startsWith('Bấm nút sẽ: đọc 2 đoạn giọng'), 'same voice = no change');
  assert(A.targetVoice({ ...st.voice, source: 'job', voice: 'X' }, '@default') === 'Ngọc', 'default = character voice');
  const pick = String(A.VoicePick({ voice: { ...st.voice, source: 'job', voice: 'Mai Anh' } }, [{ id: 'Mai Anh', label: 'Mai Anh — Nữ' }, { id: 'Ngọc', label: 'Ngọc' }]));
  assert(pick.includes('Giọng: giữ Mai Anh (giọng riêng job này)') && pick.includes('Mai Anh — Nữ · đang dùng') && pick.includes('value="@default"') && pick.includes('giọng nhân vật An: Ngọc'), 'voice pick');
  const { EditCharacterForm } = await import(`${root}/ui/js/components/character/CharacterForm.js`);
  const cf = String(EditCharacterForm({ name: 'An', voice: 'Ngọc' }, [{ id: 'Ngọc', label: 'Ngọc — Nữ' }]));
  assert(cf.includes('name="voice"') && cf.includes('value="Ngọc" selected'), 'character voice');
  const scenes = String(P.ScenesPanel({ ...detail, asset_status: st, scene_plan: { scenes: [{ id: 's02', visual_type: 'ai_image', start_s: 0, end_s: 3, prompt: 'x' }] } }));
  assert(scenes.includes('↻ sẽ làm lại'), 'scene chip');
  // image pick: default = missing / stale ticked; hidden scenes / redo / no_images follow the ticks; plan counts minutes
  {
    const st2 = { ...st, images: { ...st.images, ok: ['s01'], stale: ['s02'], missing: ['s03', 's04'], total: 4 } };
    const plan4 = [1, 2, 3, 4].map((i) => ({ id: `s0${i}`, visual_type: 'ai_image', description: `cảnh ${i}` }));
    const pickHtml = String(A.ImagePick(st2, [...plan4, { id: 's05', visual_type: 'text_card' }]));
    assert(pickHtml.includes('data-image-pick') && pickHtml.includes('3/4 ảnh · ~15 phút') && pickHtml.includes('name="scenes" value="s02,s03,s04"'), 'pick default');
    assert(!pickHtml.includes('value="s05"') && pickHtml.includes('value="s01" data-state="ok" ') && !/value="s01" data-state="ok"\s+checked/.test(pickHtml), 'ok scene not ticked');
    const mk = (id, state, checked) => ({ value: id, dataset: { state }, checked });
    const boxes = [mk('s01', 'ok', true), mk('s02', 'stale', false), mk('s03', 'missing', true), mk('s04', 'missing', false)];
    const hidden = { scenes: { value: '' }, redo: { value: '' }, no_images: { value: '' } };
    const count = { textContent: '' };
    const pbox = { classList: { toggle() {} }, querySelectorAll: () => boxes, querySelector: () => count };
    const pform = { querySelector: (q) => (q === '[data-image-pick]' ? pbox : hidden[(q.match(/name="(\w+)"/) || [])[1]] || null) };
    const r = A.syncImagePick(pform, st2, true);
    assert(r.todo === 1 && r.redo === 1 && hidden.scenes.value === 's03' && hidden.redo.value === 's01' && hidden.no_images.value === '', 'pick sync');
    assert(count.textContent === '2/4 ảnh · ~10 phút', 'pick counter');
    assert(A.assetPlan(st2, { only: 'images', pick: r }) === 'Bấm nút sẽ: vẽ 2 ảnh (~10 phút) · 2 ảnh còn thiếu để lần sau · nhạc giữ nguyên.', 'plan with pick');
    boxes.forEach((b) => { b.checked = false; });
    A.syncImagePick(pform, st2, true);
    assert(hidden.no_images.value === '1' && hidden.scenes.value === '' && A.assetPlan(st2, { only: 'images', pick: { todo: 0, redo: 0 } }).includes('chưa vẽ ảnh nào'), 'nothing ticked');
    A.syncImagePick(pform, st2, false);
    assert(hidden.no_images.value === '' && hidden.scenes.value === '', 'images part off → nothing sent');
    const qs = { querySelectorAll: () => boxes };
    A.pickImages(qs, 'todo');
    assert(boxes.map((b) => b.checked).join() === 'false,true,true,true', 'quick pick todo');
    A.pickImages(qs, 'all');
    assert(boxes.every((b) => b.checked), 'quick pick all');
  }
}
{
  const { fileUrl } = await import(`${root}/ui/js/api.js`);
  assert(fileUrl('0001', 'assets/contact_sheet.jpg', 1795345727) === '/api/jobs/0001/file/assets/contact_sheet.jpg?v=1795345727', 'file url version');
  assert(fileUrl('0001', 'qa/hook.jpg') === '/api/jobs/0001/file/qa/hook.jpg', 'file url without version');
  assert(String(P.MediaPanel({ ...detail, files_v: 42, files: { contact_sheet: 'assets/contact_sheet.jpg' } })).includes('contact_sheet.jpg?v=42'), 'contact sheet versioned');
}
{
  const { formChanged } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  {
    const { Failure } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
    const fh = String(Failure({ stage: 'compose', reason: 'qa_failed', label: 'QA chưa đạt', lines: ['Thời lượng 54–66s: 78.80s'], hints: ['Giọng đọc thật 77.8s…'] }));
    assert(fh.includes('QA chưa đạt') && fh.includes('✘ Thời lượng 54–66s: 78.80s') && fh.includes('💡 Giọng đọc thật') && !fh.includes('qa_failed'), 'failure: the real error + what to do');
    assert(String(Failure(null, 'tool_error')).includes('(tool_error) — xem Nhật ký'), 'failure: no detail → code + log');
    const { Fixes } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
    const fx = String(Fixes([{ id: 'accept', label: 'Dùng luôn bản 79s', cost: '0 token', time: 'vài giây', effect: 'Video 79s…', recommended: true },
      { id: 'rewrite', label: 'Viết lại kịch bản ngắn hơn ~24%', cost: 'tốn token', time: '~15 phút', effect: '…', recommended: false }]));
    assert(fx.includes('⭐ Dùng luôn bản 79s') && fx.includes('đề xuất · nhanh nhất') && fx.includes('data-fix="accept"') && fx.includes('data-fix="rewrite"')
      && fx.indexOf('accept') < fx.indexOf('rewrite') && fx.includes('tốn token'), 'fix buttons, recommended first');
    assert(Fixes([]) === '', 'no fixes');
  }
  const sel = (i, def = -1) => ({ tagName: 'SELECT', type: 'select-one', selectedIndex: i, options: [0, 1, 2].map((k) => ({ defaultSelected: k === def })) });
  const cb = (checked, def) => ({ type: 'checkbox', checked, defaultChecked: def });
  assert(!formChanged({ elements: [sel(0), cb(true, true), { type: 'hidden', value: 'x', defaultValue: '' }] }), 'form as rendered');
  assert(formChanged({ elements: [sel(1)] }) && formChanged({ elements: [cb(false, true)] }) && !formChanged({ elements: [sel(2, 2)] }), 'form changed');
  assert(!formChanged({ elements: [{ ...cb(false, true), disabled: true }] }), 'disabled ignored');
}
{
  const cap = String(P.CaptionPanel({ ...detail, captions: '## TikTok', qa_captions: { passed: false, issues: ['Hashtag #ngud không đọc được'], warnings: ['CTA chưa nhắc'] } }));
  assert(cap.includes('QA caption: chưa đạt (1 lỗi) · 1 lưu ý') && cap.includes('✘ Hashtag #ngud') && cap.includes('⚠ CTA chưa nhắc'), 'caption qa box');
  assert(!String(P.CaptionPanel({ ...detail, captions: 'x', qa_captions: null })).includes('QA caption'), 'no qa yet');
}
{
  const F = await import(`${root}/ui/js/components/forms/CreateVideoForm.js`);
  const form = String(F.CreateVideoForm({ characters: [{ id: 'an', name: 'An', voice: 'Ngọc' }], voices: [{ id: 'Mai Anh', label: 'Mai Anh — Nữ' }],
    tts: { voice: 'Trúc Ly' }, values: { character: 'an', auto_approve: true } }));
  assert(form.includes('name="auto_approve" value="1" checked') && form.includes('Tự duyệt — ra video luôn'), 'create: auto approve');
  assert(form.includes('name="voice"') && form.includes('Theo giọng của nhân vật An: Ngọc') && form.includes('Mai Anh — Nữ'), 'create: voice');
  assert(String(F.VoiceField([], { voice: 'Trúc Ly' }, [], {})).includes('Theo mặc định: Trúc Ly'), 'create: default voice');
  const fd = { auto_approve: '1', voice: 'Mai Anh', topic: 'Chủ đề', music: '' };
  globalThis.FormData = class { constructor() {} get(k) { return fd[k] ?? null; } };
  const v = F.readForm({});
  assert(v.auto_approve === true && v.voice === 'Mai Anh', 'create: readForm');
  const { VideoCard } = await import(`${root}/ui/js/components/VideoCard.js`);
  assert(String(VideoCard({ ...job, auto_approve: true })).includes('🤖 Tự duyệt'), 'card: auto badge');
  const { DrawerHeader: DH } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  assert(String(DH({ ...detail, card: { ...detail.card, auto_approve: true } })).includes('Tự duyệt: bật'), 'drawer: auto toggle');
}
{
  // live assets progress, time + tokens, status warnings
  const A = await import(`${root}/ui/js/components/job/AssetStatus.js`);
  const prog = { running: true, step: 'images', started: '2026-11-23 11:52:04', steps: { tts: 'done', images: 'running', stock: 'pending', music: 'pending' },
    voice: { done: 9, total: 9 }, images: { done: 3, total: 8, todo: 8, kept: 0, current: 's04', avg_s: 51, left_s: 255 } };
  const box = String(A.AssetProgress(prog));
  assert(box.includes('Đang tạo giọng · ảnh · nhạc') && box.includes('9/9 đoạn') && box.includes('3/8 ảnh') && box.includes('đang vẽ s04')
    && box.includes('~51 giây/ảnh') && box.includes('còn ~4 phút') && box.includes('width:38%'), 'asset progress box');
  assert(String(A.AssetProgress({ ...prog, running: false })) === '', 'no box after the run');
  assert(A.progressLine(prog) === 'ảnh 3/8 · còn ~4 phút' && A.progressLine({ ...prog, step: 'tts' }) === 'giọng 9/9', 'progress line');
  assert(A.imageMinutes(4, { image_s: 51 }) === 3 && A.imageMinutes(2, { image_min: 5 }) === 10 && A.perImage({ image_s: 51 }) === '~51 giây/ảnh', 'minutes per picture');
  const fmt = await import(`${root}/ui/js/util/format.js`);
  assert(fmt.span(929) === '15 phút' && fmt.span(4000) === '1 giờ 7 phút' && fmt.span(40) === '40 giây', 'span');
  assert(fmt.tokens(63103) === '63.1k' && fmt.tokens(1250000) === '1.25M' && fmt.tokens(900) === '900', 'tokens');
  const card = { timing: { total_s: 929, wait_s: 219, work_s: 710, done: true },
    usage: { calls: 26, tokens: 63103, input_tokens: 40000, output_tokens: 23103, cost_usd: 0.12, no_count: 0, by_stage: { script: { calls: 9, tokens: 20000 } }, models: ['api:a:gemini-3.1-flash-lite'] } };
  assert(fmt.costLine(card) === '⏱ 15 phút · chờ 4 phút · 🔤 63.1k token · $0.12', 'cost line');
  assert(fmt.costTitle(card).includes('máy làm 12 phút') && fmt.costTitle(card).includes('Kịch bản: 9 lần, 20.0k') && fmt.costTitle(card).includes('gemini-3.1-flash-lite'), 'cost title');
  assert(String(VideoCard({ ...job, ...card })).includes('🔤 63.1k token'), 'card shows tokens');
  assert(String(VideoCard({ ...job, view: 'running', has_final: false, stage: 'assets', progress: prog })).includes('ảnh 3/8'), 'card shows progress');
  const top = String(TopbarStatus({ status: { ...status, line_configured: true, tunnel: { up: false }, code_changed: { file: 'gateway/api.py', at: 1795409000 } } }));
  assert(top.includes('Code mới — chạy lại ./run.sh') && top.includes('LINE: chỉ gửi, không nhận'), 'topbar warnings');
  assert(String(TopbarStatus({ status: { ...status, line_configured: true, tunnel: { up: true, url: 'https://x' } } })).includes('LINE: bật'), 'topbar line ok');
  assert(String(TopbarStatus({ status: { ...status, remote_test: true } })).includes('KHÔNG cần đăng nhập')
    && !String(TopbarStatus({ status })).includes('KHÔNG cần đăng nhập'), 'topbar: remote test mode warned');
  {
    const t = { url: 'https://ab-8081.asse.devtunnels.ms', webhook: 'https://ab-8081.asse.devtunnels.ms/line/webhook', up: false, source: 'ui', port: 8081 };
    const c = String(PublicUrlCard(t, true));
    assert(c.includes('data-action="save-public"') && c.includes('value="https://ab-8081.asse.devtunnels.ms"') && c.includes('Port Visibility → Public')
      && c.includes('Không</b> public cổng UI 8080'), 'public url card: form + VS Code steps');
    assert(String(PublicState(t, true)).includes('cổng 8081 chưa public') && String(PublicState({ ...t, up: true }, true)).includes('Trả lời được qua internet'), 'public state');
    assert(String(PublicState({ url: null, up: false, port: 8081 }, true)).includes('Chưa có') && !String(PublicUrlCard({ url: 'https://old.app', source: 'NGROK_DOMAIN' }, false)).includes('value="https://old.app"')
      && String(PublicUrlCard(null, false)).includes('disabled'), 'public url: none / from .env / no LINE');
    const con = 'https://developers.line.biz/console/channel/123/messaging-api';
    const off = String(PublicState({ ...t, up: true }, true, { endpoint: t.webhook, active: false, matches: true }, con));
    assert(off.includes('Đúng địa chỉ public') && off.includes('Tắt — LINE không gửi tin về máy') && off.includes(`href="${con}"`), 'line webhook: right URL, switch off');
    const other = String(PublicState(t, true, { endpoint: 'https://old.ngrok-free.app/line/webhook', active: true, matches: false }, con));
    assert(other.includes('Khác địa chỉ public') && other.includes('old.ngrok-free.app') && other.includes('Bật'), 'line webhook: other URL');
    assert(String(PublicUrlCard(t, true, null, con)).includes('Mở trang Messaging API') && String(PublicUrlCard(t, true, null, con)).includes('Use webhook')
      && String(PublicState(t, true)).includes(`data-copy="${t.webhook}"`), 'public card: LINE Developers checklist + copy');
    const down = String(TopbarStatus({ status: { ...status, line_configured: true, tunnel: { ...t, up: false } } }));
    assert(down.includes('không trả lời') && down.includes('public cổng 8081'), 'topbar: public address down');
  }
  assert(String(TopbarStatus({ status: { ...status, ui_version: 200 }, uiLoaded: 100 })).includes('data-action="reload-ui"'), 'topbar: UI changed since load');
  assert(!String(TopbarStatus({ status: { ...status, ui_version: 100 }, uiLoaded: 100 })).includes('reload-ui')
    && !String(TopbarStatus({ status: { ...status, ui_version: 200 } })).includes('reload-ui'), 'topbar: UI same as loaded');
}
{
  const fmt = await import(`${root}/ui/js/util/format.js`);
  assert(fmt.quotaText({ today: 2, limit: null }) === '2' && fmt.quotaText({ today: 2, limit: 5 }) === '2/5', 'quota text');
  assert(!fmt.quotaFull({ today: 9, limit: null }) && fmt.quotaFull({ today: 5, limit: 5 }), 'quota full');
  assert(String(TopbarStatus({ status: { ...status, quota: { today: 4, limit: null } } })).includes('4 hôm nay'), 'topbar no limit');
}
{
  // series S1: form, card, plan editor, estimate
  const S = await import(`${root}/ui/js/components/series/SeriesParts.js`);
  const est = { work_s: 660, tokens: 57000, jobs: 3, limit: null };
  assert(S.estimateLine(5, est) === '5 tập × ~11 phút ≈ 55 phút máy · ~285.0k token · chạy liền (không giới hạn video/ngày) · trung bình 3 video đã làm', 'series estimate');
  assert(S.estimateLine(5, { ...est, limit: 2 }).includes('2 video/ngày → ~3 ngày'), 'series estimate with limit');
  const f = String(S.SeriesForm({ characters: [{ id: 'an', name: 'An' }], tracks: [{ name: 'lofi.mp3' }], voices: [{ id: 'Mai Anh', label: 'Mai Anh' }], estimate: est }));
  assert(f.includes('name="theme"') && f.includes('name="episodes"') && f.includes('value="track:lofi.mp3"') && f.includes('name="auto_approve" value="1" checked')
    && f.includes('name="review_plan" value="1" checked') && f.includes('data-series-estimate'), 'series form');
  const fd = { theme: 'Giấc ngủ', episodes: '4', duration: '45', music: 'track:lofi.mp3', auto_approve: '1', voice: 'Mai Anh' };
  globalThis.FormData = class { constructor() {} get(k) { return fd[k] ?? null; } };
  const v = S.readSeriesForm({});
  assert(v.episodes === 4 && v.duration === 45 && v.music_track === 'lofi.mp3' && v.music === null && v.auto_approve && !v.review_plan && v.voice === 'Mai Anh', 'series readForm');
  const card = String(S.SeriesCard({ id: 'S01', theme: 'Giấc ngủ', title: 'Ngủ & não', state: 'review', settings: { auto_approve: true, duration_s: 60 }, episodes: 5, done: 0, created: '2026-11-23T13:00:00', issues: 0, hashtag: '#ngu' }));
  assert(card.includes('href="#/series/S01"') && card.includes('Chờ duyệt kế hoạch') && card.includes('0/5 tập') && card.includes('🤖 Tự duyệt'), 'series card');
  const series = { id: 'S01', title: 'Ngủ & não', hashtag: '#ngu', episodes: [
    { n: 1, title: 'Tập một', question: 'Q1?', angle: 'a', fact_ids: ['f01', 'f02'], recap: '', open_loop: 'Q2?' },
    { n: 2, title: 'Tập hai', question: 'Q2?', angle: 'b', fact_ids: ['f03'], recap: 'r', open_loop: '' }] };
  const ed = String(S.PlanEditor(series, { facts: [{ id: 'f01', claim_vi: 'Fact một' }] }));
  assert(ed.includes('Tập 1/2') && ed.includes('name="title_1"') && ed.includes('f01: Fact một') && ed.includes('f02: — không có trong research')
    && ed.includes('Câu hỏi dẫn sang tập 2') && !ed.includes('name="open_loop_1"') && !ed.includes('name="recap_0"') && ed.includes('name="recap_1"')
    && !ed.includes('hook') && !ed.includes('Open loop') && ed.includes('data-sa="add"'), 'plan editor');
  assert(!String(S.PlanEditor(series, null, { editable: false })).includes('data-sa="add"'), 'plan read-only');
  const pf = { title: 'T', hashtag: '#h', title_0: 'A', question_0: 'Q', angle_0: 'g', facts_0: 'f01, f02 f03', recap_0: '', open_loop_0: 'x' };
  globalThis.FormData = class { constructor() {} get(k) { return pf[k] ?? null; } };
  assert(JSON.stringify(S.readPlan({}, 1).episodes[0].fact_ids) === '["f01","f02","f03"]', 'readPlan facts');
  const head = String(S.SeriesHeader({ series: { ...series, theme: 'Giấc ngủ', state: 'review', settings: { episodes: 2, duration_s: 60, audience: 'Gen Z', auto_approve: true },
    plan_issues: ['Tập 1: thiếu góc'], plan_warnings: [] }, tasks: [], estimate: est, usage: { calls: 2, tokens: 12000 } }));
  assert(head.includes('Kế hoạch chưa đạt (1)') && head.includes('data-sa="approve"') && head.includes('disabled') && head.includes('lập kế hoạch: 2 lần gọi, 12.0k token'), 'series header');
  assert(String(S.SeriesHeader({ series: { ...series, theme: 'x', state: 'planning', settings: { episodes: 2, duration_s: 60, audience: 'a' } }, tasks: [{ id: 7 }] })).includes('data-task="7"'), 'planning: log button');
  assert(findRoute('/series/S01').id === 'series', 'series route');
}
{
  // series S5: story mode — form, plan editor with beats, story bible
  const S = await import(`${root}/ui/js/components/series/SeriesParts.js`);
  const sf = String(S.SeriesForm({ values: { mode: 'story' } }));
  assert(sf.includes('name="mode"') && sf.includes('value="story" selected') && sf.includes('Ý tưởng truyện'), 'story form');
  assert(String(S.SeriesForm({})).includes('value="facts" selected'), 'facts form default');
  // series page: a Kênh row with its own button (done series too — not hidden in the summary line)
  const row = (over) => String(S.ChannelRow({ series: { state: 'done' }, ...over }));
  assert(row({ channel: { id: 'tre-em', name: 'Trẻ em', own: true } }).includes('Đổi kênh') && row({ channel: { id: 'tre-em', name: 'Trẻ em', own: true } }).includes('#/channels/tre-em'), 'series channel row: own');
  assert(row({ channel: { id: 'tre-em', name: 'Trẻ em', own: false } }).includes('theo kênh mặc định') && row({ channel: {} }).includes('Chọn kênh'), 'series channel row: default / none');
  assert(String(S.ChannelRow({ series: { state: 'cancelled' }, channel: {} })).includes('data-sa="channel"'), 'cancelled: still labelled');
  // #/series: the list first, the form only after "Tạo series"
  const card = { id: 'S02', theme: 'Tuổi lên 3', state: 'done', settings: { duration_s: 60, channel: 'tre-em' }, created: '2026-11-20T10:00:00', episodes: 5, done: 5, issues: 0 };
  const listPage = String(S.SeriesListPage({ list: [card], form: 'FORM' }));
  assert(listPage.includes('data-action="series-new"') && !listPage.includes('FORM') && listPage.includes('#/series/S02'), 'series page: list + create button, no form');
  const opened = String(S.SeriesListPage({ list: [card], showForm: true, form: S.SeriesForm({}) }));
  assert(opened.includes('data-series-form') && opened.includes('series-new-close') && !opened.includes('data-action="series-new"'), 'series page: form after the click');
  const none = String(S.SeriesListPage({ list: [], channel: 'tre-em' }));
  assert(none.includes('Kênh này chưa có series nào') && none.includes('Tạo series đầu tiên') && none.includes('Series của kênh'), 'series page: empty channel');
  assert(sf.includes('name="outline"') && sf.includes('Nhân vật &amp; phác thảo (tuỳ chọn)') || sf.includes('Nhân vật & phác thảo (tuỳ chọn)'), 'story form: outline');
  const of = String(S.OutlineField(true, 'abc'));
  assert(of.includes('data-outline-file') && of.includes('accept=".txt,.md,.docx') && of.includes('3/12000 ký tự · ≈ 1 âm tiết · đọc ≈ 1 giây') && !of.startsWith('<label'), 'outline: pick a file');
  assert(S.outlineCount('') === '0/12000 ký tự' && S.outlineCount(Array(2513).fill('từ').join(' ')).endsWith('≈ 2513 âm tiết · đọc ≈ 8,8 phút'), 'outline: chars + reading time (owner 2026-12-09)');
  const ob = String(S.OutlineBox({ id: 'S07', state: 'review', episodes: [], settings: { mode: 'story' }, outline: '- Tùng: bán bánh mì' }));
  assert(ob.includes('name="outline_text"') && ob.includes('- Tùng: bán bánh mì') && ob.includes('value="replan"') && ob.includes('kế hoạch bám theo'), 'outline box');
  assert(!String(S.OutlineBox({ id: 'S07', state: 'running', episodes: [{ job: '0017' }], settings: { mode: 'story' }, outline: 'x' })).includes('value="replan"'), 'outline box: no replan once made');
  const chat = { default: { engine: 'chat' }, local: { sources: [] }, claude: { models: [] } };
  assert(/data-series-chat-warn\s+class/.test(String(S.SeriesForm({ engines: chat }))), 'chat default: warning shown');
  assert(String(S.SeriesForm({ engines: chat, values: { engine: 'local' } })).includes('data-series-chat-warn hidden'), 'engine chosen: warning hidden');
  const autoBox = (h) => /name="auto_approve" value="1"\s+checked/.test(h);
  assert(!autoBox(String(S.SeriesForm({ engines: chat }))) && autoBox(String(S.SeriesForm({ engines: chat, values: { engine: 'local' } })))
    && autoBox(String(S.SeriesForm({ engines: chat, values: { auto_approve: true } }))), 'chat: auto-approve unticked by default (re-tick kept)');
  assert(String(S.SeriesForm({ engines: chat })).includes('prompt để dán vào agent chat'), 'chat warning: says how it plans');
  assert(/data-fallback-box\s+hidden/.test(String(S.SeriesForm({ engines: chat }))) && /data-fallback-box\s+hidden/.test(String(S.SeriesForm({ engines: chat, values: { engine: 'claude' } })))
    && !/data-fallback-box\s+hidden/.test(String(S.SeriesForm({ engines: chat, values: { engine: 'local' } }))), 'model dự phòng: only for Local-AI');
  const cp = String(S.ChatPlanBox({ series: { id: 'S09', state: 'draft', episodes: [] },
    plan_chat: { agent_prompt: 'Lập kế hoạch series S09 … --print-prompt …', answer_file: 'projects/_series/S09/plan_answer.md' } }));
  assert(cp.includes('data-copy="Lập kế hoạch series S09') && cp.includes('data-chat-plan-form') && cp.includes('data-chat-plan-load')
    && cp.includes('projects/_series/S09/plan_answer.md') && /data-chat-plan[^-][^>]*open/.test(cp), 'chat plan box: prompt to copy + paste answer');
  assert(!/data-chat-plan[^-][^>]*open/.test(String(S.ChatPlanBox({ series: { state: 'review', episodes: [{}] }, plan_chat: { agent_prompt: 'x', answer_file: 'y' } })))
    && String(S.ChatPlanBox({ series: { state: 'draft' }, plan_chat: null })) === '', 'chat plan box: folded once planned, none without chat');
  const fd = { theme: 'Chàng khờ', mode: 'story' };
  globalThis.FormData = class { constructor() {} get(k) { return fd[k] ?? null; } };
  assert(S.readSeriesForm({}).mode === 'story', 'readForm story');
  const st = { id: 'S05', title: 'Chàng khờ', hashtag: '#ck', settings: { mode: 'story' }, episodes: [
    { n: 1, title: 'Tập một', question: 'Tùng có qua bữa cơm?', angle: 'hài', fact_ids: [], beats: ['Tùng ngã', 'Vy cười'], recap: '', open_loop: 'Bà Phạm biết?' },
    { n: 2, title: 'Tập hai', question: 'Bà Phạm biết?', angle: 'căng', fact_ids: [], beats: [], recap: '', open_loop: '' }] };
  const ed = String(S.PlanEditor(st, null));
  assert(ed.includes('name="beats_0"') && ed.includes('Tùng ngã\nVy cười') && ed.includes('Điều người xem muốn biết (tuỳ chọn)') && ed.includes('không cần là câu hỏi') && ed.includes('Câu nối tập trước (tuỳ chọn)') && ed.includes('Cliffhanger → tập 2')
    && !ed.includes('name="facts_0"'), 'story plan editor');
  const pf = { title_0: 'A', question_0: 'Q', angle_0: 'g', beats_0: ' Tùng ngã \n\nVy cười\n', recap_0: '', open_loop_0: 'x' };
  globalThis.FormData = class { constructor() {} get(k) { return pf[k] ?? null; } };
  assert(JSON.stringify(S.readPlan({}, 1).episodes[0].beats) === '["Tùng ngã","Vy cười"]', 'readPlan beats');
  const b = String(S.StoryBible({ logline: 'Tùng gặp Vy', genre: 'hài', tone: 'duyên', setting: 'Sài Gòn', ending: 'Kết có hậu',
    characters: [{ name: 'Tùng', role: 'chính', traits: 'thật thà', look: 'a young man' }] }));
  assert(b.includes('Tùng') && b.includes('a young man') && b.includes('<details') && b.includes('Kết có hậu'), 'story bible');
  const hd = (state, eps, mode) => String(S.SeriesHeader({ series: { id: 'S06', theme: 't', state, episodes: eps, settings: { episodes: 3, duration_s: 60, audience: 'a', mode } }, tasks: [] }));
  assert(hd('review', [{ n: 1, title: 'a' }], undefined).includes('data-sa="mode" data-mode="story"') && hd('review', [], undefined).includes('Đổi sang series truyện'), 'switch to story');
  assert(hd('draft', [], 'story').includes('data-mode="facts"'), 'switch to facts');
  const adv = { id: 'S06', theme: 't', state: 'review', episodes: [{ n: 1, title: 'a' }], settings: { episodes: 3, duration_s: 60, audience: 'a', mode: 'story' },
    plan_warnings: ['W1', 'khác'], plan_advice: [{ id: 'a1', episode: 3, text: 'W1', fix: 'Giữ nguyên cliffhanger tập 2…', instruction: 'x' }] };
  const ah = String(S.Advice(adv));
  assert(ah.includes('💡 Đề xuất:') && ah.includes('data-sa="fix" data-id="a1"') && ah.includes('⚠ khác') && (ah.match(/W1/g) || []).length === 1, 'advice card');
  assert(!String(S.Advice({ ...adv, episodes: [{ n: 1, title: 'a', job: '0016' }] })).includes('data-sa="fix"'), 'advice: no auto-fix once made');
  assert(String(S.Advice({ ...adv, plan_advice: [...adv.plan_advice, { ...adv.plan_advice[0], id: 'a2', text: 'W2' }] })).includes('Đồng ý tất cả đề xuất'), 'advice: all');
  {
    const E = await import(`${root}/ui/js/components/EnginePicker.js`);
    const cat = { default: { creative: { fallback_models: [] } }, local: { sources: [
      { id: 'ollama', label: 'Ollama', provider: 'ollama', external: false, models: [{ id: 'qwen3:8b', label: 'qwen3:8b', tier: 'strong' }] },
      { id: 'acc1', label: 'Google Gemini · PHM', provider: 'gemini', external: true, models: [
        { id: 'api:acc1:gemini-3.1-flash-lite', label: 'gemini-3.1-flash-lite', tier: 'medium' }, { id: 'api:acc1:gemini-2.5-flash', label: 'gemini-2.5-flash', tier: 'strong' }] },
      { id: 'acc2', label: 'Google Gemini · 43K14', provider: 'gemini', external: true, models: [{ id: 'api:acc2:gemini-2.5-pro', label: 'gemini-2.5-pro', tier: 'strong' }] },
      { id: 'acc3', label: 'OpenRouter · Vnext', provider: 'openrouter', external: true, models: [
        { id: 'api:acc3:x-blocked', label: 'x', tier: 'strong', blocked: true }, { id: 'api:acc3:deepseek', label: 'deepseek', tier: 'strong' }] }] } };
    assert(JSON.stringify(E.suggestFallbacks(cat, 'api:acc1:gemini-3.1-flash-lite')) === '["api:acc1:gemini-2.5-flash","api:acc3:deepseek"]', 'suggest: other model + other provider');
    const ff = String(E.FallbackFields(cat, { prefix: 'se_', value: ['api:acc3:deepseek'] }));
    assert(ff.includes('name="se_fallback_0_model"') && ff.includes('name="se_fallback_1_model"') && /value="api:acc3:deepseek"[^>]*selected/.test(ff), 'fallback fields');
    assert((ff.match(/data-engine-picker/g) || []).length === 2 && ff.includes('data-ep="source"') && ff.includes('Nên dùng') && ff.includes('— Không dùng —'), 'fallback = same picker (source → model, fit groups)');
    assert(/<option value="acc3"[^>]*selected/.test(ff), 'fallback: source of the chosen model selected');
    assert(String(E.FallbackFields(cat, { inherit: ['api:acc1:gemini-2.5-flash'] })).includes('Theo config (gemini-2.5-flash)'), 'fallback: config default shown');
    const vals = { se_fallback_0_model: 'api:a:x', se_fallback_1_model: 'api:a:x' };
    assert(JSON.stringify(E.readFallbacks((k) => vals[k], 'se_')) === '["api:a:x"]', 'readFallbacks dedupe');
    assert(S.engineLine({ engine: 'local', model: 'api:a:lite', fallback_models: ['api:a:gemini-2.5-flash'] }).endsWith('dự phòng: gemini-2.5-flash'), 'engine line fallback');
  }
  assert(S.engineLine({ engine: 'local', model: 'api:acc1:gemini-3.1-flash-lite' }) === 'Local-AI · gemini-3.1-flash-lite' && S.engineLine({ engine: 'claude', claude_model: 'sonnet' }) === 'Claude · sonnet'
    && S.engineLine({}).startsWith('theo mặc định'), 'engine line');
  assert(hd('plan_failed', [], 'story').includes('data-sa="engine"') && !hd('done', [], 'story').includes('data-sa="engine"'), 'engine change button');
  const failed = String(S.SeriesHeader({ series: { id: 'S06', theme: 't', state: 'plan_failed', episodes: [], plan_issues: ['Model lỗi: [error] 503 provider đang lỗi'],
    settings: { episodes: 3, duration_s: 60, audience: 'a', mode: 'story', engine: 'local', model: 'api:a:gemini' } }, tasks: [] }));
  assert(failed.includes('Đổi model &amp; lập lại') || failed.includes('Đổi model & lập lại'), 'model error: button in the error box');
  assert(!String(S.SeriesHeader({ series: { id: 'S06', theme: 't', state: 'plan_failed', episodes: [], plan_issues: ['Tập 1: thiếu góc'],
    settings: { episodes: 3, duration_s: 60, audience: 'a' } }, tasks: [] })).includes('lập lại</button>'), 'QA error: no model button');
  assert(!hd('review', [{ n: 1, title: 'a', job: '0016' }], 'story').includes('data-sa="mode"') && !hd('running', [], 'story').includes('data-sa="mode"'), 'no switch once made');
  assert(String(S.SeriesCard({ id: 'S05', theme: 't', state: 'review', settings: { mode: 'story', duration_s: 60 }, episodes: 3, done: 0, created: '2026-11-24T01:00:00' })).includes('📖 Truyện'), 'story card');
}
{
  // series S2: episode status + run controls
  const S = await import(`${root}/ui/js/components/series/SeriesParts.js`);
  const st = String(S.EpisodeStatus({ status: 'running', job: '0003' }, { done: 5, total: 9, stage: 'assets', progress: { step: 'images', images: { done: 3, todo: 8, left_s: 255 } } }));
  assert(st.includes('đang làm') && st.includes('5/9 · Giọng · ảnh · nhạc · ảnh 3/8'), 'episode status running');
  assert(String(S.EpisodeStatus({ status: 'done' }, { done: 9, total: 9 })).includes('xong'), 'episode status done');
  const base = { id: 'S01', theme: 't', settings: { episodes: 3, duration_s: 60, audience: 'a' }, plan_issues: [] };
  const eps = [{ n: 1, status: 'done', job: '0002' }, { n: 2, status: 'failed', job: '0003' }, { n: 3, status: 'planned' }];
  const paused = String(S.SeriesHeader({ series: { ...base, state: 'paused', episodes: eps }, tasks: [] }));
  assert(paused.includes('data-sa="resume"') && paused.includes('Bỏ qua tập lỗi') && paused.includes('1/3 tập xong'), 'paused header');
  const running = String(S.SeriesHeader({ series: { ...base, state: 'running', episodes: [eps[0], { n: 2, status: 'running', job: '0003' }, eps[2]] }, tasks: [] }));
  assert(running.includes('data-sa="pause"') && running.includes('Bỏ qua tập đang làm') && !running.includes('data-sa="replan"'), 'running header');
  const review = String(S.SeriesHeader({ series: { ...base, state: 'review', episodes: [] }, tasks: [] }));
  assert(review.includes('Duyệt kế hoạch & chạy'), 'review header');
  const ed = String(S.PlanEditor({ episodes: eps.map((e) => ({ ...e, title: 't', question: 'q', angle: 'a', fact_ids: [] })) }, null,
    { editable: false, jobs: { '0002': { done: 9, total: 9 }, '0003': { done: 4, total: 9, stage: 'script' } } }));
  assert(ed.includes('#0002 →') && ed.includes('lỗi / bị huỷ') && ed.includes('chưa tạo'), 'plan editor statuses');
}
{
  // series S3: totals, timeline, card chip, drawer line
  const S = await import(`${root}/ui/js/components/series/SeriesParts.js`);
  assert(S.TotalsLine({ done: 2, episodes: 3, work_s: 1380, total_s: 1500, tokens: 120000, left_s: 660 }) === '2/3 tập xong · ⏱ máy 23 phút (tính cả chờ: 25 phút) · 🔤 120.0k token · còn ~11 phút (ước tính)', 'series totals');
  const tl = String(S.Timeline({ series: { episodes: [{ n: 1, title: 'Tập A', status: 'done', job: '0002' }, { n: 2, title: 'Tập B', status: 'planned' }] },
    jobs: { '0002': { thumbnail: 'qa/hook.jpg', files_v: 9, done: 9, total: 9, timing: { total_s: 660, wait_s: 0, done: true } } } }));
  assert(tl.includes('href="#/videos/0002"') && tl.includes('Phần 1/2') && tl.includes('/api/jobs/0002/file/qa/hook.jpg?v=9') && tl.includes('⏱ 11 phút') && tl.includes('chưa tạo'), 'series timeline');
  const head = String(S.SeriesHeader({ series: { id: 'S01', theme: 't', state: 'done', settings: { episodes: 1, duration_s: 60, audience: 'a' }, plan_issues: [],
    episodes: [{ n: 1, status: 'done', job: '0002' }] }, tasks: [], totals: { done: 1, episodes: 1, work_s: 600, total_s: 600, tokens: 1000, left_s: null } }));
  assert(head.includes('data-sa="copy-captions"') && head.includes('href="#/videos?series=S01"') && head.includes('1/1 tập xong · ⏱ máy 10 phút'), 'series header done');
  assert(String(VideoCard({ ...job, series: { id: 'S01', n: 2, total: 3, title: 'Ngủ' } })).includes('🎞 S01 · 2/3'), 'card series chip');
  assert(String(VideoCard({ ...job, channel: 'tre-em' })).includes('📺 tre-em'), 'card channel chip');   // 📺 = kênh, 🎞 = series
  const { DrawerHeader: DH2 } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  const dh = String(DH2({ ...detail, card: { ...detail.card, series: { id: 'S01', n: 2, total: 3, title: 'Ngủ & não', prev_job: '0002', next_job: '0004' } } }));
  assert(dh.includes('Tập 2/3 của series') && dh.includes('href="#/series/S01"') && dh.includes('href="#/videos/0002"') && dh.includes('#0004'), 'drawer series line');
}
{
  // series S4: locked episodes while running, budget, link warnings, drawer warning
  const S = await import(`${root}/ui/js/components/series/SeriesParts.js`);
  const eps = [{ n: 1, status: 'done', job: '0005', title: 'A', question: 'q', angle: 'a', fact_ids: [] },
    { n: 2, status: 'planned', title: 'B', question: 'q2', angle: 'b', fact_ids: [] }, { n: 3, status: 'planned', title: 'C', question: 'q3', angle: 'c', fact_ids: [] }];
  assert(S.lockedCount(eps) === 1, 'locked count');
  const ed = String(S.PlanEditor({ episodes: eps }, null, { editable: true }));
  assert(ed.includes('đã làm — giữ nguyên') && /data-ep="0"[^>]*disabled/.test(ed) && !/data-ep="1"[^>]*disabled/.test(ed), 'made episode locked');
  assert(!ed.includes('data-sa="up" data-i="0"') && /data-sa="up" data-i="1"[^>]*disabled/.test(ed), 'cannot move above the made ones');
  const pf = { title_1: 'B2', question_1: 'Q', angle_1: 'g', facts_1: 'f04', title_2: 'C2', question_2: 'Q3', angle_2: 'h', facts_2: '' };
  globalThis.FormData = class { constructor() {} get(k) { return pf[k] ?? null; } };
  const rp = S.readPlan({}, 3, 1);
  assert(rp.episodes.length === 2 && rp.episodes[0].title === 'B2' && rp.episodes[1].title === 'C2', 'readPlan skips made episodes');
  const fd = { theme: 'x', max_tokens: '500000' };
  globalThis.FormData = class { constructor() {} get(k) { return fd[k] ?? null; } };
  assert(S.readSeriesForm({}).max_tokens === 500000, 'form budget');
  const head = String(S.SeriesHeader({ series: { id: 'S01', theme: 't', state: 'running', settings: { episodes: 3, duration_s: 60, audience: 'a' }, plan_issues: [], episodes: eps },
    tasks: [], budget: { max_tokens: 100000, used: 120000, left: -20000 }, link_warnings: [{ job: '0005', text: 'Tập 1 (#0005): open loop không còn hỏi' }] }));
  assert(head.includes('120.0k / 100.0k token — đã hết') && head.includes('data-sa="budget"') && head.includes('Tập đã sửa có thể lệch với tập kề (1)'), 'header budget + warnings');
  const { DrawerHeader: DH3 } = await import(`${root}/ui/js/components/job/JobDrawer.js`);
  assert(String(DH3({ ...detail, card: { ...detail.card, series: { id: 'S01', n: 1, total: 3, warnings: ['câu nhắc lệch'] } } })).includes('⚠ câu nhắc lệch'), 'drawer series warning');
}
{
  // series: auto retry of failed episodes
  const S = await import(`${root}/ui/js/components/series/SeriesParts.js`);
  const f = String(S.SeriesForm({}));
  assert(f.includes('name="auto_retry"') && f.includes('<option value="2" selected>2 lần</option>') && f.includes('Bỏ qua tập đó, chạy tập sau'), 'form retry');
  const fd = { theme: 'x', auto_retry: '3', on_fail: 'skip' };
  globalThis.FormData = class { constructor() {} get(k) { return fd[k] ?? null; } };
  const v = S.readSeriesForm({});
  assert(v.auto_retry === 3 && v.on_fail === 'skip', 'form retry read');
  const head = String(S.SeriesHeader({ series: { id: 'S01', theme: 't', state: 'running', settings: { episodes: 3, duration_s: 60, audience: 'a', auto_retry: 1, on_fail: 'skip' }, plan_issues: [], episodes: [] }, tasks: [] }));
  assert(head.includes('🔁 Tập lỗi tự chạy lại 1 lần · vẫn lỗi: bỏ qua tập, chạy tiếp') && head.includes('data-sa="retry"'), 'header retry');
  assert(String(S.EpisodeStatus({ status: 'running', retries: 1 }, null)).includes('🔁 1'), 'episode retries');
}
// ---- đăng bài (docs/PUBLISH-PLAN.md §6): dialog + accounts card
{
  const P = await import(`${root}/ui/js/components/publish/PublishDialog.js`);
  const { AccountsCard } = await import(`${root}/ui/js/components/publish/AccountsCard.js`);
  const post = (p, extra = {}) => ({ platform: p, title: p === 'youtube' ? 'Tiêu đề <b>' : '', text: 'Caption <script>x</script>', caption: 1,
    privacy: p === 'youtube' ? 'private' : null, ai_label: p !== 'facebook', publish_at: null, mode: p === 'tiktok' ? 'inbox' : null, edited: false, ...extra });
  const accounts = { youtube: { label: 'YouTube Shorts', connected: true, account: { name: 'Kênh <i>' } }, facebook: { label: 'Facebook Reels', connected: false }, tiktok: { label: 'TikTok', connected: true } };
  const res = { release: 3, blocks: [], warnings: [], checklist: ['Bật nhãn AI'], accounts, defaults: { tiktok_mode: 'inbox' },
    posts: { youtube: { ok: true, blocks: [], warnings: [], post: post('youtube'), requests: [{ step: 'x', method: 'POST', url: 'https://y' }] },
      facebook: { ok: false, blocks: ['Chưa kết nối tài khoản'], warnings: [], post: post('facebook'), requests: [] } },
    history: [{ platform: 'youtube', release: 2, state: 'published', at: '2026-11-24T10:00:00+07:00', url: 'javascript:alert(1)' },
      { platform: 'tiktok', release: 3, state: 'inbox', at: '2026-11-25T10:00:00+07:00', text: 'cap', url: null, note: 'vào hộp nháp' }] };
  const st = { to: ['youtube', 'facebook'], caption: 1, privacy: {}, edits: {}, at: '', again: false, ticks: [true] };
  const body = String(P.PublishBody(res, st));
  assert(!body.includes('<script>x') && body.includes('Caption &lt;script&gt;') && body.includes('value="Tiêu đề &lt;b&gt;"'), 'publish escapes');
  assert(body.includes('✓ Kênh &lt;i&gt;') && body.includes('chưa kết nối — Trạng thái') && body.includes('✘ Chưa kết nối tài khoản'), 'publish accounts + blocks');
  assert(/data-action="pub-post"[^>]*disabled/.test(body), 'post disabled while a platform blocks');
  assert(P.canPost(res, { ...st, to: ['youtube'] }) && !P.canPost(res, st) && !P.canPost(res, { ...st, to: [] }), 'canPost');
  assert(!P.canPost({ ...res, blocks: ['Chưa xác nhận checklist'] }, { ...st, to: ['youtube'] }), 'common block stops all');
  assert(P.checklistDone(res, [true]) && !P.checklistDone(res, []) && !P.checklistDone(res, [false]) && !P.checklistDone(null, [true]), 'checklist ticks by index');
  assert(P.checklistDone({ checklist: [] }, []), 'no checklist = done');
  const lab = String(P.AiLabel({ ai_label: { made: 'giọng <b>', platforms: { youtube: 'auto', facebook: 'manual' } }, after: ['Ghim comment'] }));
  assert(lab.includes('studio tự bật') && lab.includes('bật tay ngay sau khi đăng') && lab.includes('giọng &lt;b&gt;') && lab.includes('Sau khi đăng') && !lab.includes('type="checkbox"'), 'AI label: per platform, no box to tick');
  assert(String(P.AiLabel({})) === '', 'AI label: nothing to say');
  const ytPost = { thumbnail: 's01' };
  const ytRes = { job: '0042', pictures: [{ id: 's01', file: 'assets/images/s01.png' }, { id: 's02', file: 'assets/images/s02.png' }] };
  const ex = String(P.YouTubeExtras(ytPost, ytRes, { edits: {}, playlists: [{ id: 'PLexisting01', title: 'Giấc <ngủ>', count: 4 }] }));
  assert(ex.includes('<option value="s01" selected>') && ex.includes('assets/images/s01.png') && ex.includes('Giấc &lt;ngủ&gt; (4)'), 'youtube extras: thumbnail s01 + playlists');
  assert(String(P.YouTubeExtras(ytPost, ytRes, { edits: {}, playlists: null })).includes('đang tải'), 'playlists loading');
  assert(String(P.YouTubeExtras(ytPost, ytRes, { edits: { youtube: { playlist_new: 'Mới' } }, playlists: [] })).includes('data-field="playlist_new"'), 'new playlist: name input');
  assert(P.waiting([{ state: 'processing' }]) && P.waiting([{ state: 'inbox' }]) && !P.waiting([{ state: 'published' }]), 'waiting states');
  const hist = String(P.PostHistory(res.history));
  assert(hist.indexOf('YouTube Shorts') > hist.indexOf('TikTok') && hist.includes('Trong hộp nháp TikTok') && hist.includes('data-action="pub-copy"'), 'history newest first + inbox copy');
  assert(!hist.includes('javascript:'), 'history keeps only https links');
  assert(String(P.PostHistory([])).includes('Chưa đăng lần nào'), 'history empty');
  const card = String(AccountsCard({ tiktok_mode: 'inbox', platforms: {
    youtube: { label: 'YouTube Shorts', app: true, missing: [], connected: true, account: { name: 'Kênh' }, last: null },
    facebook: { label: 'Facebook Reels', app: false, missing: ['FACEBOOK_PAGE_ID'], connected: false, account: null, last: { ok: false, message: 'state <x>' } },
    tiktok: { label: 'TikTok', app: true, missing: [], connected: false, account: null, last: null } } }, { waiting: 'tiktok' }));
  assert(card.includes('✓ Kênh') && card.includes('Kết nối lại') && card.includes('data-action="acc-disconnect" data-p="youtube"'), 'accounts connected');
  assert(card.includes('Thiếu FACEBOOK_PAGE_ID') && card.includes('state &lt;x&gt;') && card.includes('Đang chờ đăng nhập'), 'accounts missing / error / waiting');
  assert(/data-action="acc-connect" data-p="facebook"[^>]*disabled/.test(card) && /data-action="acc-connect" data-p="tiktok"[^>]*disabled/.test(card), 'connect disabled');
  // CHANNEL-PLAN P3: a channel's own accounts — not connected = posts with the studio's; Facebook asks for its Page
  const ch = String(AccountsCard({ channel: 'tre-em', platforms: {
    youtube: { label: 'YouTube Shorts', app: true, missing: [], connected: false, account: null, last: null },
    facebook: { label: 'Facebook Reels', app: true, missing: [], connected: true, account: { name: 'Trang Kênh' }, last: null, page_id: '66666' },
    tiktok: { label: 'TikTok', app: true, missing: [], connected: false, account: null, last: null } },
    studio: { youtube: { connected: true, account: { name: 'Kênh chung' } }, tiktok: { connected: false, account: null } } }, { channel: 'tre-em' }));
  assert(ch.includes('Tài khoản đăng bài của kênh') && ch.includes('đăng bằng tài khoản chung: Kênh chung'), 'channel: studio fallback');
  assert(ch.includes('tài khoản chung của studio cũng chưa') && ch.includes('name="page_id"') && ch.includes('value="66666"'), 'channel: none / page id');
  assert(ch.includes('__TRE_EM') && !String(card).includes('name="page_id"'), 'channel: token suffix; studio card has no page field');
}
// ---- hẹn giờ đăng (PB7): typed times, presets, picker
{
  const W = await import(`${root}/ui/js/components/publish/SchedulePicker.js`);
  const P = await import(`${root}/ui/js/components/publish/PublishDialog.js`);
  const now = new Date(2026, 10, 25, 14, 10);                                   // Wed 25/11/2026 14:10 (local)
  const cases = {
    '26/11/2026 19:00': '2026-11-26T19:00', '26/11 19h30': '2026-11-26T19:30', '26-11-26 7g': '2026-11-26T07:00',
    '2026-11-26 19:00': '2026-11-26T19:00', '2026-11-26T08:05': '2026-11-26T08:05', '19:00': '2026-11-25T19:00',
    '9h': '2026-11-26T09:00', 'mai 8h': '2026-11-26T08:00', 'ngày mai 8:30': '2026-11-26T08:30', 'tối nay 9h': '2026-11-25T21:00',
    'chiều mai 3h': '2026-11-26T15:00', 'nay 20h': '2026-11-25T20:00', '26/11': '2026-11-26T19:00',
  };
  for (const [text, want] of Object.entries(cases)) assert(W.parseWhen(text, now) === want, `parseWhen ${text} → ${W.parseWhen(text, now)}`);
  for (const bad of ['', 'abc', '31/02/2026 10:00', '25:00', '26/13 10:00']) assert(W.parseWhen(bad, now) === null, `parseWhen bad ${bad}`);
  assert(W.fmtWhen('2026-11-26T19:00') === 'Thứ Năm, 26/11/2026 · 19:00' && W.fmtInput('2026-11-26T19:00') === '26/11/2026 19:00', 'fmtWhen');
  assert(W.relative('2026-11-26T19:00', now) === 'còn 1 ngày 4 giờ' && W.relative('2026-11-25T14:40', now) === 'còn 30 phút'
    && W.relative('2026-11-25T14:00', now) === 'đã qua', 'relative');
  assert(W.tooSoon('2026-11-25T14:20', now) && !W.tooSoon('2026-11-25T14:30', now), 'tooSoon');
  const pre = W.presets(now);
  assert(pre[0].label === 'Sau 1 giờ' && pre[0].value === '2026-11-25T15:10' && pre.some((p) => p.label === 'Tối nay 19:00'), 'presets');
  assert(!W.presets(new Date(2026, 10, 25, 20, 0)).some((p) => p.label === 'Tối nay 19:00'), 'presets drop the past');
  assert(W.combine('2026-11-26', '') === '2026-11-26T19:00' && W.combine('', '10:00') === '', 'combine');
  const off = String(W.SchedulePicker({ scheduling: false, now }));
  assert(off.includes('value="now" data-action="when-mode" checked') && !off.includes('when-text'), 'picker off');
  const onp = String(W.SchedulePicker({ scheduling: true, at: '2026-11-26T19:00', now }));
  assert(onp.includes('value="26/11/2026 19:00"') && onp.includes('type="date"') && onp.includes('value="2026-11-26"')
    && onp.includes('type="time"') && onp.includes('value="19:00"') && onp.includes('Thứ Năm, 26/11/2026 · 19:00') && onp.includes('data-action="when-pick"'), 'picker on');
  assert(String(W.SchedulePicker({ scheduling: true, at: '2026-11-25T14:15', now })).includes('ít nhất 15 phút'), 'picker too soon');
  assert(String(W.SchedulePicker({ scheduling: true, at: '', now })).includes('Chưa chọn giờ'), 'picker empty');
  const res = { blocks: [], posts: { youtube: { ok: true } } };
  assert(!P.canPost(res, { to: ['youtube'], scheduling: true, at: '' }) && P.canPost(res, { to: ['youtube'], scheduling: true, at: '2026-11-26T19:00' }), 'canPost needs a time');
  const hist = String(P.PostHistory([{ id: 'p1234abcd', platform: 'facebook', release: 1, state: 'scheduled', at: '2026-11-25T10:00:00+07:00', publish_at: '2099-01-01T19:00:00+07:00' },
    { id: 'p5678abcd', platform: 'tiktok', release: 1, state: 'scheduled', at: '2026-11-25T10:00:00+07:00', publish_at: '2099-01-01T19:00:00+07:00' }]));
  assert(hist.includes('data-action="pub-cancel" data-id="p1234abcd"') && !hist.includes('data-action="pub-resched" data-id="p1234abcd"')
    && hist.includes('data-action="pub-resched" data-id="p5678abcd"') && hist.includes('Đã hẹn giờ'), 'history schedule actions');
}
{
  const P = await import(`${root}/ui/js/components/publish/PublishDialog.js`);
  const f = String(P.MusicLicenceForm({ name: 'lofi <x>.wav', hint: 'ACE-Step', suggest_ai: true }));
  assert(f.includes('lofi &lt;x&gt;.wav') && f.includes('value="ai" checked') && f.includes('value="ACE-Step 1.5"') && f.includes('data-action="lic-save"'), 'licence form ai');
  assert(String(P.MusicLicenceForm({ name: 'a.mp3', hint: '', suggest_ai: false })).includes('value="licensed" checked'), 'licence form licensed');
}
// ---- hướng dẫn tạo app đăng bài: safe markdown + the page
{
  const M = await import(`${root}/ui/js/util/markdown.js`);
  const G = await import(`${root}/ui/js/views/PublishSetupView.js`);
  const md = [
    '# Tiêu đề <script>', '', 'Đoạn **đậm** và *nghiêng* với `code <b>` và https://example.com/a.', '',
    '1. **Bước một** [link](https://x.test/p?a=1&b=2)', '   - con A', '   - con B', '     ```bash', '     ./run.sh', '     ```',
    '', '2. Bước hai [nội bộ](PLAN.md) · [icon](../site/app-icon-1024.png) · [thư mục](../site/)', '   > Lưu ý *quan trọng*',
    '', '| A | B |', '|---|---|', '| `x|y` | [l](javascript:alert(1)) |', '', '---', '## Mục 2 — Facebook', '### Con',
  ].join('\n');
  const out = String(M.renderMarkdown(md, { link: G.guideLink }));
  assert(!out.includes('<script') && out.includes('Tiêu đề &lt;script&gt;') && out.includes('<code class="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-[0.9em] break-all">code &lt;b&gt;</code>'), 'md escapes');
  assert(out.includes('<strong>đậm</strong>') && out.includes('<em>nghiêng</em>') && out.includes('href="https://example.com/a"'), 'md inline');
  assert(out.includes('<ol class="list-decimal pl-6 my-2">') && out.includes('<ul class="list-disc pl-6 my-2"><li class="my-1">con A</li>') && out.includes('data-text="./run.sh"'), 'md nested list + code');
  assert(out.includes('start=') === false && (out.match(/<ol/g) || []).length === 1, 'md one ordered list across a blank line');
  assert(out.includes('href="https://x.test/p?a=1&amp;b=2" target="_blank" rel="noopener noreferrer"'), 'md link https');
  assert(out.includes('nội bộ') && !out.includes('href="PLAN.md"'), 'md relative link → text');
  assert(out.includes('href="/api/publish/guide/file/app-icon-1024.png" download') && out.includes('href="/api/publish/guide/site.zip" download'), 'md site links');
  assert(out.includes('<blockquote') && out.includes('<em>quan trọng</em>'), 'md quote');
  assert(out.includes('<table') && out.includes('x|y') && !out.includes('javascript:'), 'md table keeps code pipe, drops js link');
  assert(out.includes('id="md-muc-2-facebook"') && out.includes('<hr'), 'md heading id + hr');
  const hs = M.headings(md);
  assert(hs.length === 2 && hs[0].id === 'md-muc-2-facebook' && hs[1].level === 3, 'headings');
  const g = { markdown: md, public_url: null, public_port: 8081, site_files: ['app-icon-1024.png'], redirects: { facebook: 'http://localhost:8080/api/publish/oauth/facebook/callback', tiktok: 'https://<địa chỉ public>/publish/oauth/tiktok/callback' },
    status: { youtube: { label: 'YouTube Shorts', app: true, missing: [], connected: true, account: { name: 'Kênh' } },
      facebook: { label: 'Facebook Reels', app: false, missing: ['FACEBOOK_PAGE_ID'], connected: false },
      tiktok: { label: 'TikTok', app: true, missing: [], connected: false } } };
  const page = String(G.GuidePage(g));
  assert(page.includes('✓ đã kết nối · Kênh') && page.includes('thiếu FACEBOOK_PAGE_ID') && page.includes('chưa có địa chỉ public') && page.includes('cổng 8081 → Public'), 'guide status');
  assert(page.includes('data-text="http://localhost:8080/api/publish/oauth/facebook/callback"') && page.includes('&lt;địa chỉ public&gt;') && page.includes('site.zip'), 'guide values');
  const set = String(G.GuidePage({ ...g, public_url: 'https://ab-8081.asse.devtunnels.ms', redirects: { ...g.redirects, tiktok: 'https://ab-8081.asse.devtunnels.ms/publish/oauth/tiktok/callback' } }));
  assert(set.includes('✓ có địa chỉ public') && set.includes('data-text="https://ab-8081.asse.devtunnels.ms/publish/oauth/tiktok/callback"')
    && set.includes('thêm Redirect URI mới'), 'guide: real TikTok redirect once the address is set');
  assert(page.includes('data-action="toc" data-id="md-muc-2-facebook"') && page.includes('Mục 2 — Facebook'), 'guide toc');
  assert(String(G.GuidePage(null)).includes('Đang tải'), 'guide loading');
}
// ---- series tự đăng (PB8): Lịch đăng
{
  const L = await import(`${root}/ui/js/components/series/PublishSchedule.js`);
  const v = { on: true, paused: 'Tập 2: Facebook: lỗi <x>', playlist_url: 'https://www.youtube.com/playlist?list=PL1', waiting: false,
    settings: { platforms: ['youtube', 'tiktok'], interval_h: 3, when: 'all_done', playlist: true, start: null },
    accounts: { youtube: { connected: true }, tiktok: { connected: false } },
    rows: [{ n: 1, title: 'Tập <1>', job: '0101', ready: true, fixed: true, at: '2026-11-26T19:00:00+07:00', shifted_from: null,
      posts: { youtube: { state: 'scheduled', url: 'https://www.youtube.com/shorts/v1' }, tiktok: { state: 'scheduled' } } },
    { n: 2, title: 'Tập 2', job: '0102', ready: true, fixed: true, at: '2026-11-26T22:00:00+07:00', shifted_from: '2026-11-26T21:00:00+07:00',
      posts: { youtube: { state: 'failed', error: 'quota' } } },
    { n: 3, title: 'Tập 3', job: null, ready: false, fixed: false, at: '2026-11-27T01:00:00+07:00', shifted_from: null, posts: {} }] };
  const out = String(L.PublishSchedule(v));
  assert(out.includes('⏸ Tạm dừng') && out.includes('lỗi &lt;x&gt;') && out.includes('Tập &lt;1&gt;') && out.includes('list=PL1'), 'schedule status');
  assert(out.includes('data-act="retry" data-n="2"') && !out.includes('data-act="retry" data-n="1"') && !out.includes('data-act="retry" data-n="3"'), 'retry only on a problem row');
  assert(out.includes('chờ video xong') && out.includes('(dự kiến)') && out.includes('dời từ') && out.includes('data-act="resume"'), 'schedule rows');
  assert(L.problem(v.rows[1], v.settings.platforms) && !L.problem(v.rows[0], v.settings.platforms) && !L.problem(v.rows[2], v.settings.platforms), 'problem');
  const form = String(L.PublishSchedule({ ...v, on: false, paused: null }, { showForm: true }));
  assert(form.includes('data-action="sp-save"') && form.includes('name="confirmed"') && form.includes('Bật tự đăng') && form.includes('chưa kết nối'), 'settings form');
  assert(String(L.PublishSchedule(null)).includes('Đang tải'), 'schedule loading');
  const wait = String(L.PublishSchedule({ ...v, paused: null, waiting: true }));
  assert(wait.includes('đang chờ <b>cả series làm xong</b> (xong 2/3 tập)') && wait.includes('Xong tập nào lên lịch tập đó'), 'waiting banner');
  const lim = String(L.PublishSchedule({ ...v, paused: null, wait_limit: { n: 5, until: '2026-11-25T18:40:00+07:00', tries: 1 } }));
  assert(lim.includes('Tập 5: kênh YouTube đã chạm giới hạn số video tải lên') && lim.includes('lần 1/8'), 'upload limit banner');
}
// ---- Kênh (channel profile)
{
  const CH = await import(`${root}/ui/js/components/channel/ChannelForm.js`);
  const p = CH.profileFromForm({ name: 'Kênh', handle: '', audience: 'Một bạn 20 tuổi', tone: 'Gần gũi', words_use: 'nói thật nha\n\n',
    words_never: 'cực kỳ\n chấn động ', never_claim: '', cta: '', look: 'cinematic', palette: '', tts_voice: '', hashtags: '#NguNgon,  kenh2', notes: '' });
  assert(p.voice.words_never.join('|') === 'cực kỳ|chấn động' && p.voice.words_use.length === 1 && p.tts_voice === null, 'channel lists');
  assert(p.hashtags.join(' ') === '#ngungon #kenh2', 'channel hashtags');
  const card = String(CH.ChannelCard({ id: 'main', name: '<b>x</b>', audience: 'a', voice: { tone: 't', words_never: ['x'] }, hashtags: ['#k'] }, 'main'));
  assert(!card.includes('<b>x</b>') && card.includes('mặc định') && card.includes('1 từ cấm'), 'channel card');
  const form = String(CH.ChannelProfileForm({ id: 'main', name: 'K', audience: 'a', voice: { tone: 't', words_never: ['cực kỳ', 'sốc'] }, hashtags: ['#k'] }));
  assert(form.includes('cực kỳ\nsốc') && form.includes('value="#k"') && form.includes('data-channel-form="edit"'), 'channel form');
  const data = { default: 'main', channels: [{ id: 'main', name: 'Ngủ Ngon' }, { id: 'tech', name: 'Công Nghệ' }] };
  const sel = String(CH.ChannelSelect(data, 'tech'));
  assert(sel.includes('Mặc định (Ngủ Ngon)') && sel.includes('value="tech" selected'), 'channel select');
  // CHANNEL-PLAN P1: always shown (first field), a draft is listed but disabled, the default's defaults pre-fill the form
  assert(String(CH.ChannelSelect({ default: 'main', channels: [] })).includes('Không theo kênh nào'), 'no channels → still a select');
  const withDraft = String(CH.ChannelSelect({ default: 'main', channels: [{ id: 'main', name: 'A' }, { id: 'x', name: 'Nháp', draft: true }] }));
  assert(withDraft.includes('value="x" disabled') && withDraft.includes('nháp, chưa dùng được'), 'drafts listed, not selectable');
  const field = String(CH.ChannelField({ default: 'main', channels: [{ id: 'tre-em', name: 'Trẻ em', draft: true }] }, ''));
  assert(field.includes('#/channels/tre-em') && field.includes('Kênh nháp chưa chọn được'), 'draft hint links its profile');
  assert(String(CH.ChannelField({ default: 'main', channels: [] }, '')).includes('tạo kênh'), 'no channel: create link');
  const kid = { id: 'tre-em', name: 'Trẻ em', tts_voice: 'Ngọc', defaults: { audience: 'Bố mẹ', duration_s: 45, music: 'library', music_track: 'a.wav', auto_approve: false } };
  const two = { default: 'tre-em', channels: [kid, { id: 'tech', name: 'Tech', draft: true }] };
  assert(CH.channelOf(two, '') === kid && CH.channelOf(two, 'tech') === null, 'channelOf: default / draft');
  const pf = CH.channelPrefill(kid);
  assert(pf.audience === 'Bố mẹ' && pf.duration === 45 && pf.music === 'track' && pf.music_track === 'a.wav' && pf.auto_approve === false && !('voice' in pf), 'prefill');
  const got = CH.applyPrefill({ audience: 'tôi gõ', duration: 60 }, pf, new Set(['audience']));
  assert(got.audience === 'tôi gõ' && got.duration === 45, 'prefill keeps fields typed by hand');
  const d = CH.defaultsFromForm({ d_audience: ' Bố mẹ ', d_duration_s: '45', d_character: '', d_music: 'track:a.wav', d_auto_approve: '1' });
  assert(d.audience === 'Bố mẹ' && d.duration_s === 45 && !('character' in d) && d.music === 'library' && d.music_track === 'a.wav' && d.auto_approve === true, 'defaults form');
  assert(JSON.stringify(CH.defaultsFromForm({ d_duration_s: '5', d_music: '' })) === '{}', 'empty defaults');
  const work = String(CH.ChannelWork(kid, { series: [], jobs: { items: [], total: 0 }, isDefault: false }));
  assert(work.includes('#/create?channel=tre-em') && work.includes('#/series?channel=tre-em&new=1') && work.includes('data-channel-act="default"'), 'channel page actions');
  assert(String(CH.ChannelWork({ id: 'x', draft: true }, {})).includes('còn là nháp'), 'draft: no create buttons');
  assert(String(CH.ChannelCard({ id: 'x', name: 'N', draft: true, voice: {} }, 'main')).includes('nháp'), 'draft badge');
  assert(String(CH.PromptPreview({ script: '# KÊNH', edit: '' })).includes('(không dùng)'), 'preview');
}
{
  const G = await import(`${root}/ui/js/views/GameView.js`);
  const page = String(G.GamePage());
  assert(page.includes('src="duti_pain.html"') && page.includes(`sandbox="${G.GAME_SANDBOX}"`) && !G.GAME_SANDBOX.includes('allow-same-origin')
    && page.includes('rel="noopener noreferrer"'), 'game: sandboxed iframe, no same-origin');
  const R = await import(`${root}/ui/js/routes.js`);
  assert(R.findRoute('/game')?.view === 'GameView', 'game route');
  const info = G.voiceInfo('// made by …\nwindow.DUTI_VOICE = {\n "voice": "Trúc Ly",\n "files": {"a": "1.mp3", "b": "2.mp3"}\n};\n');
  assert(info && info.voice === 'Trúc Ly' && info.count === 2 && G.voiceInfo('nope') === null, 'game voice manifest');
  const none = String(G.VoiceBar(null)), some = String(G.VoiceBar(info));
  assert(none.includes('data-task-kind="game_voice"') && none.includes('Tạo giọng đọc AI') && none.includes('giọng của trình duyệt'), 'voice bar: none yet');
  assert(some.includes('Trúc Ly · 2 câu') && some.includes('Đọc lại tất cả') && some.includes('&quot;force&quot;:&quot;1&quot;'), 'voice bar: made');
}
{
  const B = await import(`${root}/ui/js/views/BeatView.js`);
  const A = await import(`${root}/ui/js/api.js`);
  const R = await import(`${root}/ui/js/routes.js`);
  assert(R.findRoute('/beat')?.view === 'BeatView', 'beat route');
  const id = '20261130-145501-ab12';
  const yt = { id, title: 'Ngã 3', created_at: '2026-11-30T14:55:01', has_source: false, has_beat: false, busy: false, files: {},
    source: { kind: 'youtube', video_id: 'dQw4w9WgXcQ', url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' } };
  const fresh = String(B.BeatItem(yt));
  assert(fresh.includes('data-beat="fetch-split"') && fresh.includes('Chưa lấy nhạc') && !fresh.includes('<audio'), 'beat: youtube not fetched');
  const done = String(B.BeatItem({ ...yt, has_source: true, has_beat: true, source: { ...yt.source, duration_s: 252 },
    result: { model: 'htdemucs.yaml', at: '2026-11-30T15:00:00', seconds: 14, crowd: true, denoise: false } }));
  assert((done.match(/<audio/g) || []).length === 3 && done.includes('✓ Đã tách trong 14 giây · bỏ vỗ tay') && done.includes('Tách lại')
    && done.includes(`/api/beat/${id}/file/beat_wav?v=2026-11-30T15%3A00%3A00&amp;dl=1`) && done.includes('data-opt="' + id + '-crowd" checked'), 'beat: done');
  const busy = String(B.BeatItem({ ...yt, has_source: true, busy: true }));
  assert(busy.includes('Đang tách beat') && (busy.match(/disabled/g) || []).length >= 2, 'beat: busy disables actions');
  const evil = String(B.BeatItem({ ...yt, source: { kind: 'youtube', url: 'javascript:alert(1)' } }));
  assert(!evil.includes('javascript:'), 'beat: only http(s) links');
  assert(String(B.InstallCard({ installed: true })) === '' && String(B.InstallCard({ installed: false })).includes('data-task-kind="beat_install"')
    && String(B.InstallCard({ installed: false }, true)).includes('Đang cài'), 'beat: install card');
  assert(String(B.BeatList([])).includes('Chưa có bài nào') && String(B.AddForms({})).includes('Content ID'), 'beat: empty + rights note');
  assert(A.beatFileUrl('a/b', 'beat') === '/api/beat/a%2Fb/file/beat', 'beat file url');
  // several models, a version each: pick one, compare, use
  assert(A.beatFileUrl('x', 'beat', { version: 'roformer' }) === '/api/beat/x/file/beat?version=roformer', 'beat file url: version');
  const seps = [{ key: 'demucs', label: 'Demucs', note: 'nhanh', downloaded: true }, { key: 'demucs_ft', label: 'Demucs FT', note: 'kỹ', downloaded: false },
    { key: 'mdx', label: 'MDX-Net Inst HQ3', note: 'dày', downloaded: true }, { key: 'roformer', label: 'BS-RoFormer', note: 'mịn', downloaded: true }];
  const ms = String(B.ModelSelect('p-', seps, 'mdx'));
  assert((ms.match(/<option/g) || []).length === 4 && ms.includes('<option value="mdx" title="dày" selected>') && ms.includes('(tải model lần đầu)'), 'beat: model picker');
  assert(String(B.Options('p-', { key: 'roformer' }, seps)).includes('value="roformer" title="mịn" selected'), 'beat: last model preselected');
  const two = { ...yt, has_source: true, has_beat: true, active_version: 'roformer', result: { key: 'roformer', label: 'BS-RoFormer', at: 'b' },
    versions: { demucs: { key: 'demucs', label: 'Demucs', at: '2026-12-01T10:00:00', seconds: 14 }, roformer: { key: 'roformer', label: 'BS-RoFormer', at: '2026-12-02T10:00:00', seconds: 110, crowd: true } } };
  const vv = String(B.Versions(two, seps));
  assert(vv.includes('So sánh các bản tách (2)') && vv.includes('version=demucs') && vv.includes('version=roformer')
    && vv.includes('data-beat="use" data-version="demucs"') && !vv.includes('data-version="roformer"') && vv.includes('✓ đang dùng') && vv.includes('bỏ vỗ tay'), 'beat: versions to compare');
  assert(String(B.Versions({ ...two, versions: { demucs: two.versions.demucs } }, seps)).includes('chọn model khác') && String(B.Versions(yt, seps)) === '', 'beat: one / no version');
  assert(String(B.BeatItem(two, seps)).includes('Beat (BS-RoFormer)') && String(B.BeatItem(two, seps)).includes('So sánh các bản tách'), 'beat: item shows versions');
  // karaoke (docs/KARAOKE-PLAN.md)
  const K = await import(`${root}/ui/js/components/beat/Karaoke.js`);
  const kara = String(B.BeatItem({ ...yt, has_source: true, has_beat: true, has_video: true, has_karaoke: true, takes: 2, best_score: 84,
    result: { at: 'x', seconds: 1 } }));
  assert(kara.includes(`href="#/beat/${id}/sing"`) && kara.includes('Video karaoke') && kara.includes('<video') && kara.includes('cao nhất')
    && !kara.includes('data-beat="video"'), 'beat: karaoke item');
  assert(String(B.BeatItem({ ...yt, has_source: true, has_beat: true })).includes('data-beat="video"')
    && String(B.BeatItem(yt)).includes('data-beat="video-split"') && String(B.AddForms({})).includes('value="karaoke"'), 'beat: get the video');
  assert(!K.canRecord({ isSecureContext: false, navigator: { mediaDevices: { getUserMedia() {} } }, MediaRecorder() {} })
    && K.canRecord({ isSecureContext: true, navigator: { mediaDevices: { getUserMedia() {} } }, MediaRecorder() {} }), 'karaoke: mic only on secure pages');
  assert(K.extOf('audio/webm;codecs=opus') === 'webm' && K.extOf('audio/mp4') === 'mp4' && K.extOf('audio/ogg') === 'ogg', 'karaoke: file ext');
  const p = K.chartPaths({ step_s: 0.1, from_s: 0, ref: [60, 62, null, 64], take: [null, 61, 61, 65] }, 300, 100);
  assert(p.ref === 'M0.0 77.8L100.0 55.6M300.0 33.3' && p.hi === 67 && p.take.startsWith('M100.0') && (p.take.match(/M/g) || []).length === 1 && p.lo === 58, 'karaoke: chart paths break on silence');
  assert(K.chartPaths({ ref: [null], take: [] }) === null && String(K.PitchChart({ ref: [], take: [] })) === '', 'karaoke: empty chart');
  const scored = { n: 3, created_at: '2026-12-01T09:00:00', start_s: 10, duration_s: 60, has_mix: true, scored_at: 'y',
    score: { total: 72, pitch: null, rhythm: 80, completeness: 60, pitched: false, offset_ms: -250, comment: 'Bài rap', from_s: 10, to_s: 70,
      worst: [{ from_s: 30, to_s: 35, text: 'chưa hát đoạn này' }], chart: { step_s: 0.1, from_s: 10, ref: [60, 61], take: [60, 60] } } };
  const card = String(K.TakeCard(scored, id));
  assert(card.includes('>72<') && card.includes('Cao độ') && card.includes('—') && card.includes('250 ms') && card.includes('/takes/3/mix')
    && card.includes('data-at="20.3"') && card.includes('<svg'), 'karaoke: scored take');
  assert(K.mixTime({ start_s: 10, score: { offset_ms: -250 } }, 30) === 20.25 && K.mixTime({ start_s: 0, score: { offset_ms: -500 } }, 3) === 3, 'karaoke: seek in mix');
  assert(String(K.TakeCard({ ...scored, score: null, scoring: true }, id)).includes('Đang chấm') && String(K.TakeList([], id)).includes('Chưa hát'), 'karaoke: scoring / empty');
  const page = String(K.SingPage({ id, title: 'Ngã 3', has_beat: true, has_karaoke: true, best_score: null }, { mic: false }));
  assert(page.includes('data-sing-form="upload"') && page.includes('/file/karaoke') && !page.includes('data-sing="start"') && page.includes('tai nghe'), 'karaoke: no mic → upload');
  assert(String(K.SingPage({ id, title: 'x', has_beat: true, has_karaoke: false }, { mic: true })).includes('data-sing="start"'), 'karaoke: mic page, beat only');
  assert(String(K.SingPage({ id, title: 'x', has_beat: true, karaoke: { pitch: false } })).includes('data-sing="pitch" >')
    && String(K.SingPage({ id, title: 'x', has_beat: true })).includes('data-sing="pitch" checked'), 'karaoke: pitch setting');
  assert(card.includes('Chấm lại') && !String(K.TakeCard({ ...scored, scoring: true }, id)).includes('Chấm lại'), 'karaoke: rescore button');
  // live monitor: hear yourself in the headphones
  assert(JSON.stringify(K.cleanMix({ voice: 9, echo: -1, music: 'x', monitor: 0, auto: 0, out: 'tv', speakerDelay: 5 }))
    === JSON.stringify({ monitor: false, auto: false, out: 'headphones', voice: 3, echo: 0, music: 1, speakerDelay: 0.8 }), 'monitor: clamp');
  assert(K.cleanMix({}).auto === true && K.cleanMix({}).music === 1 && K.cleanMix({}).out === 'headphones', 'monitor: defaults (music full)');
  assert(Math.round(K.dbfs(0.1)) === -20 && K.dbfs(0) === -Infinity, 'monitor: dBFS');
  // take #1 of "Cách Em 1 Milimet": room noise 0.008 everywhere — it must not be taken for a voice and boosted ×12
  const room = Array(30).fill(0.008);
  const floor = K.noiseFloor(room);
  assert(floor === 0.008 && K.levelOf(room, floor) === null && K.autoGain(K.levelOf(room, floor), floor) === 1, 'monitor: room noise is not a voice');
  const singing = [...Array(10).fill(0.008), ...Array(20).fill(0.05)];
  const f2 = K.noiseFloor(singing);
  assert(K.levelOf(singing, f2) === 0.05 && Math.abs(K.autoGain(0.05, f2) - 1.25) < 1e-9, 'monitor: boost capped by the room noise (noise ≤ −40 dB)');
  assert(Math.abs(K.autoGain(0.01, 0.0005) - 6) < 1e-9 && K.autoGain(0.5, 0) === 1, 'monitor: quiet mic in a quiet room: at most ×6');
  assert(K.gateOpen(0.05, 0.008) && !K.gateOpen(0.012, 0.008) && !K.gateOpen(0.002, 0), 'monitor: gate');
  // feedback: a pure tone 50 dB over the rest, held 0.8 s → howl; a sung note (harmonics, ~30 dB over) → not
  const tone = (peakAt, peak, rest) => Float32Array.from({ length: 512 }, (_, i) => (i === peakAt ? peak : rest));
  const howl1 = K.createHowlDetector();
  assert(!howl1(tone(100, -20, -80), 0) && !howl1(tone(100, -20, -80), 500) && howl1(tone(101, -20, -80), 900), 'monitor: howl held 0.8 s');
  const hd2 = K.createHowlDetector();
  assert(!hd2(tone(100, -20, -50), 0) && !hd2(tone(100, -20, -50), 1000), 'monitor: a sung note is not a howl');
  const hd3 = K.createHowlDetector();
  assert(!hd3(tone(100, -20, -80), 0) && !hd3(tone(200, -20, -80), 900), 'monitor: a moving peak is not a howl');
  assert(K.micText(null, 1, 0.008).includes('phòng ồn') && K.micText(0.05, 1.25).startsWith('micro -26 dB · tự tăng +2 dB'), 'monitor: mic text');
  const gs = K.monitorGains({ monitor: true, voice: 1.5, echo: 0.2, out: 'speakers' });
  assert(gs.dry === 0 && gs.wet === 0 && K.monitorGains({ monitor: true, voice: 1.5, echo: 0.2 }).dry === 1.5, 'monitor: never your voice on the speakers');
  const spk = String(K.Mixer({ out: 'speakers', speakerDelay: 0.18 }, true));
  assert(spk.includes('data-out="speakers"') && spk.includes('data-sing="measure"') && spk.includes('+180 ms') && spk.includes('data-mix="monitor" checked disabled'), 'monitor: speakers mode');
  assert(!String(K.Mixer({}, true)).includes('data-sing="measure"'), 'monitor: no delay measuring on headphones');
  // speaker delay: median of what the mic heard, minus what the browser knows (+ the mic's 20 ms)
  assert(Math.abs(K.beepDelays([1, 1.6, 2.2], [1.25, 1.86, null]) - 0.26) < 1e-9 && K.beepDelays([1, 2], [null, null]) === null, 'speaker delay: beeps');
  assert(Math.abs(K.extraDelay(0.26, 0.04) - 0.2) < 1e-9 && K.extraDelay(0.03, 0.04) === 0 && K.latencyText(40, 'speakers').includes('Đo độ trễ loa'), 'speaker delay: extra');
  assert(String(K.SingPage({ id, title: 'x', has_beat: true, has_karaoke_audio: true })).includes('/file/karaoke_audio'), 'karaoke audio (no video)');
  assert(String(K.Mixer({}, true)).includes('data-mix="auto" checked') && String(K.Mixer({}, true)).includes('max="3"'), 'monitor: auto box + range');
  const store = { getItem: () => '{"voice":1.5,"echo":0.3}' };
  assert(K.loadMix(store).voice === 1.5 && K.loadMix(store).monitor === true && K.loadMix({ getItem: () => 'bad json' }).voice === K.MIX_DEFAULT.voice
    && K.loadMix({ getItem() { throw new Error('blocked'); } }).echo === K.MIX_DEFAULT.echo, 'monitor: saved settings, broken storage');
  const g = K.monitorGains({ monitor: true, voice: 1.5, echo: 0.2 });
  assert(g.dry === 1.5 && Math.abs(g.wet - 0.3) < 1e-9 && K.monitorGains({ monitor: false, voice: 2, echo: 0.5 }).dry === 0, 'monitor: gains');
  assert(K.latencyText(25).startsWith('nghe lại trễ ~25') && K.latencyText(180).includes('Bluetooth') && K.latencyText(0) === '', 'monitor: latency text');
  const mixer = String(K.Mixer({ monitor: true }, true));
  assert(mixer.includes('data-mix="monitor" checked') && mixer.includes('data-mix="voice"') && mixer.includes('data-mix="echo"')
    && mixer.includes('data-sing="test"') && mixer.includes('data-mix="music"'), 'monitor: mixer');
  const noMic = String(K.Mixer({}, false));
  assert(!noMic.includes('data-mix="voice"') && !noMic.includes('data-sing="test"') && noMic.includes('data-mix="music"'), 'monitor: no mic → music only');
  assert(String(K.SingPage({ id, title: 'x', has_beat: true }, { mic: true })).includes('Nghe giọng mình'), 'monitor: on the sing page');
  // lyrics on the video
  const Ly = await import(`${root}/ui/js/components/beat/Lyrics.js`);
  const lines = [{ start: 10, end: 12, text: 'Mưa lại rơi', words: [{ w: 'Mưa', start: 10, end: 10.5 }, { w: 'lại', start: 10.5, end: 11 }, { w: 'rơi', start: 11, end: 12 }] },
    { start: 13, end: 15, text: 'Rơi vào nơi' }, { start: 30, end: 32, text: 'Câu sau' }];
  const at = (t) => JSON.stringify(Ly.lyricAt(lines, t));
  assert(at(5) === '{"cur":-1,"next":-1}' && at(8) === '{"cur":-1,"next":0}' && at(10.7) === '{"cur":0,"next":1}'
    && at(12.4) === '{"cur":0,"next":1}' && at(14) === '{"cur":1,"next":2}' && at(20) === '{"cur":-1,"next":-1}' && at(28) === '{"cur":-1,"next":2}', 'lyrics: line at time');
  assert(Ly.wordFill(lines[0].words[1], 10.75) === 0.5 && Ly.wordFill(lines[0].words[1], 9) === 0 && Ly.wordFill(lines[0].words[1], 11) === 1, 'lyrics: word fill');
  const lv = String(Ly.LineView(lines[0]));
  assert((lv.match(/data-k=/g) || []).length === 3 && lv.includes('background-clip:text') && String(Ly.LineView(lines[1])).includes('Rơi vào nơi'), 'lyrics: line view');
  const bar = String(Ly.LyricsBar({ source: 'youtube', note: 'phụ đề của người đăng', lines }, { youtube: true, offset: 0.4, lrcUrl: '/x.lrc' }));
  assert(bar.includes('3 câu') && bar.includes('Lấy lại từ YouTube') && bar.includes('data-lyr="offset"') && bar.includes('+0.4s') && bar.includes('/x.lrc'), 'lyrics: bar');
  const none = String(Ly.LyricsBar(null, { youtube: false }));
  assert(none.includes('canh lời bằng tay') && !none.includes('data-lyr="fetch"') && !none.includes('data-lyr="offset"'), 'lyrics: bar, no lyrics, upload');
  assert(JSON.stringify(Ly.plainLines('[00:01.00]Một\n\nChorus:\n[Rap]\n  Hai ba  \n')) === '["Một","Hai ba"]', 'lyrics: plain lines');
  assert(Ly.toLrc([{ text: 'Một', t: 61.5 }, { text: 'Hai', t: null }]) === '[01:01.50]Một', 'lyrics: tap → lrc');
  assert(String(Ly.TapRows([{ text: 'Một', t: 1 }, { text: 'Hai', t: null }], 1)).includes('ring-1'), 'lyrics: tap rows');
  const stage = String(K.SingPage({ id, title: 'x', has_beat: true, has_karaoke: true, source: { kind: 'youtube' } }));
  assert(stage.includes('data-part="stage"') && stage.includes('data-part="lyrics"') && stage.includes('controlslist="nofullscreen"')
    && stage.includes('data-sing="fullscreen"') && stage.includes('data-part="lyrics-bar"') && !stage.includes('Lấy video gốc'), 'lyrics: video stage');
  const novid = String(K.SingPage({ id, title: 'x', has_beat: true, has_karaoke: false, source: { kind: 'youtube' } }));
  assert(novid.includes('data-task-kind="beat_fetch"') && novid.includes('Lấy video gốc') && novid.includes('aspect-video'), 'lyrics: youtube without video → get it');
  assert(!String(K.SingPage({ id, title: 'x', has_beat: true, source: { kind: 'upload' } })).includes('Lấy video gốc'), 'lyrics: upload, black screen');
  assert(A.beatLyricsUrl('a/b') === '/api/beat/a%2Fb/lyrics.lrc', 'lyrics url');
  // scoring modal, singer, history
  const SM = await import(`${root}/ui/js/components/beat/ScoreModal.js`);
  assert(SM.grade(95).label.startsWith('Xuất sắc') && SM.grade(70).label.startsWith('Khá') && SM.grade(10).label.startsWith('Luyện'), 'score: grade');
  assert(SM.countAt(87, 0) === 0 && SM.countAt(87, 5000) === 87 && SM.countAt(87, 800) > 43 && SM.countAt(87, 800) < 87, 'score: count up ends on the score');
  const sv = String(SM.ScoreView({ n: 2, singer: 'Lan', score: { total: 87, pitch: 90, rhythm: 80, completeness: 95, pitched: true, comment: 'Hát đúng tông' } }));
  assert(sv.includes('data-to="87"') && sv.includes('/100') && sv.includes('Lan') && sv.includes('data-bar="90"') && sv.includes('Rất hay'), 'score: view');
  assert(String(SM.ScoreView({ n: 1, score: { total: 50, pitch: null, pitched: false, rhythm: 50, completeness: 50 } })).includes('data-bar="0"'), 'score: rap, no pitch bar');
  assert(String(SM.Waiting('Lan', 3)).includes('animate-spin') && String(SM.Failed(7)).includes('data-task-open="7"'), 'score: waiting / failed');
  assert(K.loadSinger({ getItem: () => 'Mạnh' }) === 'Mạnh' && K.loadSinger({ getItem() { throw new Error('x'); } }) === '', 'singer: remembered');
  assert(String(K.SingerBox('Lan')).includes('value="Lan"') && String(K.SingPage({ id, title: 'x', has_beat: true }, { mic: true, singer: 'Hoa' })).includes('value="Hoa"')
    && String(K.SingPage({ id, title: 'x', has_beat: true }, { mic: false, singer: 'Hoa' })).includes('value="Hoa"'), 'singer: box on the page (mic + upload)');
  assert(String(K.TakeCard({ ...scored, singer: 'Lan' }, id)).includes('🎤 Lan') && String(K.TakeCard(scored, id)).includes('🎤 Khách')
    && String(K.TakeCard(scored, id)).includes('data-take="rename"'), 'singer: on each take');
  const H = await import(`${root}/ui/js/components/beat/History.js`);
  const now = new Date(2026, 11, 1, 23, 30);
  assert(H.dayStr(now) === '2026-12-01' && JSON.stringify(H.preset('7d', now)) === '{"day_from":"2026-11-25","day_to":"2026-12-01"}'
    && H.preset('today', now).day_from === '2026-12-01' && H.preset('all', now).day_from === '', 'history: local days, presets');
  assert(H.whichPreset(H.preset('30d', now), now) === '30d' && H.whichPreset({ day_from: '2026-01-01', day_to: '' }, now) === '', 'history: which preset');
  const hd = { rows: [{ id, n: 2, title: 'Mưa Đá', singer: 'Lan', created_at: '2026-12-01T20:05:00', start_s: 0, duration_s: 60, has_mix: true, total: 85, pitch: 90, rhythm: 80, completeness: 85 },
    { id, n: 1, title: 'Mưa Đá', singer: 'Khách', created_at: '2026-11-30T09:00:00', start_s: 0, duration_s: 30, total: null }],
    singers: [{ singer: 'Lan', takes: 1, scored: 1, avg: 85, best: 85, last_at: '2026-12-01T20:05:00' }, { singer: 'Khách', takes: 1, scored: 0, avg: null, best: null, last_at: '2026-11-30T09:00:00' }],
    names: ['Khách', 'Lan'] };
  const hv = String(H.HistoryView(hd, { day_from: '', day_to: '', singer: 'Lan' }));
  assert(hv.includes('01/12/2026 20:05') && hv.includes('85.0') && hv.includes('🏆') && hv.includes('<option value="Lan" selected>')
    && hv.includes('điểm TB chung <b>85.0</b>') && hv.includes(`href="#/beat/${id}/sing"`) && hv.includes('/takes/2/mix') && hv.includes('data-hist-preset="all"'), 'history: view');
  assert(String(H.HistoryTable([])).includes('Không có lần hát') && String(H.StatsTable([])) === '', 'history: empty');
}
{
  const A = await import(`${root}/ui/js/api.js`);
  assert(!A.isRemote('127.0.0.1') && !A.isRemote('localhost') && A.isRemote('studio-ui.vercel.app') && A.isRemote('abc-8080.asse.devtunnels.ms'), 'remote host');
}
{ // ---- Làm hoạt hình 2D (A6 · A7)
  assert(findRoute('/anim/job/0031').id === 'anim', 'anim: route');
  const AV = await import(`${root}/ui/js/views/AnimView.js`);
  assert(String(AV.TabBar('nhan-vat')).includes('href="#/anim?tab=phong"') && AV.TABS.length === 3, 'anim: tabs');
  const C = await import(`${root}/ui/js/components/anim/Characters.js`);
  const P = await import(`${root}/ui/js/components/anim/Production.js`);
  const E = await import(`${root}/ui/js/components/anim/Episode.js`);
  const puppets = [{ id: 'niblet', name: 'Niblet', status: 'approved', voice: 'Trúc Ly', preview_v: 5, compare_v: 0 },
    { id: 'frost', name: 'Frost', status: 'draft', voice: null, preview_v: 7, compare_v: 7, species: 'tuần lộc <con>' }];
  const ov = { puppets, voices: [{ id: 'Trúc Ly', label: 'Trúc Ly' }], sheets: [{ name: 'goc25.jpg', puppet: 'frost', busy: false }, { name: 'goc8.jpg', puppet: null, busy: true }],
    prompt_dir: '/mnt/c/PROMPT', engine: 'chat', backgrounds: ['park', 'room'], jobs: [{ id: '0031', topic: 'Hamster', cast: ['niblet', 'biscuit'], aspect: '9:16',
      done: 5, total: 9, next: { stage: 'proposal', status: 'awaiting_human', by: 'agent' }, state: null, final: true, episode: null }], series: [] };
  const ct = String(C.CharactersTab(ov));
  assert(ct.includes('NHÁP') && ct.includes('data-anim="approve"') && ct.includes('tuần lộc &lt;con&gt;') && ct.includes('/api/anim/puppet/frost/image/preview?v=7')
    && ct.includes('So với bảng gốc') && ct.includes('đang vẽ') && ct.includes('✓ frost') && ct.includes('data-anim="draw"') && !ct.includes('data-task-kind'), 'anim: characters (chat engine)');
  assert(String(C.CharactersTab({ ...ov, engine: 'claude' })).includes('data-task-kind="anim_character"'), 'anim: characters (claude → task)');
  const pt = String(P.ProductionTab(ov, [{ id: 'hoat-hinh', name: 'Hoạt hình' }]));
  assert(pt.includes('value="niblet"') && /value="frost" disabled/.test(pt) && pt.includes('href="#/anim/job/0031"') && pt.includes('chờ duyệt: proposal')
    && pt.includes('<option value="hoat-hinh" selected>') && pt.includes('🎬 có video'), 'anim: production');
  assert(pt.includes('data-episodes class="space-y-1 hidden"') && pt.includes('/api/anim/puppet/niblet/image/avatar') === false, 'anim: episodes hidden for 1 video');
  const pa = String(P.CastPicker([{ ...puppets[0], avatar_v: 9 }, puppets[1]]));
  assert(pa.includes('/api/anim/puppet/niblet/image/avatar?v=9') && /value="frost" disabled/.test(pa) && pa.includes('nháp'), 'anim: cast picker with pictures');
  const vc = String(C.CharactersTab({ ...ov, samples: { 'Trúc Ly': { name: 'vieneu-Trúc_Ly.wav', mtime: 1 } } }));
  assert(vc.includes('data-anim="listen"') && vc.includes('data-lucide="play"') && vc.includes('data-lucide="mic"'), 'anim: listen to a voice (played / to read)');
  const dv = String(C.CharactersTab({ ...ov, voices: [{ id: 'Trúc Ly', label: 'Trúc Ly' }, { id: 'Mai Anh', label: 'Mai Anh' }] },
    { voice: { niblet: 'Mai Anh' }, note: { 'goc8.jpg': 'mắt <to>' } }));
  assert(/value="Mai Anh"[^>]*selected/.test(dv) && !/value="Trúc Ly"[^>]*selected/.test(dv) && dv.includes('Giọng mới chưa lưu')
    && dv.includes('value="mắt &lt;to&gt;"'), 'anim: an unsaved voice / note survives the refresh');
  assert(/value="Trúc Ly"[^>]*selected/.test(ct) && !ct.includes('Giọng mới chưa lưu'), 'anim: saved voice shown when nothing picked');
  const lp = String(C.CharactersTab(ov, { listen: { pid: 'niblet', state: 'playing' } }));
  assert(lp.includes('Tạm dừng') && lp.includes('data-lucide="pause"') && (lp.match(/Nghe thử/g) || []).length >= 1, 'anim: the voice being heard can be paused');
  assert(String(C.ListenLabel('paused', true)).includes('Nghe tiếp') && String(C.ListenLabel(null, false)).includes('data-lucide="mic"')
    && String(C.ListenLabel(null, true)).includes('Nghe thử'), 'anim: listen button states');
  const TL = await import(`${root}/ui/js/components/TaskLog.js`);
  const qn = String(TL.QueuedNote({ gpu: true, waiting: { text: 'job #0031 đang chạy bước script — model chạy trên máy (Ollama)', job: '0031' } }));
  assert(qn.includes('chờ GPU: job #0031') && qn.includes('href="#/videos/0031"') && String(TL.QueuedNote({ gpu: true })).includes('chờ GPU rảnh')
    && !String(TL.QueuedNote({ gpu: false })).includes('GPU'), 'tasks: a queued task says what holds the GPU');
  const AP = await import(`${root}/ui/js/api.js`);
  assert(AP.detailText([{ loc: ['body', 'text'], msg: 'String should have at least 20 characters' }]) === 'text: String should have at least 20 characters'
    && AP.detailText('lỗi') === 'lỗi' && !AP.detailText({ a: 1 }).includes('[object'), 'api: 422 detail as words');
  assert(String(P.BackgroundsTab(ov)).includes('/api/anim/background/park') && String(P.BackgroundsTab(ov)).includes('Công viên'), 'anim: backgrounds');
  const cast = [{ puppet: 'niblet', name: 'Niblet', voice: 'Trúc Ly', poses: ['rest', 'wave'], expressions: ['happy', 'stuffed'] },
    { puppet: 'biscuit', name: 'Biscuit', voice: 'Thùy Dung', poses: ['rest', 'point'], expressions: ['surprised'] }];
  const ep = { job: '0031', title: 'Ba lô', cast, width: 1080, height: 1920, page: true, page_v: 9, final: false, state: null, tasks: [],
    steps: [{ stage: 'script', status: 'completed' }, { stage: 'render', status: 'awaiting_human' }], scenes: [{ background: 'burrow', label: 'Hang', lines: 2 }],
    lines: [{ id: 'l01', who: 'biscuit', narration: 'Ê <Niblet>!', subtitle_text: 'Ê <Niblet>!', emotion: 'surprised', pose: 'point', action: 'hop', scene: 0, line: 0, voice_s: 2.8, voice_ok: true },
      { id: 'l02', who: 'niblet', narration: 'hai cái túi', subtitle_text: '2 cái túi', emotion: 'stuffed', pose: 'wave', action: null, scene: 0, line: 1, voice_ok: false }] };
  const ev = String(E.EpisodeView(ep));
  assert(ev.includes('/api/anim/jobs/0031/page/index.html?preview=1&amp;v=9') && ev.includes('Ê &lt;Niblet&gt;!') && ev.includes('<option value="stuffed" selected>má phồng')
    && ev.includes('value="2 cái túi"') && ev.includes('Duyệt Render') && ev.includes('Đọc giọng (1 câu)') && /data-task-kind="anim_render"[^>]*disabled/.test(ev)
    && ev.includes('<option value="hop" selected>nhảy'), 'anim: episode editor');
  assert(String(E.EpisodeView({ ...ep, state: 'running' })).includes('sửa câu được sau khi xong'), 'anim: busy episode');
  assert(String(E.EpisodeView({ ...ep, page: false })).includes('Chưa có trang dựng'), 'anim: no page yet');
}
console.log('UI unit OK');

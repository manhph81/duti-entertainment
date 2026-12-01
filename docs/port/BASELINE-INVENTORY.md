# Baseline inventory — AI-film-studio → Duti Entertainment

Sinh tự động bằng `make inventory` (`tools/parity/inventory.py`) từ commit nguồn `038b4f4` — xem [BASELINE.md](BASELINE.md). Mỗi dòng là 1 hạng mục phải có tương đương ở đích; cột *Đích* điền khi port, cột *Parity* ✅ khi test parity tương ứng xanh. ID không đổi khi chạy lại.

| Nhóm | Số hạng mục |
|---|---|
| EP | 117 |
| TK | 28 |
| LN | 16 |
| UI | 18 |
| CLI | 62 |
| SC | 18 |
| SK | 21 |
| CF | 15 |
| ENV | 31 |
| DOC | 28 |
| T | 50 |

Tổng: **404** hạng mục.

## 1. HTTP endpoints (gateway/*.py)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| EP-001 | `GET /api/session` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-002 | `GET /api/status` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-003 | `GET /api/jobs` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-004 | `GET /api/jobs/{job_id}` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-005 | `GET /api/jobs/{job_id}/file/{path:path}` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-006 | `POST /api/jobs` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-007 | `PUT /api/jobs/{job_id}/auto` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-008 | `POST /api/jobs/{job_id}/action` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-009 | `PUT /api/jobs/{job_id}/character` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-010 | `PUT /api/jobs/{job_id}/channel` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-011 | `DELETE /api/jobs/{job_id}` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-012 | `GET /api/characters` — `gateway/api.py` (router `r`) | `services/bff/routes/characters.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-013 | `GET /api/channels` — `gateway/api.py` (router `r`) | `services/bff/routes/channels.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-014 | `POST /api/channels` — `gateway/api.py` (router `r`) | `services/bff/routes/channels.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-015 | `PUT /api/channels/{cid}` — `gateway/api.py` (router `r`) | `services/bff/routes/channels.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-016 | `PUT /api/channels/{cid}/default` — `gateway/api.py` (router `r`) | `services/bff/routes/channels.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-017 | `GET /api/channels/{cid}/learnings` — `gateway/api.py` (router `r`) | `services/bff/routes/channels.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-018 | `GET /api/channels/{cid}/preview` — `gateway/api.py` (router `r`) | `services/bff/routes/channels.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-019 | `POST /api/characters` — `gateway/api.py` (router `r`) | `services/bff/routes/characters.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-020 | `PUT /api/characters/{cid}` — `gateway/api.py` (router `r`) | `services/bff/routes/characters.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-021 | `PUT /api/characters/{cid}/upload` — `gateway/api.py` (router `r`) | `services/bff/routes/characters.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-022 | `DELETE /api/characters/{cid}/file/{path:path}` — `gateway/api.py` (router `r`) | `services/bff/routes/characters.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-023 | `GET /api/characters/{cid}/file/{path:path}` — `gateway/api.py` (router `r`) | `services/bff/routes/characters.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-024 | `GET /api/music` — `gateway/api.py` (router `r`) | `services/bff/routes/music.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-025 | `PUT /api/music/upload` — `gateway/api.py` (router `r`) | `services/bff/routes/music.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-026 | `PUT /api/outline/extract` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-027 | `PUT /api/music/{name}/note` — `gateway/api.py` (router `r`) | `services/bff/routes/music.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-028 | `DELETE /api/music/{name}` — `gateway/api.py` (router `r`) | `services/bff/routes/music.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-029 | `GET /api/music/suggest` — `gateway/api.py` (router `r`) | `services/bff/routes/music.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-030 | `GET /api/beat` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-031 | `PUT /api/beat/upload` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-032 | `POST /api/beat/youtube` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-033 | `GET /api/beat/{bid}/file/{which}` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-034 | `POST /api/beat/{bid}/library` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-035 | `DELETE /api/beat/{bid}` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-036 | `GET /api/beat-history` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-037 | `PUT /api/beat/{bid}/takes/{n}/singer` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-038 | `GET /api/beat/{bid}/takes` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-039 | `PUT /api/beat/{bid}/takes` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-040 | `PUT /api/beat/{bid}/karaoke` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-041 | `GET /api/beat/{bid}/lyrics` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-042 | `PUT /api/beat/{bid}/lyrics` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-043 | `GET /api/beat/{bid}/lyrics.lrc` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-044 | `GET /api/beat/{bid}/takes/{n}/{which}` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-045 | `DELETE /api/beat/{bid}/takes/{n}` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-046 | `GET /api/music/file/{name}` — `gateway/api.py` (router `r`) | `services/bff/routes/music.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-047 | `POST /api/ollama/unload` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: ai.local] | ✅ |
| EP-048 | `GET /api/engines` — `gateway/api.py` (router `r`) | `services/bff/routes/engines.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-049 | `PUT /api/config/creative` — `gateway/api.py` (router `r`) | `services/bff/routes/engines.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-050 | `PUT /api/jobs/{job_id}/engine` — `gateway/api.py` (router `r`) | `services/bff/routes/engines.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-051 | `GET /api/jobs/{job_id}/steps/{stage}/impact` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-052 | `PUT /api/jobs/{job_id}/steps/{stage}` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-053 | `GET /api/jobs/{job_id}/steps/{stage}/versions` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-054 | `POST /api/jobs/{job_id}/steps/{stage}/versions/{vid}/restore` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-055 | `POST /api/jobs/{job_id}/draft` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-056 | `POST /api/jobs/{job_id}/publish` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-057 | `POST /api/jobs/{job_id}/discard` — `gateway/api.py` (router `r`) | `services/bff/routes/jobs.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-058 | `POST /api/lab/try` — `gateway/api.py` (router `r`) | `services/bff/routes/engines.py` · golden G0.3 (P-2) · [cap: ai.local] | ✅ |
| EP-059 | `GET /api/voices` — `gateway/api.py` (router `r`) | `services/bff/routes/voices.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-060 | `GET /api/voices/sample/{name}` — `gateway/api.py` (router `r`) | `services/bff/routes/voices.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-061 | `PUT /api/config/tts` — `gateway/api.py` (router `r`) | `services/bff/routes/voices.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-062 | `GET /api/series` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-063 | `POST /api/series` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-064 | `GET /api/series/{sid}/plan/prompt` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-065 | `POST /api/series/{sid}/plan/answer` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-066 | `GET /api/series/{sid}` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-067 | `GET /api/series/{sid}/publish` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-068 | `PUT /api/series/{sid}/publish` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-069 | `POST /api/series/{sid}/publish/{action}` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-070 | `GET /api/series/{sid}/captions` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-071 | `PUT /api/series/{sid}/plan` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-072 | `POST /api/series/{sid}/action` — `gateway/api.py` (router `r`) | `services/bff/routes/series.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-073 | `GET /api/public-url` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-074 | `PUT /api/public-url` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: ops.machine] | ✅ |
| EP-075 | `GET /api/orphans` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: ops.machine] | ✅ |
| EP-076 | `POST /api/orphans/{pid}/stop` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: ops.machine] | ✅ |
| EP-077 | `GET /api/tasks` — `gateway/api.py` (router `r`) | `services/bff/routes/ui_tasks.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-078 | `POST /api/tasks` — `gateway/api.py` (router `r`) | `services/bff/routes/ui_tasks.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-079 | `GET /api/tasks/{tid}` — `gateway/api.py` (router `r`) | `services/bff/routes/ui_tasks.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-080 | `POST /api/tasks/{tid}/cancel` — `gateway/api.py` (router `r`) | `services/bff/routes/ui_tasks.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-081 | `GET /api/publish/accounts` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-082 | `GET /api/publish/guide` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-083 | `GET /api/publish/guide/site.zip` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-084 | `GET /api/publish/guide/file/{name}` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-085 | `POST /api/publish/connect/{platform}` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-086 | `POST /api/publish/disconnect/{platform}` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-087 | `GET /api/publish/youtube/playlists` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-088 | `PUT /api/jobs/{job_id}/music-licence` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-089 | `POST /api/jobs/{job_id}/post/check` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-090 | `POST /api/jobs/{job_id}/post/{post_id}/cancel` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-091 | `POST /api/jobs/{job_id}/post/{post_id}/reschedule` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-092 | `POST /api/jobs/{job_id}/post/refresh` — `gateway/api.py` (router `r`) | `services/bff/routes/publish.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-093 | `GET /api/config` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-094 | `GET /api/events` — `gateway/api.py` (router `r`) | `services/bff/routes/system.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-095 | `GET /api/publish/oauth/facebook/callback` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-096 | `GET /publish/oauth/tiktok/callback` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-097 | `GET /` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-098 | `GET /remote/login` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-099 | `POST /remote/login` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-100 | `POST /remote/logout` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-101 | `GET /favicon.ico` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-102 | `GET /ui` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-103 | `GET /ui/{path:path}` — `gateway/api.py` (router `r`) | `services/bff/api.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-104 | `GET /healthz` — `gateway/app.py` (router `app`) | `services/edge/app.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-105 | `POST /line/webhook` — `gateway/app.py` (router `app`) | `services/edge/app.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-106 | `GET /media/{job}/{path:path}` — `gateway/app.py` (router `app`) | `services/edge/app.py` · golden G0.3 (P-2) · [cap: core.studio] | ✅ |
| EP-107 | `POST /api/beat/{bid}/version` — `gateway/api.py` (router `r`) | `services/bff/routes/beat.py` → `ports.beat().beat_choose_version` · `tests/bff/test_api.py::test_beat_versions_files_and_choose` (PLAN Δ1.3) · [cap: core.studio] | ✅ |
| EP-108 | `GET /api/anim` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `get_anim` → `api.anim_overview` → `ports.media().puppet_list / puppet_load / puppet_dir / puppet_sheets`, `ports.creative().series_list_all` · `tests/bff/test_api.py::test_anim_tab_overview_sheets_puppets_and_new_cartoon_job` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-109 | `GET /api/anim/sheet/{name}` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `get_anim_sheet` → `api.anim_sheet` (tên file trong thư mục PROMPT, `libs/contracts/animation.prompt_dir`) · `tests/bff/test_api.py::test_anim_tab_overview_sheets_puppets_and_new_cartoon_job` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-110 | `GET /api/anim/sheet/{name}/prompt` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `get_anim_sheet_prompt` → `ports.media().puppet_make_prompt` · `tests/bff/test_api.py::test_anim_tab_overview_sheets_puppets_and_new_cartoon_job` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-111 | `POST /api/anim/sheet/{name}/answer` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `post_anim_sheet_answer` → `ports.media().puppet_make_apply` · `tests/bff/test_api.py::test_anim_tab_overview_sheets_puppets_and_new_cartoon_job` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-112 | `GET /api/anim/puppet/{pid}/image/{which}` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `get_anim_puppet_image` → `ports.media().puppet_dir` · `tests/bff/test_api.py::test_anim_tab_overview_sheets_puppets_and_new_cartoon_job` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-113 | `PUT /api/anim/puppet/{pid}` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `put_anim_puppet` → `ports.media().puppet_make_approve` / `puppet_set_voice` · `tests/bff/test_api.py::test_anim_tab_overview_sheets_puppets_and_new_cartoon_job` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-114 | `GET /api/anim/background/{bg}` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `get_anim_background` → `libs/contracts/animation.BACKGROUNDS` · `tests/bff/test_api.py::test_anim_tab_overview_sheets_puppets_and_new_cartoon_job` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-115 | `GET /api/anim/jobs/{job_id}` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `get_anim_job` → `ports.media().anim_episode` · `tests/bff/test_api.py::test_anim_episode_editor_lines_page_and_resets` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-116 | `PUT /api/anim/jobs/{job_id}/lines` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `put_anim_lines` → `ports.media().anim_save_lines` · `tests/bff/test_api.py::test_anim_episode_editor_lines_page_and_resets` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |
| EP-117 | `GET /api/anim/jobs/{job_id}/page/{path:path}` — `gateway/api.py` (router `r`) | `services/bff/routes/anim.py` `get_anim_page` → `ArtifactStore.local_path(job, "build/anim")` + CSP `api.ANIM_PAGE_CSP` · `tests/bff/test_api.py::test_anim_episode_editor_lines_page_and_resets` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: core.studio] | ✅ |

## 2. Loại tác vụ nền (gateway/tasks.py `@kind`)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| TK-001 | `check` — Chạy test + kiểm tra schema (make check) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: ops.machine] | ✅ |
| TK-002 | `doctor` — Kiểm tra môi trường (make doctor) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: ops.machine] | ✅ |
| TK-003 | `wsl_check` — Kiểm tra máy (wsl_check.sh, có smoke render) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: ops.machine] | ✅ |
| TK-004 | `assets` — Tạo giọng · ảnh · nhạc (assets.sh) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-005 | `render` — Dựng + render video (render.sh) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.cpu] | ✅ |
| TK-006 | `publish` — Đăng video lên YouTube / Facebook / TikTok (publish.sh) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: core.studio] | ✅ |
| TK-007 | `publish_due` — Đăng bài TikTok đã hẹn giờ (publish.sh post-due) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: core.studio] | ✅ |
| TK-008 | `series_publish` — Series tự đăng: lên lịch 1 tập (publish.sh series-post) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: core.studio] | ✅ |
| TK-009 | `stage_run` — Chạy bước sáng tạo bằng model local (stage.sh run) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: ai.local] | ✅ |
| TK-010 | `series_plan` — Lập kế hoạch series (research chung + danh sách tập) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: core.studio] | ✅ |
| TK-011 | `music_use` — Dùng bài nhạc trong thư viện cho job (cắt nhạc) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.cpu] | ✅ |
| TK-012 | `tts_voices` — Liệt kê giọng đọc (tts_test.sh --list-voices) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-013 | `tts_try` — Đọc thử một giọng (tts_test.sh) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-014 | `game_voice` — Giọng đọc AI cho game Duti Paint (game_voice.sh) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-015 | `beat_install` — Cài công cụ tách beat (beat.sh install) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-016 | `beat_fetch` — Lấy nhạc từ link YouTube (beat.sh fetch) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-017 | `beat_lyrics` — Lấy lời karaoke từ phụ đề YouTube (beat.sh lyrics) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-018 | `beat_score` — Chấm điểm 1 lần hát karaoke (beat.sh score) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-019 | `beat_split` — Tách beat (beat.sh split) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-020 | `char_preview` — Ảnh mẫu nhân vật (character_preview.sh) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-021 | `char_dataset` — Tạo dataset nhân vật (character_lora.sh dataset) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-022 | `char_prepare` — Chuẩn bị train LoRA (character_lora.sh prepare) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-023 | `char_check` — Kiểm tra cấu hình train (character_lora.sh check) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-024 | `char_train` — Train LoRA nhân vật (character_lora.sh train) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-025 | `char_export` — Lấy LoRA từ checkpoint (character_lora.sh export) | `services/orchestrator/tasks.py` · golden G0.3: argv / lý do từ chối · [cap: media.local_models] | ✅ |
| TK-026 | `anim_character` — Vẽ nhân vật rối từ bảng thiết kế (anim.sh character) | `services/orchestrator/tasks.py` · `tests/media/test_puppet_make.py::test_task_takes_only_a_file_name_in_the_prompt_folder` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b); engine `claude` cần thêm `ai.claude_cli` (kiểm trong tác vụ + `puppet_make.run_claude`, ADR-0011) · [cap: media.cpu] | ✅ |
| TK-027 | `anim_voices` — Giọng từng nhân vật cho tập hoạt hình (anim.sh voices) | `services/orchestrator/tasks.py` · `tests/media/test_anim_job.py::test_tasks_only_for_cartoon_jobs` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: media.local_models] | ✅ |
| TK-028 | `anim_render` — Dựng + render tập hoạt hình (anim.sh job-render) | `services/orchestrator/tasks.py` · `tests/media/test_anim_job.py::test_tasks_only_for_cartoon_jobs` (PLAN Δ1.5 (4); golden G0.3 ghi ở Δ1.6b) · [cap: media.cpu] | ✅ |

## 3. Lệnh LINE (gateway/commands.py)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| LN-001 | `video <chủ đề> \| <đối tượng> \| <giây>` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-002 | `series <chủ đề> \| <số tập> \| <đối tượng> \| <giây>` · `series` (danh sách) | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-003 | `status [#id]` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-004 | `resume #id` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-005 | `tạm dừng / pause #id` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-006 | `cancel / hủy #id` (+ xác nhận) | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-007 | `duyệt / ok / approve #id` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-008 | `sửa / góp ý #id <góp ý>` (ảnh: `s03,s07`) | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-009 | `nhạc #id` · `nhạc #id ai` · `nhạc #id <n> <từ> <dài>` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-010 | `giữ nhạc cũ #id` / `hủy đổi nhạc #id` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-011 | `cách sửa #id` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-012 | `quota` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-013 | `help` / trợ giúp | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-014 | tin nhắn không rõ → help | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-015 | postback `pick` · `approve` · `revise` · `redo` · `cancel` · `music` · `series` · `fix` | `services/notify/commands.py` · golden G0.3: tin trả lời | ✅ |
| LN-016 | nhận file nhạc/audio gửi qua LINE → `library/music` | `services/edge/app.py` (`_receive_music`) · golden G0.3: tin trả lời | ✅ |

## 4. Route web UI (ui/js/routes.js)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| UI-001 | `#/dashboard` — Bảng điều khiển | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-002 | `#/create` — Tạo video | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-003 | `#/series` — Series | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-004 | `#/characters` — Nhân vật | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-005 | `#/channels` — Kênh | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-006 | `#/beat` — Tách beat | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-007 | `#/game` — Duti Paint (game) | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-008 | `#/videos` — Video của tôi | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-009 | `#/queue` — Hàng đợi & lịch sử | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-010 | `#/voices` — Kho giọng | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-011 | `#/music` — Thư viện nhạc | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-012 | `#/system` — Trạng thái & cấu hình | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-013 | `#/publish-setup` — Hướng dẫn tạo app đăng bài | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-014 | `#/beat/<id>/sing` — trang hát karaoke | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-015 | `#/jobs/<id>` drawer job (PipelineSteps, ArtifactTabs, ApprovalPanel, StepPanel, ReleaseBar…) | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-016 | `ui/duti_pain.html` — game Duti Paint (iframe sandbox, CSP) | `ui/js/routes.js` · ui cũ giống nguồn + API golden G0.3 (tới P-8) · [cap: core.studio] | ✅ |
| UI-017 | `/remote/login` — đăng nhập từ xa | `services/bff/remote.py` (trang đăng nhập) · golden G0.3 · [cap: core.studio] | ✅ |
| UI-018 | `#/anim` — Làm hoạt hình 2D | `ui/js/routes.js` · ui cũ giống nguồn (`AnimView` + `components/anim/*`, chép ở Δ1.2) + test `tests/ui/unit.mjs` (anim) · API: `tests/bff/test_api.py` (golden G0.3 ghi ở Δ1.6b) (tới P-8) · [cap: core.studio] | ✅ |

## 5. Lệnh CLI / script

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| CLI-001 | `Makefile` | `Makefile` · [cap: ops.machine] | ✅ |
| CLI-002 | `run.sh` | `run.sh` · [cap: ops.machine] | ✅ |
| CLI-003 | `scripts/assets.sh` | `scripts/assets.sh` · [cap: media.local_models] | ✅ |
| CLI-004 | `scripts/beat.sh` | `scripts/beat.sh` · [cap: media.local_models] | ✅ |
| CLI-005 | `scripts/beat_trial.sh` | `scripts/beat_trial.sh` · [cap: media.local_models] | ✅ |
| CLI-006 | `scripts/character_lora.sh` | `scripts/character_lora.sh` · [cap: media.local_models] | ✅ |
| CLI-007 | `scripts/character_preview.sh` | `scripts/character_preview.sh` · [cap: media.local_models] | ✅ |
| CLI-008 | `scripts/dev.sh` | `scripts/dev.sh` · [cap: ops.machine] | ✅ |
| CLI-009 | `scripts/game_deploy.sh` | `scripts/game_deploy.sh` · [cap: core.studio] | ✅ |
| CLI-010 | `scripts/game_voice.sh` | `scripts/game_voice.sh` · [cap: media.local_models] | ✅ |
| CLI-011 | `scripts/job.sh` | `scripts/job.sh` · [cap: core.studio] | ✅ |
| CLI-012 | `scripts/lib/beat_trial.py` | `scripts/lib/beat_trial.py` · [cap: media.local_models] | ✅ |
| CLI-013 | `scripts/lib/env.sh` | `scripts/lib/env.sh` · [cap: core.studio] | ✅ |
| CLI-014 | `scripts/lib/paths.sh` | `scripts/lib/paths.sh` · [cap: core.studio] | ✅ |
| CLI-015 | `scripts/music_cut.sh` | `scripts/music_cut.sh` · [cap: media.cpu] | ✅ |
| CLI-016 | `scripts/music_suggest.sh` | `scripts/music_suggest.sh` · [cap: core.studio] | ✅ |
| CLI-017 | `scripts/new_job.sh` | `scripts/new_job.sh` · [cap: core.studio] | ✅ |
| CLI-018 | `scripts/publish.sh` | `scripts/publish.sh` · [cap: core.studio] | ✅ |
| CLI-019 | `scripts/render.sh` | `scripts/render.sh` · [cap: media.cpu] | ✅ |
| CLI-020 | `scripts/stage.sh` | `scripts/stage.sh` · [cap: ai.local] | ✅ |
| CLI-021 | `scripts/tts_ab.py` | `scripts/tts_ab.py` · [cap: media.local_models] | ✅ |
| CLI-022 | `scripts/tts_test.sh` | `scripts/tts_test.sh` · [cap: media.local_models] | ✅ |
| CLI-023 | `scripts/ui_deploy.sh` | `scripts/ui_deploy.sh` · [cap: core.studio] | ✅ |
| CLI-024 | `scripts/wsl_check.sh` | `scripts/wsl_check.sh` · [cap: ops.machine] | ✅ |
| CLI-025 | `python -m studio.tools.align` | `python -m services.media.align` + shim `studio.tools.align` · [cap: media.local_models] | ✅ |
| CLI-026 | `python -m studio.tools.align_worker` | `python -m services.media.align_worker` + shim `studio.tools.align_worker` · [cap: media.local_models] | ✅ |
| CLI-027 | `python -m studio.tools.beat` | `python -m services.beat.beat` + shim `studio.tools.beat` · [cap: media.local_models] | ✅ |
| CLI-028 | `python -m studio.tools.beat_fetch` | `python -m services.beat.beat_fetch` + shim `studio.tools.beat_fetch` · [cap: media.local_models] | ✅ |
| CLI-029 | `python -m studio.tools.beat_worker` | `python -m services.beat.beat_worker` + shim `studio.tools.beat_worker` · [cap: media.local_models] | ✅ |
| CLI-030 | `python -m studio.tools.character_dataset` | `python -m services.media.character_dataset` + shim `studio.tools.character_dataset` · [cap: media.local_models] | ✅ |
| CLI-031 | `python -m studio.tools.character_lora` | `python -m services.media.character_lora` + shim `studio.tools.character_lora` · [cap: media.local_models] | ✅ |
| CLI-032 | `python -m studio.tools.compose` | `python -m services.media.compose` + shim `studio.tools.compose` · [cap: media.cpu] | ✅ |
| CLI-033 | `python -m studio.tools.edit` | `python -m services.media.edit` + shim `studio.tools.edit` · [cap: media.cpu] | ✅ |
| CLI-034 | `python -m studio.tools.game_voice` | `python -m services.media.game_voice` + shim `studio.tools.game_voice` · [cap: media.local_models] | ✅ |
| CLI-035 | `python -m studio.tools.hookscore` | `python -m services.qa.hookscore` + shim `studio.tools.hookscore` · [cap: core.studio] | ✅ |
| CLI-036 | `python -m studio.tools.images` | `python -m services.media.images` + shim `studio.tools.images` · [cap: media.local_models] | ✅ |
| CLI-037 | `python -m studio.tools.job` | `python -m services.orchestrator.job` + shim `studio.tools.job` · [cap: core.studio] | ✅ |
| CLI-038 | `python -m studio.tools.karaoke_pitch` | `python -m services.beat.karaoke_pitch` + shim `studio.tools.karaoke_pitch` · [cap: media.local_models] | ✅ |
| CLI-039 | `python -m studio.tools.manifest` | `python -m services.media.manifest` + shim `studio.tools.manifest` · [cap: media.cpu] | ✅ |
| CLI-040 | `python -m studio.tools.music` | `python -m services.media.music` + shim `studio.tools.music` · [cap: media.local_models] | ✅ |
| CLI-041 | `python -m studio.tools.music_cut` | `python -m services.media.music_cut` + shim `studio.tools.music_cut` · [cap: media.cpu] | ✅ |
| CLI-042 | `python -m studio.tools.music_suggest` | `python -m services.catalog.music_suggest` + shim `studio.tools.music_suggest` · [cap: core.studio] | ✅ |
| CLI-043 | `python -m studio.tools.publish` | `python -m services.publish.publish` + shim `studio.tools.publish` · [cap: core.studio] | ✅ |
| CLI-044 | `python -m studio.tools.qa_script` | `python -m services.qa.qa_script` + shim `studio.tools.qa_script` · [cap: core.studio] | ✅ |
| CLI-045 | `python -m studio.tools.retention` | `python -m services.catalog.retention` + shim `studio.tools.retention` · [cap: core.studio] | ✅ |
| CLI-046 | `python -m studio.tools.sfx` | `python -m services.media.sfx` + shim `studio.tools.sfx` · [cap: media.cpu] | ✅ |
| CLI-047 | `python -m studio.tools.smoke` | `python -m services.media.smoke` + shim `studio.tools.smoke` · [cap: media.cpu] | ✅ |
| CLI-048 | `python -m studio.tools.stock` | `python -m services.media.stock` + shim `studio.tools.stock` · [cap: media.local_models] | ✅ |
| CLI-049 | `python -m studio.tools.tts` | `python -m services.media.tts` + shim `studio.tools.tts` · [cap: media.local_models] | ✅ |
| CLI-050 | `python -m studio.tools.video_qa` | `python -m services.qa.video_qa` + shim `studio.tools.video_qa` · [cap: core.studio] | ✅ |
| CLI-051 | `python -m studio.tools.voice_speed` | `python -m services.media.voice_speed` + shim `studio.tools.voice_speed` · [cap: media.cpu] | ✅ |
| CLI-052 | `python -m gateway.stage_cli` | `python -m services.creative.stage_cli` + shim `gateway.stage_cli` · [cap: ai.local] | ✅ |
| CLI-053 | `python -m gateway.agent_work` | `python -m services.orchestrator.agent_work` + shim `gateway.agent_work` · [cap: core.studio] | ✅ |
| CLI-054 | `python -m studio.channel` | `python -m services.catalog.channel` + shim `studio.channel` · [cap: core.studio] | ✅ |
| CLI-055 | `python -m studio.link_check` | `python -m services.qa.link_check` + shim `studio.link_check` · [cap: core.studio] | ✅ |
| CLI-056 | `python -m studio.schemas` | `python -m libs.contracts.schemas` + shim `studio.schemas` · [cap: core.studio] | ✅ |
| CLI-057 | `python -m studio.platform` | `python -m libs.platform.platform` + shim `studio.platform` · [cap: ops.machine] | ✅ |
| CLI-058 | `scripts/anim.sh` | `scripts/anim.sh` (Δ1.2, tên module ADR-0016) · [cap: media.local_models] | ✅ |
| CLI-059 | `scripts/anim_backgrounds.py` | `scripts/anim_backgrounds.py` (Δ1.2, tên module ADR-0016) · [cap: core.studio] | ✅ |
| CLI-060 | `python -m studio.tools.anim_job` | `python -m services.media.anim_job` + shim `studio.tools.anim_job` · [cap: media.local_models] | ✅ |
| CLI-061 | `python -m studio.tools.puppet_make` | `python -m services.media.puppet_make` + shim `studio.tools.puppet_make` · [cap: media.cpu] | ✅ |
| CLI-062 | `python -m studio.tools.qa_animation` | `python -m services.qa.qa_animation` + shim `studio.tools.qa_animation` · [cap: core.studio] | ✅ |

## 6. JSON schema (hợp đồng artifact)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| SC-001 | `schemas/asset_manifest.schema.json` | `schemas/asset_manifest.schema.json` | ✅ |
| SC-002 | `schemas/beat.schema.json` | `schemas/beat.schema.json` | ✅ |
| SC-003 | `schemas/beat_lyrics.schema.json` | `schemas/beat_lyrics.schema.json` | ✅ |
| SC-004 | `schemas/brief.schema.json` | `schemas/brief.schema.json` | ✅ |
| SC-005 | `schemas/channel.schema.json` | `schemas/channel.schema.json` | ✅ |
| SC-006 | `schemas/checkpoint.schema.json` | `schemas/checkpoint.schema.json` | ✅ |
| SC-007 | `schemas/edit_decisions.schema.json` | `schemas/edit_decisions.schema.json` | ✅ |
| SC-008 | `schemas/karaoke_take.schema.json` | `schemas/karaoke_take.schema.json` | ✅ |
| SC-009 | `schemas/proposal.schema.json` | `schemas/proposal.schema.json` | ✅ |
| SC-010 | `schemas/publish.schema.json` | `schemas/publish.schema.json` | ✅ |
| SC-011 | `schemas/render_report.schema.json` | `schemas/render_report.schema.json` | ✅ |
| SC-012 | `schemas/research_brief.schema.json` | `schemas/research_brief.schema.json` | ✅ |
| SC-013 | `schemas/scene_plan.schema.json` | `schemas/scene_plan.schema.json` | ✅ |
| SC-014 | `schemas/script.schema.json` | `schemas/script.schema.json` | ✅ |
| SC-015 | `schemas/series.schema.json` | `schemas/series.schema.json` | ✅ |
| SC-016 | `schemas/story_bible.schema.json` | `schemas/story_bible.schema.json` | ✅ |
| SC-017 | `schemas/animation.schema.json` | `schemas/animation.schema.json` | ✅ |
| SC-018 | `schemas/puppet.schema.json` | `schemas/puppet.schema.json` | ✅ |

## 7. Skill / manifest (prompt nghiệp vụ)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| SK-001 | `.claude/skills/produce-video/SKILL.md` | `.claude/skills/produce-video/SKILL.md` | ✅ |
| SK-002 | `pipelines/shorts-viral.yaml` | `pipelines/shorts-viral.yaml` | ✅ |
| SK-003 | `skills/directors/assets.md` | `skills/directors/assets.md` | ✅ |
| SK-004 | `skills/directors/compose.md` | `skills/directors/compose.md` | ✅ |
| SK-005 | `skills/directors/edit.md` | `skills/directors/edit.md` | ✅ |
| SK-006 | `skills/directors/intake.md` | `skills/directors/intake.md` | ✅ |
| SK-007 | `skills/directors/package.md` | `skills/directors/package.md` | ✅ |
| SK-008 | `skills/directors/proposal.md` | `skills/directors/proposal.md` | ✅ |
| SK-009 | `skills/directors/research.md` | `skills/directors/research.md` | ✅ |
| SK-010 | `skills/directors/scene_plan.md` | `skills/directors/scene_plan.md` | ✅ |
| SK-011 | `skills/directors/script.md` | `skills/directors/script.md` | ✅ |
| SK-012 | `skills/directors/series_plan.md` | `skills/directors/series_plan.md` | ✅ |
| SK-013 | `skills/directors/series_story.md` | `skills/directors/series_story.md` | ✅ |
| SK-014 | `skills/directors/story_script.md` | `skills/directors/story_script.md` | ✅ |
| SK-015 | `skills/meta/executive-producer.md` | `skills/meta/executive-producer.md` | ✅ |
| SK-016 | `skills/meta/reviewer.md` | `skills/meta/reviewer.md` | ✅ |
| SK-017 | `pipelines/animation.yaml` | `pipelines/animation.yaml` | ✅ |
| SK-018 | `skills/directors/animation_plan.md` | `skills/directors/animation_plan.md` | ✅ |
| SK-019 | `skills/directors/animation_script.md` | `skills/directors/animation_script.md` | ✅ |
| SK-020 | `skills/directors/animation_voices.md` | `skills/directors/animation_voices.md` | ✅ |
| SK-021 | `skills/directors/puppet_make.md` | `skills/directors/puppet_make.md` | ✅ |

## 8. Khoá cấu hình (config/studio.yaml, mục cấp 1)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| CF-001 | `limits.*` | `config/studio.yaml` → `limits.*` | ✅ |
| CF-002 | `video.*` | `config/studio.yaml` → `video.*` | ✅ |
| CF-003 | `tts.*` | `config/studio.yaml` → `tts.*` | ✅ |
| CF-004 | `music.*` | `config/studio.yaml` → `music.*` | ✅ |
| CF-005 | `platforms.*` | `config/studio.yaml` → `platforms.*` | ✅ |
| CF-006 | `sfx.*` | `config/studio.yaml` → `sfx.*` | ✅ |
| CF-007 | `channel.*` | `config/studio.yaml` → `channel.*` | ✅ |
| CF-008 | `align.*` | `config/studio.yaml` → `align.*` | ✅ |
| CF-009 | `learnings.*` | `config/studio.yaml` → `learnings.*` | ✅ |
| CF-010 | `publish.*` | `config/studio.yaml` → `publish.*` | ✅ |
| CF-011 | `jobs.*` | `config/studio.yaml` → `jobs.*` | ✅ |
| CF-012 | `creative.*` | `config/studio.yaml` → `creative.*` | ✅ |
| CF-013 | `link_check.*` | `config/studio.yaml` → `link_check.*` | ✅ |
| CF-014 | `line.*` | `config/studio.yaml` → `line.*` | ✅ |
| CF-015 | `anim.*` | `config/studio.yaml` → `anim.*` | ✅ |

## 9. Biến môi trường (.env.example)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| ENV-001 | `LINE_CHANNEL_SECRET` | `.env.example` → `LINE_CHANNEL_SECRET` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-002 | `LINE_CHANNEL_ACCESS_TOKEN` | `.env.example` → `LINE_CHANNEL_ACCESS_TOKEN` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-003 | `LINE_OWNER_USER_ID` | `.env.example` → `LINE_OWNER_USER_ID` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-004 | `LINE_CHANNEL_ID` | `.env.example` → `LINE_CHANNEL_ID` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-005 | `PUBLIC_URL` | `.env.example` → `PUBLIC_URL` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-006 | `YOUTUBE_CLIENT_ID` | `.env.example` → `YOUTUBE_CLIENT_ID` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-007 | `YOUTUBE_CLIENT_SECRET` | `.env.example` → `YOUTUBE_CLIENT_SECRET` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-008 | `FACEBOOK_APP_ID` | `.env.example` → `FACEBOOK_APP_ID` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-009 | `FACEBOOK_APP_SECRET` | `.env.example` → `FACEBOOK_APP_SECRET` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-010 | `FACEBOOK_PAGE_ID` | `.env.example` → `FACEBOOK_PAGE_ID` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-011 | `TIKTOK_CLIENT_KEY` | `.env.example` → `TIKTOK_CLIENT_KEY` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-012 | `TIKTOK_CLIENT_SECRET` | `.env.example` → `TIKTOK_CLIENT_SECRET` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-013 | `YOUTUBE_REFRESH_TOKEN` | `.env.example` → `YOUTUBE_REFRESH_TOKEN` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-014 | `FACEBOOK_PAGE_TOKEN` | `.env.example` → `FACEBOOK_PAGE_TOKEN` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-015 | `TIKTOK_REFRESH_TOKEN` | `.env.example` → `TIKTOK_REFRESH_TOKEN` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-016 | `FAL_KEY` | `.env.example` → `FAL_KEY` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-017 | `GEMINI_API_KEY` | `.env.example` → `GEMINI_API_KEY` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-018 | `PEXELS_API_KEY` | `.env.example` → `PEXELS_API_KEY` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-019 | `PIXABAY_API_KEY` | `.env.example` → `PIXABAY_API_KEY` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-020 | `HF_TOKEN` | `.env.example` → `HF_TOKEN` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-021 | `TTS_DEVICE` | `.env.example` → `TTS_DEVICE` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-022 | `TTS_PROVIDER` | `.env.example` → `TTS_PROVIDER` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-023 | `STUDIO_DATA_DIR` | `.env.example` → `STUDIO_DATA_DIR` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-024 | `STUDIO_FONT` | `.env.example` → `STUDIO_FONT` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-025 | `IMAGE_LOW_RAM` | `.env.example` → `IMAGE_LOW_RAM` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-026 | `STUDIO_UI_TOKEN` | `.env.example` → `STUDIO_UI_TOKEN` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-027 | `STUDIO_MAX_VIDEOS_PER_DAY` | `.env.example` → `STUDIO_MAX_VIDEOS_PER_DAY` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-028 | `STUDIO_REMOTE_PASSWORD` | `.env.example` → `STUDIO_REMOTE_PASSWORD` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-029 | `STUDIO_REMOTE_TEST` | `.env.example` → `STUDIO_REMOTE_TEST` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-030 | `STUDIO_UI_ORIGINS` | `.env.example` → `STUDIO_UI_ORIGINS` (đọc qua `libs.platform.env.get_secret`) | ✅ |
| ENV-031 | `STUDIO_LISTEN` | `.env.example` → `STUDIO_LISTEN` (đọc qua `libs.platform.env.get_secret`) | ✅ |

## 10. Tài liệu

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| DOC-001 | `AGENTS.md` | `AGENTS.md` (đủ 7 quy tắc nguồn + lệnh thường dùng + Pipeline, đối chiếu 2026-12-01) | ✅ |
| DOC-002 | `CLAUDE.md` | `CLAUDE.md` (import AGENTS + `/produce-video`, `job next`, lệnh lâu → người dùng) | ✅ |
| DOC-003 | `MAP.md` | `MAP.md` (bản đồ repo mới) + bảng module nguồn → đích của [ADR-0016](../adr/0016-python-package-layout.md) | ✅ |
| DOC-004 | `PLAN.md` | `PLAN.md` (kế hoạch port) + PLAN nguồn nguyên văn ở `docs/STUDIO-GUIDE.md` Phụ lục; việc còn mở của nguồn → PLAN 7.3 / 7.3b | ✅ |
| DOC-005 | `README.md` | `README.md` (kiến trúc mới) + `docs/STUDIO-GUIDE.md` (§2.1, §3, §4, §6, §7, §9, §10 nguyên văn, `make` qua `tools/port/studio_guide.py`) | ✅ |
| DOC-006 | `SPEC.md` | `SPEC.md` "Kế thừa từ nguồn" — đủ tiêu chí P0 / P1 / P3 / Đăng bài của nguồn (bổ sung duyệt 2026-12-01) | ✅ |
| DOC-007 | `docs/BEAT-PLAN.md` | `docs/BEAT-PLAN.md` | ✅ |
| DOC-008 | `docs/CHANNEL-PLAN.md` | `docs/CHANNEL-PLAN.md` | ✅ |
| DOC-009 | `docs/COMMANDS.md` | `docs/COMMANDS.md` | ✅ |
| DOC-010 | `docs/ENGINE-PLAN.md` | `docs/ENGINE-PLAN.md` | ✅ |
| DOC-011 | `docs/KARAOKE-PLAN.md` | `docs/KARAOKE-PLAN.md` | ✅ |
| DOC-012 | `docs/MEDIA-ENGINE-PLAN.md` | `docs/MEDIA-ENGINE-PLAN.md` | ✅ |
| DOC-013 | `docs/P0-RUNBOOK.md` | `docs/P0-RUNBOOK.md` | ✅ |
| DOC-014 | `docs/P3-LINE.md` | `docs/P3-LINE.md` | ✅ |
| DOC-015 | `docs/PUBLISH-PLAN.md` | `docs/PUBLISH-PLAN.md` | ✅ |
| DOC-016 | `docs/PUBLISH-SETUP.md` | `docs/PUBLISH-SETUP.md` | ✅ |
| DOC-017 | `docs/SERIES-PLAN.md` | `docs/SERIES-PLAN.md` | ✅ |
| DOC-018 | `docs/STEP-EDIT-PLAN.md` | `docs/STEP-EDIT-PLAN.md` | ✅ |
| DOC-019 | `docs/UI-PLAN.md` | `docs/UI-PLAN.md` | ✅ |
| DOC-020 | `docs/plan-p0.md` | `docs/plan-p0.md` | ✅ |
| DOC-021 | `docs/prompts-v1.md` | `docs/prompts-v1.md` | ✅ |
| DOC-022 | `library/characters/an-kinh-den/README.md` | `library/characters/an-kinh-den/README.md` | ✅ |
| DOC-023 | `library/characters/manh/README.md` | `library/characters/manh/README.md` | ✅ |
| DOC-024 | `library/music/README.md` | `library/music/README.md` | ✅ |
| DOC-025 | `library/sfx/README.md` | `library/sfx/README.md` | ✅ |
| DOC-026 | `docs/ANIMATION-PLAN.md` | `docs/ANIMATION-PLAN.md` | ✅ |
| DOC-027 | `library/animation/vendor/README.md` | `library/animation/vendor/README.md` | ✅ |
| DOC-028 | `library/puppets/README.md` | `library/puppets/README.md` | ✅ |

## 11. Bộ test (số hàm test, trước khi parametrize)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| T-001 | `tests/conftest.py` — 0 | `tests/conftest.py` | ✅ |
| T-002 | `tests/test_align.py` — 5 | `tests/media/test_align.py` | ✅ |
| T-004 | `tests/test_asset_status.py` — 3 | `tests/media/test_asset_status.py` | ✅ |
| T-006 | `tests/test_beat_fetch.py` — 5 | `tests/beat/test_beat_fetch.py` | ✅ |
| T-008 | `tests/test_channel.py` — 7 | `tests/catalog/test_channel.py` | ✅ |
| T-009 | `tests/test_character.py` — 10 | `tests/media/test_character.py` | ✅ |
| T-010 | `tests/test_checkpoint.py` — 10 | `tests/orchestrator/test_checkpoint.py` | ✅ |
| T-011 | `tests/test_edit_compose.py` — 11 | `tests/media/test_edit_compose.py` | ✅ |
| T-012 | `tests/test_engine.py` — 9 | `tests/creative/test_engine.py` | ✅ |
| T-013 | `tests/test_game_voice.py` — 3 | `tests/media/test_game_voice.py` | ✅ |
| T-014 | `tests/test_gateway.py` — 88 | `tests/orchestrator/test_gateway.py` | ✅ |
| T-015 | `tests/test_gpu.py` — 5 | `tests/orchestrator/test_gpu.py` | ✅ |
| T-016 | `tests/test_hook_learning.py` — 12 | `tests/qa/test_hook_learning.py` | ✅ |
| T-017 | `tests/test_job_qa.py` — 15 | `tests/orchestrator/test_job_qa.py` | ✅ |
| T-018 | `tests/test_karaoke_score.py` — 6 | `tests/beat/test_karaoke_score.py` | ✅ |
| T-019 | `tests/test_link_check.py` — 12 | `tests/qa/test_link_check.py` | ✅ |
| T-020 | `tests/test_lyrics.py` — 10 | `tests/beat/test_lyrics.py` | ✅ |
| T-021 | `tests/test_model_fit.py` — 3 | `tests/creative/test_model_fit.py` | ✅ |
| T-022 | `tests/test_orphans.py` — 4 | `tests/orchestrator/test_orphans.py` | ✅ |
| T-023 | `tests/test_platform.py` — 13 | `tests/libs/test_platform.py` | ✅ |
| T-024 | `tests/test_progress_usage.py` — 7 | `tests/orchestrator/test_progress_usage.py` | ✅ |
| T-025 | `tests/test_public_url.py` — 9 | `tests/edge/test_public_url.py` | ✅ |
| T-026 | `tests/test_publish.py` — 20 | `tests/publish/test_publish.py` | ✅ |
| T-027 | `tests/test_publish_platforms.py` — 24 | `tests/publish/test_publish_platforms.py` | ✅ |
| T-028 | `tests/test_publish_schedule.py` — 15 | `tests/publish/test_publish_schedule.py` | ✅ |
| T-029 | `tests/test_publish_thumbnail.py` — 6 | `tests/publish/test_publish_thumbnail.py` | ✅ |
| T-030 | `tests/test_publish_youtube.py` — 18 | `tests/publish/test_publish_youtube.py` | ✅ |
| T-031 | `tests/test_result.py` — 10 | `tests/libs/test_result.py` | ✅ |
| T-032 | `tests/test_script_timing.py` — 3 | `tests/qa/test_script_timing.py` | ✅ |
| T-034 | `tests/test_series_publish.py` — 18 | `tests/publish/test_series_publish.py` | ✅ |
| T-035 | `tests/test_sfx.py` — 3 | `tests/media/test_sfx.py` | ✅ |
| T-036 | `tests/test_stage_cli.py` — 5 | `tests/creative/test_stage_cli.py` | ✅ |
| T-037 | `tests/test_steps.py` — 17 | `tests/orchestrator/test_steps.py` | ✅ |
| T-039 | `tests/test_tools.py` — 8 | `tests/media/test_tools.py` | ✅ |
| T-040 | `tests/test_ui.py` — 5 | `tests/bff/test_ui.py` | ✅ |
| T-041 | `tests/test_video_qa.py` — 5 | `tests/qa/test_video_qa.py` | ✅ |
| T-042 | `tests/test_voice_choice.py` — 4 | `tests/media/test_voice_choice.py` | ✅ |
| T-043 | `tests/ui/proxy.mjs` — 0 | `tests/ui/proxy.mjs` | ✅ |
| T-044 | `tests/ui/unit.mjs` — 0 | `tests/ui/unit.mjs` | ✅ |
| T-045 | `tests/test_anim_job.py` — 7 | `tests/media/test_anim_job.py` | ✅ |
| T-046 | `tests/test_anim_runner.py` — 5 | `tests/orchestrator/test_anim_runner.py` | ✅ |
| T-047 | `tests/test_api.py` — 55 | `tests/bff/test_api.py` | ✅ |
| T-048 | `tests/test_beat.py` — 18 | `tests/beat/test_beat.py` | ✅ |
| T-049 | `tests/test_captions.py` — 12 | `tests/qa/test_captions.py` | ✅ |
| T-050 | `tests/test_puppet.py` — 12 | `tests/media/test_puppet.py` | ✅ |
| T-051 | `tests/test_puppet_make.py` — 9 | `tests/media/test_puppet_make.py` | ✅ |
| T-052 | `tests/test_qa_animation.py` — 11 | `tests/qa/test_qa_animation.py` | ✅ |
| T-053 | `tests/test_series.py` — 38 | `tests/creative/test_series.py` | ✅ |
| T-054 | `tests/test_tasks.py` — 13 | `tests/orchestrator/test_tasks.py` (+2 test riêng của đích) | ✅ |
| T-055 | `tests/test_viseme.py` — 7 | `tests/media/test_viseme.py` | ✅ |

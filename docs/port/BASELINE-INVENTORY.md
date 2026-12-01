# Baseline inventory — AI-film-studio → Duti Entertainment

Sinh tự động bằng `make inventory` (`tools/parity/inventory.py`) từ commit nguồn `aa7dd88` — xem [BASELINE.md](BASELINE.md). Mỗi dòng là 1 hạng mục phải có tương đương ở đích; cột *Đích* điền khi port, cột *Parity* ✅ khi test parity tương ứng xanh. ID không đổi khi chạy lại.

| Nhóm | Số hạng mục |
|---|---|
| EP | 106 |
| TK | 25 |
| LN | 16 |
| UI | 17 |
| CLI | 57 |
| SC | 16 |
| SK | 16 |
| CF | 14 |
| ENV | 31 |
| DOC | 25 |
| T | 44 |

Tổng: **367** hạng mục.

## 1. HTTP endpoints (gateway/*.py)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| EP-001 | `GET /api/session` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-002 | `GET /api/status` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-003 | `GET /api/jobs` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-004 | `GET /api/jobs/{job_id}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-005 | `GET /api/jobs/{job_id}/file/{path:path}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-006 | `POST /api/jobs` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-007 | `PUT /api/jobs/{job_id}/auto` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-008 | `POST /api/jobs/{job_id}/action` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-009 | `PUT /api/jobs/{job_id}/character` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-010 | `PUT /api/jobs/{job_id}/channel` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-011 | `DELETE /api/jobs/{job_id}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-012 | `GET /api/characters` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-013 | `GET /api/channels` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-014 | `POST /api/channels` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-015 | `PUT /api/channels/{cid}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-016 | `PUT /api/channels/{cid}/default` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-017 | `GET /api/channels/{cid}/learnings` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-018 | `GET /api/channels/{cid}/preview` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-019 | `POST /api/characters` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-020 | `PUT /api/characters/{cid}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-021 | `PUT /api/characters/{cid}/upload` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-022 | `DELETE /api/characters/{cid}/file/{path:path}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-023 | `GET /api/characters/{cid}/file/{path:path}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-024 | `GET /api/music` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-025 | `PUT /api/music/upload` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-026 | `PUT /api/outline/extract` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-027 | `PUT /api/music/{name}/note` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-028 | `DELETE /api/music/{name}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-029 | `GET /api/music/suggest` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-030 | `GET /api/beat` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-031 | `PUT /api/beat/upload` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-032 | `POST /api/beat/youtube` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-033 | `GET /api/beat/{bid}/file/{which}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-034 | `POST /api/beat/{bid}/library` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-035 | `DELETE /api/beat/{bid}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-036 | `GET /api/beat-history` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-037 | `PUT /api/beat/{bid}/takes/{n}/singer` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-038 | `GET /api/beat/{bid}/takes` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-039 | `PUT /api/beat/{bid}/takes` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-040 | `PUT /api/beat/{bid}/karaoke` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-041 | `GET /api/beat/{bid}/lyrics` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-042 | `PUT /api/beat/{bid}/lyrics` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-043 | `GET /api/beat/{bid}/lyrics.lrc` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-044 | `GET /api/beat/{bid}/takes/{n}/{which}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-045 | `DELETE /api/beat/{bid}/takes/{n}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-046 | `GET /api/music/file/{name}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-047 | `POST /api/ollama/unload` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-048 | `GET /api/engines` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-049 | `PUT /api/config/creative` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-050 | `PUT /api/jobs/{job_id}/engine` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-051 | `GET /api/jobs/{job_id}/steps/{stage}/impact` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-052 | `PUT /api/jobs/{job_id}/steps/{stage}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-053 | `GET /api/jobs/{job_id}/steps/{stage}/versions` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-054 | `POST /api/jobs/{job_id}/steps/{stage}/versions/{vid}/restore` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-055 | `POST /api/jobs/{job_id}/draft` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-056 | `POST /api/jobs/{job_id}/publish` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-057 | `POST /api/jobs/{job_id}/discard` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-058 | `POST /api/lab/try` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-059 | `GET /api/voices` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-060 | `GET /api/voices/sample/{name}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-061 | `PUT /api/config/tts` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-062 | `GET /api/series` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-063 | `POST /api/series` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-064 | `GET /api/series/{sid}/plan/prompt` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-065 | `POST /api/series/{sid}/plan/answer` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-066 | `GET /api/series/{sid}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-067 | `GET /api/series/{sid}/publish` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-068 | `PUT /api/series/{sid}/publish` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-069 | `POST /api/series/{sid}/publish/{action}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-070 | `GET /api/series/{sid}/captions` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-071 | `PUT /api/series/{sid}/plan` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-072 | `POST /api/series/{sid}/action` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-073 | `GET /api/public-url` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-074 | `PUT /api/public-url` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-075 | `GET /api/orphans` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-076 | `POST /api/orphans/{pid}/stop` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-077 | `GET /api/tasks` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-078 | `POST /api/tasks` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-079 | `GET /api/tasks/{tid}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-080 | `POST /api/tasks/{tid}/cancel` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-081 | `GET /api/publish/accounts` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-082 | `GET /api/publish/guide` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-083 | `GET /api/publish/guide/site.zip` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-084 | `GET /api/publish/guide/file/{name}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-085 | `POST /api/publish/connect/{platform}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-086 | `POST /api/publish/disconnect/{platform}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-087 | `GET /api/publish/youtube/playlists` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-088 | `PUT /api/jobs/{job_id}/music-licence` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-089 | `POST /api/jobs/{job_id}/post/check` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-090 | `POST /api/jobs/{job_id}/post/{post_id}/cancel` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-091 | `POST /api/jobs/{job_id}/post/{post_id}/reschedule` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-092 | `POST /api/jobs/{job_id}/post/refresh` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-093 | `GET /api/config` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-094 | `GET /api/events` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-095 | `GET /api/publish/oauth/facebook/callback` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-096 | `GET /publish/oauth/tiktok/callback` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-097 | `GET /` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-098 | `GET /remote/login` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-099 | `POST /remote/login` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-100 | `POST /remote/logout` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-101 | `GET /favicon.ico` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-102 | `GET /ui` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-103 | `GET /ui/{path:path}` — `gateway/api.py` (router `r`) |  | ⬜ |
| EP-104 | `GET /healthz` — `gateway/app.py` (router `app`) |  | ⬜ |
| EP-105 | `POST /line/webhook` — `gateway/app.py` (router `app`) |  | ⬜ |
| EP-106 | `GET /media/{job}/{path:path}` — `gateway/app.py` (router `app`) |  | ⬜ |

## 2. Loại tác vụ nền (gateway/tasks.py `@kind`)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| TK-001 | `check` — Chạy test + kiểm tra schema (make check) |  | ⬜ |
| TK-002 | `doctor` — Kiểm tra môi trường (make doctor) |  | ⬜ |
| TK-003 | `wsl_check` — Kiểm tra máy (wsl_check.sh, có smoke render) |  | ⬜ |
| TK-004 | `assets` — Tạo giọng · ảnh · nhạc (assets.sh) |  | ⬜ |
| TK-005 | `render` — Dựng + render video (render.sh) |  | ⬜ |
| TK-006 | `publish` — Đăng video lên YouTube / Facebook / TikTok (publish.sh) |  | ⬜ |
| TK-007 | `publish_due` — Đăng bài TikTok đã hẹn giờ (publish.sh post-due) |  | ⬜ |
| TK-008 | `series_publish` — Series tự đăng: lên lịch 1 tập (publish.sh series-post) |  | ⬜ |
| TK-009 | `stage_run` — Chạy bước sáng tạo bằng model local (stage.sh run) |  | ⬜ |
| TK-010 | `series_plan` — Lập kế hoạch series (research chung + danh sách tập) |  | ⬜ |
| TK-011 | `music_use` — Dùng bài nhạc trong thư viện cho job (cắt nhạc) |  | ⬜ |
| TK-012 | `tts_voices` — Liệt kê giọng đọc (tts_test.sh --list-voices) |  | ⬜ |
| TK-013 | `tts_try` — Đọc thử một giọng (tts_test.sh) |  | ⬜ |
| TK-014 | `game_voice` — Giọng đọc AI cho game Duti Paint (game_voice.sh) |  | ⬜ |
| TK-015 | `beat_install` — Cài công cụ tách beat (beat.sh install) |  | ⬜ |
| TK-016 | `beat_fetch` — Lấy nhạc từ link YouTube (beat.sh fetch) |  | ⬜ |
| TK-017 | `beat_lyrics` — Lấy lời karaoke từ phụ đề YouTube (beat.sh lyrics) |  | ⬜ |
| TK-018 | `beat_score` — Chấm điểm 1 lần hát karaoke (beat.sh score) |  | ⬜ |
| TK-019 | `beat_split` — Tách beat (beat.sh split) |  | ⬜ |
| TK-020 | `char_preview` — Ảnh mẫu nhân vật (character_preview.sh) |  | ⬜ |
| TK-021 | `char_dataset` — Tạo dataset nhân vật (character_lora.sh dataset) |  | ⬜ |
| TK-022 | `char_prepare` — Chuẩn bị train LoRA (character_lora.sh prepare) |  | ⬜ |
| TK-023 | `char_check` — Kiểm tra cấu hình train (character_lora.sh check) |  | ⬜ |
| TK-024 | `char_train` — Train LoRA nhân vật (character_lora.sh train) |  | ⬜ |
| TK-025 | `char_export` — Lấy LoRA từ checkpoint (character_lora.sh export) |  | ⬜ |

## 3. Lệnh LINE (gateway/commands.py)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| LN-001 | `video <chủ đề> \| <đối tượng> \| <giây>` |  | ⬜ |
| LN-002 | `series <chủ đề> \| <số tập> \| <đối tượng> \| <giây>` · `series` (danh sách) |  | ⬜ |
| LN-003 | `status [#id]` |  | ⬜ |
| LN-004 | `resume #id` |  | ⬜ |
| LN-005 | `tạm dừng / pause #id` |  | ⬜ |
| LN-006 | `cancel / hủy #id` (+ xác nhận) |  | ⬜ |
| LN-007 | `duyệt / ok / approve #id` |  | ⬜ |
| LN-008 | `sửa / góp ý #id <góp ý>` (ảnh: `s03,s07`) |  | ⬜ |
| LN-009 | `nhạc #id` · `nhạc #id ai` · `nhạc #id <n> <từ> <dài>` |  | ⬜ |
| LN-010 | `giữ nhạc cũ #id` / `hủy đổi nhạc #id` |  | ⬜ |
| LN-011 | `cách sửa #id` |  | ⬜ |
| LN-012 | `quota` |  | ⬜ |
| LN-013 | `help` / trợ giúp |  | ⬜ |
| LN-014 | tin nhắn không rõ → help |  | ⬜ |
| LN-015 | postback `pick` · `approve` · `revise` · `redo` · `cancel` · `music` · `series` · `fix` |  | ⬜ |
| LN-016 | nhận file nhạc/audio gửi qua LINE → `library/music` |  | ⬜ |

## 4. Route web UI (ui/js/routes.js)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| UI-001 | `#/dashboard` — Bảng điều khiển |  | ⬜ |
| UI-002 | `#/create` — Tạo video |  | ⬜ |
| UI-003 | `#/series` — Series |  | ⬜ |
| UI-004 | `#/characters` — Nhân vật |  | ⬜ |
| UI-005 | `#/channels` — Kênh |  | ⬜ |
| UI-006 | `#/beat` — Tách beat |  | ⬜ |
| UI-007 | `#/game` — Duti Paint (game) |  | ⬜ |
| UI-008 | `#/videos` — Video của tôi |  | ⬜ |
| UI-009 | `#/queue` — Hàng đợi & lịch sử |  | ⬜ |
| UI-010 | `#/voices` — Kho giọng |  | ⬜ |
| UI-011 | `#/music` — Thư viện nhạc |  | ⬜ |
| UI-012 | `#/system` — Trạng thái & cấu hình |  | ⬜ |
| UI-013 | `#/publish-setup` — Hướng dẫn tạo app đăng bài |  | ⬜ |
| UI-014 | `#/beat/<id>/sing` — trang hát karaoke |  | ⬜ |
| UI-015 | `#/jobs/<id>` drawer job (PipelineSteps, ArtifactTabs, ApprovalPanel, StepPanel, ReleaseBar…) |  | ⬜ |
| UI-016 | `ui/duti_pain.html` — game Duti Paint (iframe sandbox, CSP) |  | ⬜ |
| UI-017 | `/remote/login` — đăng nhập từ xa |  | ⬜ |

## 5. Lệnh CLI / script

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| CLI-001 | `Makefile` |  | ⬜ |
| CLI-002 | `run.sh` |  | ⬜ |
| CLI-003 | `scripts/assets.sh` |  | ⬜ |
| CLI-004 | `scripts/beat.sh` |  | ⬜ |
| CLI-005 | `scripts/beat_trial.sh` |  | ⬜ |
| CLI-006 | `scripts/character_lora.sh` |  | ⬜ |
| CLI-007 | `scripts/character_preview.sh` |  | ⬜ |
| CLI-008 | `scripts/dev.sh` |  | ⬜ |
| CLI-009 | `scripts/game_deploy.sh` |  | ⬜ |
| CLI-010 | `scripts/game_voice.sh` |  | ⬜ |
| CLI-011 | `scripts/job.sh` |  | ⬜ |
| CLI-012 | `scripts/lib/beat_trial.py` |  | ⬜ |
| CLI-013 | `scripts/lib/env.sh` |  | ⬜ |
| CLI-014 | `scripts/lib/paths.sh` |  | ⬜ |
| CLI-015 | `scripts/music_cut.sh` |  | ⬜ |
| CLI-016 | `scripts/music_suggest.sh` |  | ⬜ |
| CLI-017 | `scripts/new_job.sh` |  | ⬜ |
| CLI-018 | `scripts/publish.sh` |  | ⬜ |
| CLI-019 | `scripts/render.sh` |  | ⬜ |
| CLI-020 | `scripts/stage.sh` |  | ⬜ |
| CLI-021 | `scripts/tts_ab.py` |  | ⬜ |
| CLI-022 | `scripts/tts_test.sh` |  | ⬜ |
| CLI-023 | `scripts/ui_deploy.sh` |  | ⬜ |
| CLI-024 | `scripts/wsl_check.sh` |  | ⬜ |
| CLI-025 | `python -m studio.tools.align` |  | ⬜ |
| CLI-026 | `python -m studio.tools.align_worker` |  | ⬜ |
| CLI-027 | `python -m studio.tools.beat` |  | ⬜ |
| CLI-028 | `python -m studio.tools.beat_fetch` |  | ⬜ |
| CLI-029 | `python -m studio.tools.beat_worker` |  | ⬜ |
| CLI-030 | `python -m studio.tools.character_dataset` |  | ⬜ |
| CLI-031 | `python -m studio.tools.character_lora` |  | ⬜ |
| CLI-032 | `python -m studio.tools.compose` |  | ⬜ |
| CLI-033 | `python -m studio.tools.edit` |  | ⬜ |
| CLI-034 | `python -m studio.tools.game_voice` |  | ⬜ |
| CLI-035 | `python -m studio.tools.hookscore` |  | ⬜ |
| CLI-036 | `python -m studio.tools.images` |  | ⬜ |
| CLI-037 | `python -m studio.tools.job` |  | ⬜ |
| CLI-038 | `python -m studio.tools.karaoke_pitch` |  | ⬜ |
| CLI-039 | `python -m studio.tools.manifest` |  | ⬜ |
| CLI-040 | `python -m studio.tools.music` |  | ⬜ |
| CLI-041 | `python -m studio.tools.music_cut` |  | ⬜ |
| CLI-042 | `python -m studio.tools.music_suggest` |  | ⬜ |
| CLI-043 | `python -m studio.tools.publish` |  | ⬜ |
| CLI-044 | `python -m studio.tools.qa_script` |  | ⬜ |
| CLI-045 | `python -m studio.tools.retention` |  | ⬜ |
| CLI-046 | `python -m studio.tools.sfx` |  | ⬜ |
| CLI-047 | `python -m studio.tools.smoke` |  | ⬜ |
| CLI-048 | `python -m studio.tools.stock` |  | ⬜ |
| CLI-049 | `python -m studio.tools.tts` |  | ⬜ |
| CLI-050 | `python -m studio.tools.video_qa` |  | ⬜ |
| CLI-051 | `python -m studio.tools.voice_speed` |  | ⬜ |
| CLI-052 | `python -m gateway.stage_cli` |  | ⬜ |
| CLI-053 | `python -m gateway.agent_work` |  | ⬜ |
| CLI-054 | `python -m studio.channel` |  | ⬜ |
| CLI-055 | `python -m studio.link_check` |  | ⬜ |
| CLI-056 | `python -m studio.schemas` |  | ⬜ |
| CLI-057 | `python -m studio.platform` |  | ⬜ |

## 6. JSON schema (hợp đồng artifact)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| SC-001 | `schemas/asset_manifest.schema.json` |  | ⬜ |
| SC-002 | `schemas/beat.schema.json` |  | ⬜ |
| SC-003 | `schemas/beat_lyrics.schema.json` |  | ⬜ |
| SC-004 | `schemas/brief.schema.json` |  | ⬜ |
| SC-005 | `schemas/channel.schema.json` |  | ⬜ |
| SC-006 | `schemas/checkpoint.schema.json` |  | ⬜ |
| SC-007 | `schemas/edit_decisions.schema.json` |  | ⬜ |
| SC-008 | `schemas/karaoke_take.schema.json` |  | ⬜ |
| SC-009 | `schemas/proposal.schema.json` |  | ⬜ |
| SC-010 | `schemas/publish.schema.json` |  | ⬜ |
| SC-011 | `schemas/render_report.schema.json` |  | ⬜ |
| SC-012 | `schemas/research_brief.schema.json` |  | ⬜ |
| SC-013 | `schemas/scene_plan.schema.json` |  | ⬜ |
| SC-014 | `schemas/script.schema.json` |  | ⬜ |
| SC-015 | `schemas/series.schema.json` |  | ⬜ |
| SC-016 | `schemas/story_bible.schema.json` |  | ⬜ |

## 7. Skill / manifest (prompt nghiệp vụ)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| SK-001 | `.claude/skills/produce-video/SKILL.md` |  | ⬜ |
| SK-002 | `pipelines/shorts-viral.yaml` |  | ⬜ |
| SK-003 | `skills/directors/assets.md` |  | ⬜ |
| SK-004 | `skills/directors/compose.md` |  | ⬜ |
| SK-005 | `skills/directors/edit.md` |  | ⬜ |
| SK-006 | `skills/directors/intake.md` |  | ⬜ |
| SK-007 | `skills/directors/package.md` |  | ⬜ |
| SK-008 | `skills/directors/proposal.md` |  | ⬜ |
| SK-009 | `skills/directors/research.md` |  | ⬜ |
| SK-010 | `skills/directors/scene_plan.md` |  | ⬜ |
| SK-011 | `skills/directors/script.md` |  | ⬜ |
| SK-012 | `skills/directors/series_plan.md` |  | ⬜ |
| SK-013 | `skills/directors/series_story.md` |  | ⬜ |
| SK-014 | `skills/directors/story_script.md` |  | ⬜ |
| SK-015 | `skills/meta/executive-producer.md` |  | ⬜ |
| SK-016 | `skills/meta/reviewer.md` |  | ⬜ |

## 8. Khoá cấu hình (config/studio.yaml, mục cấp 1)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| CF-001 | `limits.*` |  | ⬜ |
| CF-002 | `video.*` |  | ⬜ |
| CF-003 | `tts.*` |  | ⬜ |
| CF-004 | `music.*` |  | ⬜ |
| CF-005 | `platforms.*` |  | ⬜ |
| CF-006 | `sfx.*` |  | ⬜ |
| CF-007 | `channel.*` |  | ⬜ |
| CF-008 | `align.*` |  | ⬜ |
| CF-009 | `learnings.*` |  | ⬜ |
| CF-010 | `publish.*` |  | ⬜ |
| CF-011 | `jobs.*` |  | ⬜ |
| CF-012 | `creative.*` |  | ⬜ |
| CF-013 | `link_check.*` |  | ⬜ |
| CF-014 | `line.*` |  | ⬜ |

## 9. Biến môi trường (.env.example)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| ENV-001 | `LINE_CHANNEL_SECRET` |  | ⬜ |
| ENV-002 | `LINE_CHANNEL_ACCESS_TOKEN` |  | ⬜ |
| ENV-003 | `LINE_OWNER_USER_ID` |  | ⬜ |
| ENV-004 | `LINE_CHANNEL_ID` |  | ⬜ |
| ENV-005 | `PUBLIC_URL` |  | ⬜ |
| ENV-006 | `YOUTUBE_CLIENT_ID` |  | ⬜ |
| ENV-007 | `YOUTUBE_CLIENT_SECRET` |  | ⬜ |
| ENV-008 | `FACEBOOK_APP_ID` |  | ⬜ |
| ENV-009 | `FACEBOOK_APP_SECRET` |  | ⬜ |
| ENV-010 | `FACEBOOK_PAGE_ID` |  | ⬜ |
| ENV-011 | `TIKTOK_CLIENT_KEY` |  | ⬜ |
| ENV-012 | `TIKTOK_CLIENT_SECRET` |  | ⬜ |
| ENV-013 | `YOUTUBE_REFRESH_TOKEN` |  | ⬜ |
| ENV-014 | `FACEBOOK_PAGE_TOKEN` |  | ⬜ |
| ENV-015 | `TIKTOK_REFRESH_TOKEN` |  | ⬜ |
| ENV-016 | `FAL_KEY` |  | ⬜ |
| ENV-017 | `GEMINI_API_KEY` |  | ⬜ |
| ENV-018 | `PEXELS_API_KEY` |  | ⬜ |
| ENV-019 | `PIXABAY_API_KEY` |  | ⬜ |
| ENV-020 | `HF_TOKEN` |  | ⬜ |
| ENV-021 | `TTS_DEVICE` |  | ⬜ |
| ENV-022 | `TTS_PROVIDER` |  | ⬜ |
| ENV-023 | `STUDIO_DATA_DIR` |  | ⬜ |
| ENV-024 | `STUDIO_FONT` |  | ⬜ |
| ENV-025 | `IMAGE_LOW_RAM` |  | ⬜ |
| ENV-026 | `STUDIO_UI_TOKEN` |  | ⬜ |
| ENV-027 | `STUDIO_MAX_VIDEOS_PER_DAY` |  | ⬜ |
| ENV-028 | `STUDIO_REMOTE_PASSWORD` |  | ⬜ |
| ENV-029 | `STUDIO_REMOTE_TEST` |  | ⬜ |
| ENV-030 | `STUDIO_UI_ORIGINS` |  | ⬜ |
| ENV-031 | `STUDIO_LISTEN` |  | ⬜ |

## 10. Tài liệu

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| DOC-001 | `AGENTS.md` |  | ⬜ |
| DOC-002 | `CLAUDE.md` |  | ⬜ |
| DOC-003 | `MAP.md` |  | ⬜ |
| DOC-004 | `PLAN.md` |  | ⬜ |
| DOC-005 | `README.md` |  | ⬜ |
| DOC-006 | `SPEC.md` |  | ⬜ |
| DOC-007 | `docs/BEAT-PLAN.md` |  | ⬜ |
| DOC-008 | `docs/CHANNEL-PLAN.md` |  | ⬜ |
| DOC-009 | `docs/COMMANDS.md` |  | ⬜ |
| DOC-010 | `docs/ENGINE-PLAN.md` |  | ⬜ |
| DOC-011 | `docs/KARAOKE-PLAN.md` |  | ⬜ |
| DOC-012 | `docs/MEDIA-ENGINE-PLAN.md` |  | ⬜ |
| DOC-013 | `docs/P0-RUNBOOK.md` |  | ⬜ |
| DOC-014 | `docs/P3-LINE.md` |  | ⬜ |
| DOC-015 | `docs/PUBLISH-PLAN.md` |  | ⬜ |
| DOC-016 | `docs/PUBLISH-SETUP.md` |  | ⬜ |
| DOC-017 | `docs/SERIES-PLAN.md` |  | ⬜ |
| DOC-018 | `docs/STEP-EDIT-PLAN.md` |  | ⬜ |
| DOC-019 | `docs/UI-PLAN.md` |  | ⬜ |
| DOC-020 | `docs/plan-p0.md` |  | ⬜ |
| DOC-021 | `docs/prompts-v1.md` |  | ⬜ |
| DOC-022 | `library/characters/an-kinh-den/README.md` |  | ⬜ |
| DOC-023 | `library/characters/manh/README.md` |  | ⬜ |
| DOC-024 | `library/music/README.md` |  | ⬜ |
| DOC-025 | `library/sfx/README.md` |  | ⬜ |

## 11. Bộ test (số hàm test, trước khi parametrize)

| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |
|---|---|---|---|
| T-001 | `tests/conftest.py` — 0 |  | ⬜ |
| T-002 | `tests/test_align.py` — 5 |  | ⬜ |
| T-003 | `tests/test_api.py` — 52 |  | ⬜ |
| T-004 | `tests/test_asset_status.py` — 3 |  | ⬜ |
| T-005 | `tests/test_beat.py` — 16 |  | ⬜ |
| T-006 | `tests/test_beat_fetch.py` — 5 |  | ⬜ |
| T-007 | `tests/test_captions.py` — 10 |  | ⬜ |
| T-008 | `tests/test_channel.py` — 7 |  | ⬜ |
| T-009 | `tests/test_character.py` — 10 |  | ⬜ |
| T-010 | `tests/test_checkpoint.py` — 10 |  | ⬜ |
| T-011 | `tests/test_edit_compose.py` — 11 |  | ⬜ |
| T-012 | `tests/test_engine.py` — 9 |  | ⬜ |
| T-013 | `tests/test_game_voice.py` — 3 |  | ⬜ |
| T-014 | `tests/test_gateway.py` — 88 |  | ⬜ |
| T-015 | `tests/test_gpu.py` — 5 |  | ⬜ |
| T-016 | `tests/test_hook_learning.py` — 12 |  | ⬜ |
| T-017 | `tests/test_job_qa.py` — 15 |  | ⬜ |
| T-018 | `tests/test_karaoke_score.py` — 6 |  | ⬜ |
| T-019 | `tests/test_link_check.py` — 12 |  | ⬜ |
| T-020 | `tests/test_lyrics.py` — 10 |  | ⬜ |
| T-021 | `tests/test_model_fit.py` — 3 |  | ⬜ |
| T-022 | `tests/test_orphans.py` — 4 |  | ⬜ |
| T-023 | `tests/test_platform.py` — 13 |  | ⬜ |
| T-024 | `tests/test_progress_usage.py` — 7 |  | ⬜ |
| T-025 | `tests/test_public_url.py` — 9 |  | ⬜ |
| T-026 | `tests/test_publish.py` — 20 |  | ⬜ |
| T-027 | `tests/test_publish_platforms.py` — 24 |  | ⬜ |
| T-028 | `tests/test_publish_schedule.py` — 15 |  | ⬜ |
| T-029 | `tests/test_publish_thumbnail.py` — 6 |  | ⬜ |
| T-030 | `tests/test_publish_youtube.py` — 18 |  | ⬜ |
| T-031 | `tests/test_result.py` — 10 |  | ⬜ |
| T-032 | `tests/test_script_timing.py` — 3 |  | ⬜ |
| T-033 | `tests/test_series.py` — 36 |  | ⬜ |
| T-034 | `tests/test_series_publish.py` — 18 |  | ⬜ |
| T-035 | `tests/test_sfx.py` — 3 |  | ⬜ |
| T-036 | `tests/test_stage_cli.py` — 5 |  | ⬜ |
| T-037 | `tests/test_steps.py` — 17 |  | ⬜ |
| T-038 | `tests/test_tasks.py` — 12 |  | ⬜ |
| T-039 | `tests/test_tools.py` — 8 |  | ⬜ |
| T-040 | `tests/test_ui.py` — 5 |  | ⬜ |
| T-041 | `tests/test_video_qa.py` — 5 |  | ⬜ |
| T-042 | `tests/test_voice_choice.py` — 4 |  | ⬜ |
| T-043 | `tests/ui/proxy.mjs` — 0 |  | ⬜ |
| T-044 | `tests/ui/unit.mjs` — 0 |  | ⬜ |

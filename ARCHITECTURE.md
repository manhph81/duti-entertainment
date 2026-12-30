# ARCHITECTURE — duti-entertainment

Hiện trạng đọc từ code, nhánh `main` tại `093163f`, ngày 30/12/2026. Kiến trúc đích và lý do nằm ở [README.md](README.md) và [docs/adr/](docs/adr/README.md); danh sách file ở [MAP.md](MAP.md). File này chỉ ghi **code đang làm thế nào**. Quy ước theo từng loại file ở `.claude/rules/`.

Stack: Python ≥ 3.11 (uv, FastAPI, Temporal, SQLite) · Expo 58 / React Native 0.88 / TypeScript 6 (NativeWind, TanStack Query, Zustand) · ffmpeg · Docker.

## 1. Bản đồ thư mục

| Thư mục | Chứa gì | Mẫu |
|---|---|---|
| `services/edge` | Điểm ráp ứng dụng: dựng Store, LINE, Runner, TaskManager | `services/edge/app.py:49-54` |
| `services/bff` | API `/api/*`, phiên, thiết bị, MCP | `services/bff/routes/music.py:22-27` |
| `services/orchestrator` | Workflow, activity, runner, checkpoint, tác vụ UI | `services/orchestrator/workflows.py:121` |
| `services/{creative,media,beat,qa,publish,notify,catalog}` | Nghiệp vụ, mỗi service một mảng | `services/media/dub.py` |
| `libs/platform` · `libs/contracts` · `libs/common` | Môi trường, đường dẫn, trace · schema, message, Protocol · port, RPC | `libs/common/ports.py:30-41` |
| `apps/app` | App Expo (web, iOS, Android) | `apps/app/app/videos/index.tsx` |
| `ui/` | UI cũ, vẫn là mặc định ở `/ui/` | `services/bff/api.py:2121-2124` |
| `studio/`, `gateway/` | Shim cho lệnh cũ, không import | `studio/checkpoint.py:1` |
| `pipelines/`, `skills/`, `schemas/`, `config/` | Khai báo stage, hướng dẫn stage, schema, cấu hình | `pipelines/music-lyric.yaml:27-29` |

## 2. Các lớp và luồng một yêu cầu

| Mảng | Hiện trạng | Mẫu |
|---|---|---|
| Khởi động | uvicorn chạy `services.edge.app:app`, một app nghe hai cổng: 8080 (UI, API) và 8081 (public) | `services/bff/serve.py:99` |
| Phân lớp | Route → `api.act()` hoặc port → runner / service → repo, artifact | `services/bff/api.py:1924` |
| Gọi giữa service | `ports.<service>()`: cùng tiến trình hoặc RPC, tuỳ cấu hình | `libs/common/ports.py:30-41` |
| Xác thực | Bearer của thiết bị, cookie WebView, hoặc token phiên trên máy local | `services/bff/api.py:230-261` |
| Phân quyền | Không có role; giới hạn theo capability của profile, và danh sách route cho MCP | `config/capabilities.yaml:120`, `services/bff/agent_policy.py` |
| Response / lỗi | JSON trần; lỗi là `detail` tiếng Việt | `services/bff/api.py:764-767` |
| Lưu trữ | SQLite `projects/studio.db` và JSON trong `projects/`, `library/` | `services/orchestrator/repo.py:42-45` |
| Migration | Thêm cột khi thiếu, không có công cụ | `services/orchestrator/repo.py:43-45` |
| Log / trace | `say()` in ra và ghi JSON; span theo job | `services/orchestrator/temporal_worker.py:395` |
| Màn hình app | Route → hook query → hàm API → client axios | `apps/app/src/queries/jobs.ts:24-41` |
| State app | TanStack Query cho dữ liệu server, Zustand cho state của app | `apps/app/eslint.config.js:22-42` |
| i18n | Không có; giao diện tiếng Việt viết thẳng | `apps/app/src/lib/format.ts:78` |

## 3. Thêm một tính năng theo mẫu có sẵn

**API và màn mới**

1. Hợp đồng: schema hoặc body ở `services/bff/api.py`; nghiệp vụ mới cần port thì thêm Protocol và adapter.
2. Route trong `services/bff/routes/<domain>.py`: `services/bff/routes/music.py:22-27`.
3. Phụ thuộc máy hoặc model local: khai báo capability và chặn đủ 5 lớp (`AGENTS.md` mục 11).
4. `make app-types`.
5. Hàm ở `apps/app/src/api/`, hook ở `apps/app/src/queries/`, màn ở `apps/app/app/`.
6. Test: `tests/bff/`, Jest, dòng trong `apps/app/COVERAGE.md`.
7. Cập nhật `MAP.md`; có lệnh mới thì cập nhật `docs/COMMANDS.md`.

**Pipeline mới**: `pipelines/<tên>.yaml` → `libs/contracts/pipeline.py:18` → `services/orchestrator/invalidate.py:50` → regex ở `services/bff/api.py:1692` → skill trong `skills/directors/` → test.

## 4. Thành phần dùng chung (dùng lại trước khi viết mới)

| Thành phần | Vị trí | Dùng cho | Rủi ro khi sửa |
|---|---|---|---|
| `ports` | `libs/common/ports.py:30` | Gọi service khác | Cao |
| `artifacts.store()` | `libs/platform/artifacts.py:89` | Đọc, ghi file của job kèm kiểm schema | Cao |
| `get_secret` | `libs/platform/env.py:53` | Bí mật | Cao |
| `result.run` | `services/media/tts.py:138-140` | Kết quả của công cụ dòng lệnh | Cao |
| `checkpoint` | `services/orchestrator/checkpoint.py:49` | Trạng thái stage | Cao |
| `gpu.claim` | `services/orchestrator/gpu.py:21` | Khoá GPU | Cao |
| `make_guard` | `services/bff/api.py:230` | Bảo vệ API | Cao |
| Component app | `apps/app/src/components/ui/index.ts` | Giao diện | Cao |
| `useRunTask` | `apps/app/src/components/jobs/TaskLogHost.tsx:103` | Chạy tác vụ nền từ UI | Trung bình |

## 5. Test, CI, Quality Gate

| Mảng | Hiện trạng | Mẫu |
|---|---|---|
| pytest | conftest chặn môi trường thật; app dựng bằng `TestClient` | `tests/conftest.py:28`, `tests/bff/test_api.py:21-42` |
| Jest | Test trong `__tests__`, mock tầng query | `apps/app/jest.config.js:8` |
| E2E web | Playwright trên gateway thật, dữ liệu tạm | `apps/app/playwright.config.ts:25-29` |
| Quality Gate | `bash .claude/scripts/quality-gate.sh` (`--quick`: bỏ pytest) | `Makefile:40` |
| CI | `make check` và `make parity` trên macOS và Ubuntu, Node 22 | `.github/workflows/check.yml` |

## 6. Quyết định kiến trúc hay chạm tới

| ADR | Nội dung | Ảnh hưởng |
|---|---|---|
| 0001, 0023, 0030 | Temporal là orchestrator duy nhất | Đổi workflow phải có versioning |
| 0010, 0034 | App Expo, ba lớp state | Mọi màn mới |
| 0011, 0039, 0044 | Profile và capability | Tính năng gắn máy local |
| 0016, 0018, 0019 | Chia service, ranh giới, điểm ráp | Mọi import giữa service |
| 0021 | Truy cập file job qua `ArtifactStore` | Code đọc, ghi `projects/` |
| 0052 | Bản gốc đã đóng băng | Schema và file tĩnh |

## 7. Phát hiện khi khảo sát (có sẵn, chưa sửa)

Không sửa lan trong việc đang làm; sửa ở việc riêng khi được duyệt.

| Phát hiện | Vị trí | Mức | Trạng thái |
|---|---|---|---|
| Service media import thẳng service beat, làm đỏ import-linter | `services/media/music_lyric.py` | Cao | Đã sửa 30/12/2026: qua `ports.beat()` |
| Truy cập thẳng thư mục job vượt mức cho phép (bff 27/24, `local_path` 20/18) | `services/bff/routes/jobs.py` (music-lyric) | Cao | Đã sửa 30/12/2026: `repo.staging_dir()`; `local_path` nâng lên 20, có ghi lý do |
| Báo cáo render music-lyric ghi sẵn `passed`, che lỗi hình dừng trước khi hết nhạc | `services/media/music_lyric.py` | Cao | Đã sửa 30/12/2026: đo thật bằng `dub_render.report`, có kiểm độ dài phần hình |
| Công cụ thiếu `result.run`, runner mất lý do lỗi | `services/media/music_lyric.py` | Cao | Đã sửa 30/12/2026 |
| Task ECS chạy module không có `__main__.py`, chỉ nghe ở `127.0.0.1` | `deploy/aws/ecs/taskdef.bff.example.json` | Cao | Đã sửa 30/12/2026 |
| Task ECS chưa có chỗ ghi `/var/lib/duti` trong khi root chỉ đọc; SQLite cần lưu bền | `deploy/aws/ecs/taskdef.bff.example.json` | Cao | Mở, quyết ở PLAN G8.5 |
| `config/studio.yaml`, schema `beat` và `brief` khác bản gốc | `tests/harness/test_port_parity.py:91` | Trung bình | Đã sửa 30/12/2026: xoá khoá không dùng, khai báo hai schema |
| Giới hạn truyện: code 40.000 ký tự, test 20.000 | `libs/contracts/dub.py:15`, `tests/bff/test_story_dub_api.py` | Trung bình | Đã sửa test 30/12/2026: 40.000 |
| Test beat chưa theo kịp việc truyền URL thay cho ID | `tests/beat/test_beat.py` | Thấp | Đã sửa 30/12/2026, ADR-0068 |
| Test dùng cờ Node đã bị bỏ ở Node 26 | `tests/bff/test_ui.py` | Thấp | Đã sửa 30/12/2026, ADR-0068 |
| Lỗi TypeScript về kiểu danh sách giọng | `apps/app/src/lib/createForm.ts` | Trung bình | Đã sửa 30/12/2026 |
| Lỗi ESLint; component tự gọi API | `apps/app/src/components/jobs/MusicLyricSteps.tsx` | Trung bình | Đã sửa 30/12/2026: hook ở `src/queries/dub.ts` |
| Gói npm gián tiếp `node-forge`, `domutils` có lỗ hổng mức cao | `apps/app/package.json` (`overrides`) | Trung bình | Đã sửa 30/12/2026 |
| Hai ADR trùng số 0045 | `docs/adr/` | Thấp | Mở |
| `run.sh` thiếu quyền thực thi trong git | `run.sh` | Trung bình | Đã sửa 30/12/2026, chờ commit |

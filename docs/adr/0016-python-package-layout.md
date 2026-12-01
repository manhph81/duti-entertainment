# ADR-0016: Quy ước package Python và ánh xạ module nguồn → service

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt 2026-12-01** (bổ sung cho ADR-0007, áp dụng ở PLAN G2.1) · mục 5 thay bởi [ADR-0017](0017-tests-by-service.md)

## Bối cảnh
Nguồn (AI-film-studio, baseline `aa7dd88`) có 2 package: `studio/` (76 file: domain + tool) và `gateway/` (20 file: FastAPI, runner, tác vụ nền). Cả hai nằm lẫn trong nhau: 665 + 174 câu `from studio|gateway… import`, 13 câu `import studio|gateway…`, 84 chuỗi tên module trong test (`monkeypatch.setattr("studio.env.read_dotenv", …)`), argv dạng `uv run python -m studio.tools.edit` trong `runner.py`, `scripts/*.sh`, `docs/COMMANDS.md`, và 1 chỗ import động `importlib.import_module(f"studio.publish.{platform}")`. Test nguồn so khớp chính các argv đó (`tests/test_gateway.py`).

ADR-0007 chốt layout thư mục `services/<tên>/` + `libs/{contracts,platform,common}/`, PLAN §3.2 chốt module nào thuộc service nào, `Dockerfile` đã ghi lệnh chạy dự kiến `python -m services.bff`. Chưa có quyết định về **tên package Python** và cách chuyển import, trong khi PLAN G2.1 yêu cầu "chưa đổi logic, chỉ đổi import".

## Quyết định
1. **Tên package = đường dẫn thư mục từ gốc repo**: `services.<tên>.<module>` và `libs.<tên>.<module>`; `services/`, `libs/` và từng thư mục con có `__init__.py` (package thường, không namespace package). Không thêm tiền tố `duti.`. Gốc repo là `sys.path` (pytest `pythonpath = ["."]`, lệnh chạy `python -m services.bff` từ gốc, như `Dockerfile`).
2. **Ánh xạ module** theo bảng dưới (lấy từ PLAN §3.2, điền tới từng file). Tên file giữ nguyên; chỉ đổi đường dẫn. Hai ngoại lệ đổi tên được ghi ở cuối bảng.
3. **Chép + đổi import bằng 1 script tất định** `tools/port/layout.py` (bảng ánh xạ nằm trong script, chạy lại được trên commit baseline): dựng cây `services/` + `libs/`, viết lại `from/import`, chuỗi `"studio.x"` / `"gateway.x"` / `f"studio.publish.{…}"`, argv `-m …` trong code, test, `run.sh`, `scripts/`, `docs/COMMANDS.md`. Sau khi chạy, `grep -rE '\b(studio|gateway)\.'` trên phần đã chép phải ra 0 dòng (trừ gói shim và ghi chú giải thích). Một test harness kiểm: mọi file `.py` của baseline có đúng 1 đích (bỏ qua khi không có thư mục nguồn).
4. **Không đổi logic.** Phụ thuộc chéo service (vd `studio.tools.job` import `gateway.store`) giữ nguyên ở G2; import-linter (PLAN G3.1) mới bắt buộc ranh giới.
5. **Test giữ phẳng ở `tests/`** trong G2 (conftest dùng chung nhiều fixture autouse); giữ tên + assert của từng test, chỉ đổi chuỗi module. Chuyển về `services/<tên>/tests/` làm ở G3 cùng import-linter. `tests/ui/*.mjs` giữ nguyên.
6. **Đường dẫn gốc dự án**: `PROJECT_ROOT` nay định nghĩa ở `libs/platform/__init__.py` (`Path(__file__).resolve().parents[2]`), cùng `MACHINE_KEYS`, `load_machine_env`, `daily_limit*`. Worker chạy tiến trình con (`beat_worker`, `align_worker`, `karaoke_pitch`) vẫn tìm nhau bằng `Path(__file__).with_name(...)` nên không đổi.
7. **Gói shim `studio` / `gateway` (PLAN §6)**: sinh từ cùng bảng, mỗi module cũ là 1 file nhỏ chỉ để **gõ tay lệnh cũ** `python -m studio.tools.job …` (chạy `runpy.run_module` sang đường mới). Không dùng để import trong code dự án, không có test nào phụ thuộc; xoá khi hết G7 (đổi sang `duti <x>`).
8. `pyproject.toml` lấy dependency của nguồn (`pyyaml`, `jsonschema`, `pillow`, `fastapi`, `uvicorn`, `httpx`; dev: `pytest`), thêm `pythonpath`; `uv.lock` sinh lại bằng `uv lock`.

### Bảng ánh xạ

| Đích | Module nguồn (`studio.*` hoặc `gateway.*`) |
|---|---|
| `libs/platform` | `studio/__init__` → `__init__` · `studio/platform` → `platform` · `studio/env` · `studio/result` |
| `libs/contracts` | `studio/schemas` (kiểm 16 file `schemas/*.schema.json` ở gốc) |
| `libs/common` | (trống ở G2; chỗ cho tiện ích dùng chung xuất hiện khi cắt phụ thuộc ở G3) |
| `services/orchestrator` | `gateway/runner`, `store`, `tasks`, `agent_work`, `series_run`, `publish_tick`, `steps`, `series_publish`† · `studio/checkpoint`, `invalidate`, `versions`, `releases`, `auto_approve`, `fixes`, `orphans`, `gpu` · `studio/tools/job` |
| `services/bff` | `gateway/api`, `remote`, `serve` |
| `services/edge` | `gateway/app`, `media` · `studio/public_url` |
| `services/creative` | `gateway/local_agent`, `lab`, `stage_cli`, `series_plan` · `studio/engine`, `model_fit`, `usage`, `story`, `series`, `outline_file` |
| `services/qa` | `studio/tools/qa_script`, `hookscore`, `video_qa` · `studio/link_check`, `captions`, `script_timing` |
| `services/media` | `studio/tools/tts`, `images`, `stock`, `music`, `music_cut`, `align`, `align_worker`, `sfx`, `manifest`, `edit`, `compose`, `voice_speed`, `character_dataset`, `character_lora`, `game_voice`, `smoke` · `studio/overlays`, `character`, `asset_status`, `voice_hash`, `voice_choice`, `music_licence` |
| `services/publish` | `studio/publish/*` (14 file) · `studio/series_publish` · `studio/tools/publish` |
| `services/notify` | `gateway/line_api`, `commands` |
| `services/catalog` | `studio/channel`, `learnings` · `studio/tools/retention`, `music_suggest` |
| `services/beat` | `studio/tools/beat`, `beat_fetch`, `beat_worker`, `karaoke_pitch` · `studio/lyrics`, `karaoke_score` |

Ghi chú:
- Đã đối chiếu với baseline: 96 file `.py` (`studio/` 76, gồm `studio/publish/` 14; `gateway/` 20). `gateway/__init__` và `studio/tools/__init__` chỉ có docstring → docstring chuyển vào `__init__.py` của service nhận phần lớn module tương ứng (`orchestrator`, `media`), sửa tên lệnh trong docstring theo đường mới. Mọi file còn lại có đúng 1 đích ở bảng trên. `studio/publish/__init__` có code (đăng bài, import động) → `services/publish/__init__.py`.
- `gateway/serve` hiện chạy cả cổng 8080 lẫn 8081; ở G2 để nguyên trong `bff` (1 tiến trình như cũ), tách đôi sang `edge` ở G5 khi tách service.
- † `gateway/series_publish` trùng tên với `studio/series_publish` (cả hai về `publish` theo PLAN §3.2). Để tránh đè file, ở G2 `gateway/series_publish` vào `services/orchestrator/` (là phần chạy theo lịch trong tiến trình điều phối); chuyển sang `publish` khi tách ở G5. Sẽ xác nhận lại khi đọc file lúc chép.
- `libs/platform/platform.py` giữ tên file để `make doctor` (`python -m libs.platform.platform`) khớp 1:1 với nguồn; tên có thể đổi ở ADR sau.

## Hệ quả
- (+) Đường dẫn import = đường dẫn file, khớp ADR-0007 và `Dockerfile`; import-linter ở G3 chỉ cần luật theo thư mục.
- (+) Đổi import tất định, chạy lại được, có kiểm "không còn `studio.`/`gateway.`" nên không sót chuỗi tên module trong test.
- (+) Giữ tên + assert test nguồn (AGENTS.md quy tắc 13); parity P-5 truy vết được.
- (−) G2 có nhiều phụ thuộc chéo service (vd `orchestrator` ↔ `media`); chấp nhận tạm, xử lý ở G3.
- (−) Một lần viết lại ~850 import + 84 chuỗi: rủi ro sót chỉ lộ khi chạy đủ 607 test (≈ 2 phút → người dùng chạy, AGENTS.md quy tắc 3). Mỗi lần chạy lại sinh cùng kết quả nên dễ sửa bảng rồi chạy lại.
- (−) Shim tồn tại tới hết G7: thêm 1 chỗ phải nhớ xoá (có dòng trong PLAN G7).
- Đính chính so với đề xuất miệng trước đó ("package gốc `duti.*`"): không dùng `duti.` vì `Dockerfile` / ADR-0007 / PLAN §3.2 đã dùng `services.*`, `libs.*`.

## Phương án đã cân nhắc
- **B — chép nguyên `studio/` + `gateway/` ở gốc, dời vào `services/` ở G3:** G2 nhanh, ít rủi ro ngay, nhưng phải viết lại import 2 lần, lệch PLAN G2.1, và `libs/`, `services/` rỗng suốt G2.
- **Tiền tố `duti.services.*` / `duti.libs.*` (src layout, cài thành gói):** sạch hơn khi phát hành, nhưng thêm bước đóng gói, lệnh dài hơn, `Dockerfile` hiện chạy từ gốc repo; không có lợi ích rõ ở quy mô 1 người vận hành.
- **Giữ tên `studio` / `gateway` và chỉ thêm thư mục con:** import không đổi nhưng ranh giới service không thấy được trong tên, import-linter khó viết luật.

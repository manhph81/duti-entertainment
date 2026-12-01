# Runbook vận hành — Duti Entertainment (G6.4)

Tài liệu vận hành hằng ngày cho profile **`local`** (`./run.sh`) và **`compose`** (`docker compose --profile app`). Quy trình chạy video P0 xem thêm [P0-RUNBOOK.md](P0-RUNBOOK.md); danh sách lệnh đầy đủ ở [COMMANDS.md](COMMANDS.md); bảo mật ở [SECURITY.md](SECURITY.md).

---

## 1. Khởi động, kiểm tra sức khoẻ và dừng

### 1.1. Profile `local` (1 máy macOS / WSL2)

```bash
make doctor          # kiểm nền tảng, ffmpeg, ffprobe, CUDA, đường dẫn
./run.sh             # bật Temporal CLI + gateway :8080 (UI) + :8081 (public LINE/media) + 7 service RPC
./run.sh --check     # kiểm tra môi trường không bật server
```

- **UI local:** `http://127.0.0.1:8080/ui/`
- **Temporal UI:** `http://127.0.0.1:8233`
- **Public LINE webhook / `/media`:** chỉ public cổng `8081` qua VS Code → Ports (không bao giờ public `8080`), dán URL vào UI → Trạng thái.
- **Dừng:** `Ctrl+C` trong cửa sổ `./run.sh` (gateway gửi tin LINE lifecycle, dừng Temporal worker, tắt 7 tiến trình service con và dọn biến môi trường).

### 1.2. Profile `compose` (kiểm thử dạng hosting trên máy)

> Build Docker lần đầu mất vài phút → người dùng tự chạy ([AGENTS.md](../AGENTS.md) quy tắc 3).

```bash
make compose-secrets                   # sinh mật khẩu Postgres + DUTI_SERVICE_TOKEN vào .compose/ (1 lần)
make docker-build                      # build image duti/app:local (target runtime)
make compose-app-up                    # bật temporal, postgres, s3 + 7 service RPC + gateway
uv run python tools/compose_golden.py  # kiểm tra sức khoẻ Temporal, 7 service /healthz, cổng 8080/8081
make compose-down                      # dừng toàn bộ stack (giữ volume dữ liệu)
```

- **Worker GPU / Ollama:** không chạy trong Docker. Chạy native trên máy và nối vào Temporal của compose ở `127.0.0.1:7233` (xem [DEPLOY-AWS.md](DEPLOY-AWS.md)).

---

## 2. Quan sát & xử lý sự cố

### 2.1. Trace & Log theo job ([ADR-0031](adr/0031-observability.md))

```bash
uv run python -m services.orchestrator.trace <job>            # cây span từ gateway → Temporal → RPC → tool con
uv run python -m services.orchestrator.trace <job> --summary  # tổng thời gian, token, chi phí theo stage
uv run python -m services.orchestrator.trace <job> --json     # output máy đọc
```

- File trace: `projects/_traces/<YYYY-MM-DD>.jsonl` (xoay theo ngày, giữ `DUTI_TRACE_KEEP_DAYS=14` ngày).
- File log JSON: `projects/_logs/<YYYY-MM-DD>.jsonl` (gồm `trace_id`, `span_id`, `service`, `job`, `msg`).

### 2.2. Bảng xử lý sự cố thường gặp

| Triệu chứng | Nguyên nhân khả dĩ | Cách xử lý |
|---|---|---|
| Gateway dừng khi khởi động với thông báo thiếu Temporal | Chưa cài Temporal CLI hoặc server chưa lên ([ADR-0030](adr/0030-remove-threads-mode.md)) | Chạy `./scripts/temporal.sh install` (hoặc `./run.sh`, bước 5c tự tải) · kiểm `./scripts/temporal.sh status` |
| `Service <name> không trả lời` (`ServiceUnavailable`) | Tiến trình service con chết > 3 lần / 5 phút | Xem log của gateway; kiểm `config/services.yaml`. Rollback tạm 1 service về in-process bằng đặt `DUTI_SERVICES_REMOTE` trong `.env` (vd bỏ service lỗi ra) rồi khởi động lại |
| Job báo `GPU đang bận` dù không có job nào chạy | Tiến trình con hoặc tác vụ trước bị treo giữ `gpu-lock` | Mở UI → **Trạng thái** → kiểm tra tiến trình mồ côi → bấm **Dừng** (`POST /api/orphans/{pid}/stop`) hoặc khởi động lại gateway (`on_death` tự nhả GPU của service chết) |
| Job `paused_quota` hoặc `failed (tool_error)` | Hết quota Claude / model, hoặc lỗi công cụ con | Chạy `./scripts/job.sh next <job>` xem nguyên nhân + 5 dòng log cuối + gợi ý sửa (`fixes`); khi hết quota chờ timer bền tự chạy tiếp hoặc gửi `resume` |
| `make compose-up` / `compose-app-up` báo cổng `:0` trên WSL2 | Windows giữ dải cổng khi bật `networkingMode=mirrored` | Đặt `DUTI_POSTGRES_PORT`, `DUTI_S3_PORT`, `DUTI_TEMPORAL_PORT`, `DUTI_UI_PORT`, `DUTI_PUBLIC_PORT` sang cổng khác trong `.env` rồi chạy lại |

---

## 3. Backup & Restore (`projects/` + DB)

### 3.1. Các kho cần sao lưu

| Kho | Vị trí (`local`) | Ghi chú |
|---|---|---|
| Orchestrator DB | `projects/studio.db` (`jobs`, `events`, `tasks`) | **Không** `cp` trực tiếp khi gateway đang chạy; dùng `sqlite3.Connection.backup()` qua `tools/backup.py` |
| Artifact & job | `projects/<job-id>/` (`brief`, `script`, `assets/`, `final.mp4`, `publish.json`, `versions/`) | Nguồn sự thật của pipeline |
| Series / Beat / Publish | `projects/_series/`, `projects/_beat/`, `projects/_publish/`, `projects/public_url.json` | Kho riêng của `creative`, `beat`, `publish`, `edge` ([ADR-0021](adr/0021-artifact-store-repositories.md)) |
| Thư viện & cấu hình | `library/` (`channels/`, `music/`, `sfx/`, `characters/`, `learnings.md`), `config/` | Không chứa secret |
| Bí mật | `.env`, `.compose/` | **Không** đưa vào archive chung; sao lưu riêng được mã hoá |

### 3.2. Lệnh Backup / Verify / Restore (`tools/backup.py`)

```bash
uv run python tools/backup.py create --dry-run                 # xem danh sách file sẽ sao lưu
uv run python tools/backup.py create                           # tạo backups/duti-backup-<timestamp>.tar.gz (hot-backup studio.db + SHA-256 manifest)
uv run python tools/backup.py verify backups/duti-backup-*.tar.gz
uv run python tools/backup.py restore backups/duti-backup-<ts>.tar.gz --target /path/to/repo --dry-run
```

> Khôi phục thật: dừng gateway (`Ctrl+C`) trước khi chạy `restore --force` để tránh ghi đè lên DB đang mở.

### 3.3. Backup stack `compose`

- Postgres: `docker compose exec -T postgres pg_dump -U duti duti > backup.sql`
- Volume dữ liệu app (`duti-data`): dừng stack hoặc tạo container tạm mount `duti-data` để tar ra ngoài.

---

## 4. Quy trình nâng version Temporal Workflow ([AGENTS.md](../AGENTS.md) quy tắc 5)

Code workflow trong [services/orchestrator/workflows.py](../services/orchestrator/workflows.py) phải **deterministic** vì Temporal tái phát (replay) history của các workflow đang chạy khi worker khởi động lại hoặc xử lý signal/timer.

1. **Phân loại thay đổi:**
   - **Chỉ sửa trong activity** (`runner.py`, `temporal_worker.py` bên trong hàm activity, logic service): không đổi lịch sử command của workflow → không cần `patched()`.
   - **Đổi chuỗi command / signal / timer / retry của workflow** (`VideoProductionWorkflow`, `StudioTickWorkflow`, `OpsTaskWorkflow`): **bắt buộc** dùng `workflow.patched("<tên-patch>")` (ví dụ `PER_STEP = "g4-per-step"` hiện có).
2. **Giữ nhánh cũ cho history đang chạy:**
   - Khi `workflow.patched("<tên-patch>")` trả `True` → chạy logic mới; khi `False` (replay history cũ) → giữ nguyên logic cũ.
3. **Kiểm chứng replay trước khi merge:**
   - Thêm/cập nhật history mẫu trong `tests/orchestrator/histories/*.json`.
   - Chạy `uv run pytest tests/orchestrator/test_workflows.py` (kiểm `Replayer.replay_workflow()` cho mọi history cũ + mới).
4. **Triển khai & dọn patch cũ:**
   - Deploy worker mới (Temporal hỗ trợ rolling restart).
   - Chỉ sau khi **mọi** workflow chạy trước patch đã kết thúc (hoặc qua `continue_as_new`) trên Temporal UI `:8233`, mới chuyển `workflow.patched(...)` sang `workflow.deprecate_patch(...)`, và ở lần phát hành kế tiếp mới xoá hẳn nhánh cũ.

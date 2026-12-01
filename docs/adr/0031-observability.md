# ADR-0031: G6.1 — Quan sát: trace OpenTelemetry theo job xuyên mọi tiến trình, log JSON song song, metric từ span; lưu file trên máy, OTLP tuỳ chọn

> Ngày: 2026-12-02 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-02** (PLAN G6.1)

## Bối cảnh
- **PLAN 6.1:**
  - OpenTelemetry trace xuyên saga, trace id = job id;
  - log JSON có cấu trúc;
  - metric stage / thời gian / token / chi phí, thay dần `usage.jsonl` nhưng giữ file đó để parity.
  - **Nghiệm thu:** một job xem được toàn bộ trace.
- **Sau G5, một job đi qua nhiều tiến trình:**
  - gateway (edge + bff + orchestrator), workflow và activity Temporal;
  - 7 service riêng qua RPC (ADR-0024);
  - các công cụ con (`assets.sh`, `render.sh`, `python -m services.media.edit`…).
  - Hai lỗi của G5 (hai khoá GPU, hàm callback qua RPC) đều mất công tìm vì không thấy lời gọi đi qua đâu.
- **Hiện có:**
  - `say()` ghi log chữ ra cửa sổ `dev.sh` / `projects/gateway.log`, cho người đọc; không code nào đọc lại;
  - `runner.log` của từng job (log công cụ);
  - `projects/<job>/usage.jsonl` (token / chi phí mỗi lời gọi model, UI đọc);
  - history Temporal (UI `:8233`).
- **Thư viện:**
  - `opentelemetry-api` đã có trong `uv.lock`;
  - `temporalio.contrib.opentelemetry` có `TracingInterceptor` để nối trace qua workflow / activity;
  - còn thiếu `opentelemetry-sdk` (Apache-2.0).
- **Quy tắc 4.7:** không Docker trên Mac cho phần chạy hằng ngày. Quy tắc 8: không đưa bí mật ra log.

## Quyết định
1. **Trace id suy ra từ job id:** `trace_id = 128 bit đầu của sha256("duti-job:" + job_id)`. Một job, kể cả qua
   nhiều ngày, nhiều lần khởi động lại, là **một trace**. Việc không thuộc job (dọn dẹp, tác vụ UI, beat…) có trace
   ngẫu nhiên như thường.
2. **Span ở những chỗ sau** (tên span cố định):
   - Temporal: `TracingInterceptor` trên client + worker (workflow `job-<id>`, activity `begin` / `step_<kind>` /
     `housekeeping`). Workflow vẫn deterministic: interceptor của SDK lo, không IO trong workflow.
   - Runner: `stage <tên>` (thời gian, kết quả, lý do dừng), `model call` (engine, model, model dự phòng, token, chi
     phí — cùng số với `usage.record`).
   - RPC (`libs/common/rpc.py`): mỗi lời gọi một span `rpc <svc>.<method>`. Ngữ cảnh trace đi theo header W3C
     `traceparent` (như `CONTEXT` của ADR-0027), nên span phía service là con của span phía gọi.
   - Công cụ con: runner truyền `TRACEPARENT` qua env; `libs/platform/result.run` (mọi CLI `python -m services…`) mở
     span `tool <tên>` dưới đó.
3. **Thuộc tính chỉ theo danh sách cho phép:**
   - được ghi: job, stage, engine, model, mã lỗi, số token, chi phí, thời gian, kích thước file;
   - **không bao giờ ghi** prompt, câu trả lời, token / key, URL có tham số, nội dung `.env` (quy tắc 8).
   - Có test quét điều này.
4. **Lưu trên máy (profile `local`), không cần thêm dịch vụ:**
   - exporter ghi file `projects/_traces/<YYYY-MM-DD>.jsonl` (một span mỗi dòng);
   - xoay theo ngày, giữ 14 ngày (`config/studio.yaml` → `observability.keep_days`).
   - **OTLP tuỳ chọn:** đặt `OTEL_EXPORTER_OTLP_ENDPOINT` (compose, hosted G8, Jaeger / Grafana nếu muốn) thì gửi
     thêm ra đó. Mặc định tắt; không chạy Docker nào cho phần này.
5. **Xem một job** (nghiệm thu 6.1):
   - `uv run python -m services.orchestrator.trace <job>` in cây span của trace job: stage → activity → RPC → công
     cụ, kèm thời gian, token, chi phí, lỗi;
   - `--json` cho máy đọc;
   - UI → job → tab "Trace": thêm sau, cùng Track UI, không thuộc 6.1.
6. **Log JSON song song, không đổi log chữ:**
   - `say()` và log của các service ghi thêm `projects/_logs/<YYYY-MM-DD>.jsonl`, dạng
     `{ts, level, service, pid, job, stage, trace_id, span_id, msg}`, với `msg` như dòng chữ cũ;
   - cửa sổ `dev.sh` / `gateway.log` **giữ nguyên chữ** (người đọc; parity P-6).
7. **Metric suy từ span** (thời gian stage, số lần gọi, token, chi phí theo engine / model / stage):
   - lệnh trace có `--summary` (theo ngày / job);
   - `usage.jsonl` **giữ nguyên** (UI và parity đọc). "Thay dần" nghĩa là các báo cáo mới đọc span, không phải bỏ file.
   - Metric OTel thật (Counter / Histogram) chỉ bật khi có OTLP.
8. **Tắt được, và không đổi hành vi:**
   - `DUTI_TRACE=0` tắt hết. Test và golden mặc định tắt (`tests/conftest.py`); có test riêng bật nó;
   - golden P-2 / P-4 phải khớp **cả khi bật**: trace không được đổi kết quả hay tin LINE.
9. **Dependency mới:** `opentelemetry-sdk` (Apache-2.0); `opentelemetry-exporter-otlp-proto-http` chỉ cần khi dùng
   OTLP (cũng Apache-2.0). Ghi license vào danh sách kiểm của 6.2.

## Hệ quả
- **Được:**
  - một lệnh xem cả đường đi của một job qua 8 tiến trình và các công cụ con;
  - log máy đọc được, có trace id, không mất log chữ quen thuộc;
  - sẵn đường OTLP cho compose / hosted (G8).
- **Phải trả:**
  - thêm một thư viện;
  - thêm hai thư mục file trong `projects/` (xoay 14 ngày);
  - một lớp bọc span ở runner / RPC / result;
  - chi phí chạy rất nhỏ so với các bước tính bằng phút.
- **Không đổi:** `/api/*`, tin LINE, `usage.jsonl`, log chữ, workflow (interceptor không đổi history: test replay
  giữ nguyên).

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên: file JSONL trên máy + lệnh xem; OTLP tuỳ chọn.
- **B.** Chạy Jaeger / Grafana Tempo trong Docker làm nơi xem trace mặc định.
  - Nhược điểm: thêm Docker cho việc hằng ngày (trái quy tắc 4.7 trên Mac), thêm một thứ phải bật. Vẫn dùng được qua
    OTLP của A khi cần.
- **C.** Không dùng OpenTelemetry; chỉ thêm `job` / `stage` vào log JSON.
  - Nhược điểm: không nối được lời gọi qua RPC, Temporal và công cụ con thành một cây; không đạt "xem được toàn bộ
    trace".

## Đính chính
- 2026-12-02 (chủ dự án đồng ý ghi): ba chỗ làm khác câu chữ khi hiện thực. Quyết định không đổi.
  1. **Mục 2, Temporal.** Không dùng `TracingInterceptor`: span của nó thuộc trace của lúc khởi động workflow, không
     phải trace của job, nên không nằm chung cây. Thay bằng span mở thẳng trong activity, ngay trong trace của job:
     `activity begin` / `activity step_<kind>` (`services/orchestrator/temporal_worker.py`). Activity vẫn hiện trong
     cây của job; không đụng sandbox workflow, history và test replay giữ nguyên.
  2. **Mục 4, số ngày giữ.** Đặt bằng biến `DUTI_TRACE_KEEP_DAYS` (mặc định 14), không ở `config/studio.yaml` →
     `observability.keep_days`: file đó là tài sản tĩnh khớp nguồn (G2.3).
  3. **Mục 3, span của thư viện khác.** Khi có provider, FastAPI tự sinh span cho mỗi request (`POST /rpc/{method}`,
     `fastapi.endpoint`…), mang nguyên `url.query`. Ở lần chạy thật đầu tiên (job 0006), file trace có `url.query` của
     `GET /api/jobs` (`page`, `size`, `view`) và `…/file/qa/hook.jpg` (`v`). Các giá trị đó vô hại, nhưng một callback
     OAuth (`?code=&state=`) hay một link `/media` có chữ ký sẽ đi cùng đường đó.
     - **Sửa:** provider của studio chỉ ghi span của tracer `duti`; tracer của thư viện khác là no-op (cả file lẫn
       OTLP). Exporter vẫn lọc thuộc tính theo `ALLOWED` với mọi span.
     - Lệnh xem ẩn span HTTP / FastAPI của file cũ (`--all` để thấy).
     - Test: `test_a_librarys_own_spans_are_never_recorded`, `test_the_viewer_hides_http_spans_of_old_files`.

# ADR-0051: MCP server của studio cho agent (stdio, đi qua `/api`, không duyệt / không đăng)

> Ngày: 2026-12-08 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Dự án có MCP chưa?" → "Soạn ADR") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (2026-12-08, chủ dự án — chat: "duyệt ADR-0051 theo phương án A") — 4 câu hỏi mở theo mặc định: A (R + W tắt mặc định) · `stage_run` trong nhóm W · commit `.mcp.json` · hiện "MCP cho agent" ở Trạng thái
> Liên quan: PLAN §8.3 / README §11 (Harness tầng 2 có ghi "MCP" nhưng chưa làm), AGENTS.md quy tắc 1, 3, 6, 7, 8, 10, 11, [ADR-0011](0011-deploy-profiles-capabilities.md) (capability), [ADR-0020](0020-message-contracts.md) (`ApproveStage v1`), [ADR-0036](0036-auto-publish-on-create.md) (tự đăng chỉ do người), [ADR-0044](0044-compose-equals-local.md) (`compose` = `local`)

## Bối cảnh

Hôm nay (2026-12-08) repo **chưa có MCP nào**: không có `.mcp.json`, không có `.claude/settings.json`, không có gói `mcp` trong `pyproject.toml`, không có code MCP trong `services/` / `libs/`. MCP chỉ có trong bảng Harness (PLAN §8.3 dòng "2. Harness", README §11), và G1.3 ghi rằng nguồn ở baseline `aa7dd88` cũng không có. Vì vậy đây là **tính năng mới, không phải port**: không có dòng nào trong `BASELINE-INVENTORY.md`, và không có ràng buộc parity.

Hiện agent (Claude Code, Codex, Grok) làm việc với studio theo ba cách:

| Cách | Vấn đề |
|---|---|
| Lệnh shell: `./scripts/job.sh`, `stage.sh`, `services.orchestrator.trace`, `--json` (`libs/platform/result.py`) | Phải đọc chữ hoặc JSON 1 dòng. Mỗi agent tự đoán lệnh nào an toàn. Trên Windows, gọi qua `\\wsl.localhost` rất chậm (lệnh `git grep` trong phiên này quá 120 s) |
| Đọc thẳng `projects/<job>/*.json` | Bỏ qua `ArtifactStore` + checkpoint (quy tắc 7) và không biết trạng thái runner hay tác vụ UI đang chạy |
| Gọi `/api` bằng `curl` | Tự lấy token. Với bff thì request của agent **giống hệt người**, nên một lệnh `approve` qua đường này sẽ ghi `approved_by: human` |

Rủi ro lớn nhất của mọi kênh cho agent là **quy tắc 7**: `POST /api/jobs/{id}/action` nhận `approve` / `pick`, và `/publish`, `/publish-auto`, `/auto` bật đăng bài. Nếu agent gọi được các đường này thì agent tự duyệt hoặc tự đăng, nhưng hệ thống vẫn ghi đó là việc của người.

## Quyết định (đề xuất phương án A)

### 1. Một MCP server của studio, chạy stdio, là client mỏng của `/api`

- Module `services/bff/mcp/` (bff sở hữu vì đây là một cổng vào giống LINE và app; chỉ import `libs/*` + chính bff, import-linter kiểm). Lệnh chạy: `uv run python -m services.bff.mcp`.
- **Chỉ transport stdio**: không mở cổng mạng, không có endpoint MCP qua HTTP. Agent client tự khởi động tiến trình này.
- Mọi tool gọi **gateway đang chạy** ở `http://127.0.0.1:8080/api` (đổi bằng `DUTI_MCP_API`, chỉ nhận `127.0.0.1` / `localhost` / `[::1]`). Token lấy giống UI (`GET /api/session`, chỉ local). Nhờ vậy MCP đi qua đủ `guard`, capability (409 `feature_disabled`), "job đang có tác vụ UI thì từ chối" và façade `handle()`, **không có đường dữ liệu mới**: không đọc `projects/` trực tiếp, không import runner.
- Gateway không chạy thì tool trả lỗi rõ ràng ("Studio chưa bật — chạy `./run.sh` hoặc `docker compose up`"). MCP không tự bật gateway.
- Bản `compose`: tiến trình MCP chạy native trên máy và gọi cổng `127.0.0.1:8080` của Docker. Gateway đã tin IP gateway của mạng Docker (ADR-0037), nên không cần đổi gì.

### 2. Danh sách tool cho phép (whitelist), chia 2 nhóm

**Nhóm R: chỉ đọc (bật mặc định)**

| Tool | Gọi | Ghi chú |
|---|---|---|
| `studio_status` | `GET /api/status`, `GET /api/capabilities` | engine, hàng đợi, capability đang bật |
| `jobs_list` | `GET /api/jobs?view=&q=&page=&size=` | giữ phân trang của API |
| `job_get` | `GET /api/jobs/{id}` | stage, trạng thái, `queue`, tác vụ đang chạy |
| `job_artifact` | `GET /api/jobs/{id}/file/{path}` | chỉ file `.json` / `.md` / `.txt` ≤ 256 KB, có bảng tên artifact cho phép; không trả ảnh / âm thanh / video |
| `job_next` | như `./scripts/job.sh next` | stage tiếp theo, skill director cần đọc, lệnh người dùng chạy |
| `job_trace` | như `services.orchestrator.trace <job> --summary --json` | thuộc tính span đã lọc theo danh sách cho phép (ADR-0031) |
| `script_qa` | như `./scripts/job.sh qa` | điểm script, lỗi chặn |

Tool "như lệnh shell" cần một endpoint GET chỉ đọc mới trong bff, có `guard` và test (quy tắc 10), **hoặc** dùng lại endpoint có sẵn nếu đủ dữ liệu. Chọn cách nào thì quyết lúc làm, nhưng không đổi hình JSON của endpoint cũ (P-2).

**Nhóm W: thao tác không phải quyết định của người (tắt mặc định, bật bằng `DUTI_MCP_WRITE=1` trong env của client)**

| Tool | Gọi | Ghi chú |
|---|---|---|
| `job_create` | `POST /api/jobs` | cùng validate của API; `auto_publish` **luôn bị bỏ** (ADR-0036: chỉ người tick) |
| `job_feedback` | `POST /api/jobs/{id}/action` `feedback` | ghi ý kiến để làm lại bước; không duyệt |
| `job_pause` / `job_resume` / `job_cancel` | `/action` `pause` / `resume` / `cancel` | `cancel` không xoá dữ liệu |
| `stage_run` | OpsTask `stage_run` (capability `ai.local`) | stage sáng tạo bằng local-ai-agent; GPU lease như UI |

### 3. Không bao giờ có trong MCP

- `approve`, `pick`, duyệt bước local (`ApproveStage`), `/steps/{stage}` sửa tay / khôi phục, `fix`: đây là **quyết định của người** (quy tắc 7). Agent làm xong bước thì tool trả về "chờ người duyệt trên app / LINE".
- `/publish`, `/publish-auto*`, `/auto`, `/draft`, `/discard`, `DELETE /jobs`, và mọi thao tác đăng bài, kết nối tài khoản, token.
- Bật capability trả tiền (`ai.claude_api`, `media.api`), trần ngân sách, cài đặt chủ studio, ghép / gỡ thiết bị, `GET /api/fs/dirs`.
- OpsTask chạy lâu theo quy tắc 3 (`assets`, `render`, `char_train`, `beat_install`, `game_voice`…): tool `job_next` chỉ **trả về lệnh** cho người dùng chạy, không tự chạy.
- Nội dung `.env`, bí mật, đường dẫn tuyệt đối của máy.

### 4. Hai lớp chặn (để tránh tự duyệt nhầm, không phải ranh giới chống agent cố ý)

1. **Ở MCP server**: chỉ đăng ký tool trong whitelist. Tên tool, tham số và endpoint được khai báo ở **một bảng** (`services/bff/mcp/tools.py`), có test snapshot.
2. **Ở bff**: mọi request từ MCP gửi header `X-Studio-Client: mcp`. Dependency mới `refuse_agent` trên các route ở mục 3 trả **403** `agent_forbidden` khi có header này. Event của job ghi `by: agent` thay vì `UI`, để lịch sử phân biệt được người với agent.

Agent có quyền chạy shell thì vẫn có thể `curl` mà không gửi header. Việc đó nằm ngoài phạm vi của ADR này và vẫn bị quy tắc 7 của AGENTS.md cấm. MCP chỉ làm cho **đường đúng là đường dễ nhất** và không có nút duyệt.

### 5. Capability `agent.mcp`

Thêm 1 dòng vào `config/capabilities.yaml`: `local: true`, `compose: true`, `hosted: false`, kèm `disabled_reason`. Các lớp chặn của quy tắc 11 áp dụng như sau:

| Lớp | Áp dụng |
|---|---|
| worker | không có worker |
| chọn engine | không liên quan |
| API 409 `feature_disabled` | `refuse_agent` + kiểm `agent.mcp` khi có header `X-Studio-Client: mcp` |
| app ẩn qua `GET /api/capabilities` | app hiện dòng "MCP cho agent" ở Trạng thái (chỉ đọc) |
| cảnh báo khởi động | MCP server từ chối chạy khi capability tắt |

Test ma trận thêm dòng mới.

### 6. Đăng ký với agent client

- `.mcp.json` ở gốc repo (project scope của Claude Code), chỉ chứa lệnh `uv run python -m services.bff.mcp`, **không có token hay key** (quy tắc 8). Nhóm W không bật trong file commit.
- `docs/COMMANDS.md` thêm mục MCP: cấu hình cho Claude Code, Codex (`~/.codex/config.toml`, theo máy) và các client stdio khác; cách bật nhóm W.
- `AGENTS.md` thêm 1 dòng: "Đọc trạng thái job / studio ưu tiên qua MCP `duti-studio`. MCP không có duyệt / đăng; đó vẫn là việc của người."

### 7. Phụ thuộc, test, tài liệu

- Gói Python `mcp` (SDK chính thức, MIT), khoá trong `uv.lock`, thêm vào kiểm license. Gói này **không** vào image runtime của Docker vì chỉ dùng native trên máy (dependency group `agent`, `make setup` cài).
- Test `tests/bff/test_mcp.py`: danh sách tool đúng whitelist; không có tool nào trỏ tới route ở mục 3; mỗi tool gọi đúng path / method (HTTP giả); header `X-Studio-Client: mcp` vào route cấm thì 403; capability tắt thì không khởi động; output không chứa giá trị của biến bí mật (dùng `tools/secret_scan.py`); `job_create` bỏ `auto_publish`. Thêm test bff cho `refuse_agent` ở mọi route của mục 3.
- Cập nhật `MAP.md` (thư mục `services/bff/mcp/`, `.mcp.json`), PLAN G1 thêm dòng **1.5 MCP**, SPEC thêm mục yêu cầu (ghi ngày + người quyết) sau khi ADR được chấp nhận.

## Hệ quả

- (+) Agent đọc trạng thái job có kiểu, nhanh hơn shell qua `\\wsl.localhost`, và cùng nguồn sự thật với app / LINE.
- (+) Lần đầu tiên hệ thống **phân biệt được** thao tác của agent với thao tác của người (`by: agent`, 403 khi agent gọi route duyệt / đăng). Điều này củng cố quy tắc 7 cả ngoài MCP.
- (+) Không mở cổng mạng mới, không thêm đường dữ liệu, không đổi API cũ (P-2 giữ nguyên).
- (−) Thêm 1 gói phụ thuộc và 1 module. Mỗi endpoint đọc mới phải có `guard` + test.
- (−) MCP cần gateway đang chạy. Khi studio tắt, agent dùng lại lệnh shell như hiện nay.
- (−) Chặn bằng header không chống được agent cố tình gọi thẳng `/api`. Phần đó vẫn dựa vào quy tắc của AGENTS.md.
- Không ảnh hưởng tiến độ port (G0–G7). Đây là việc của Harness G1.

## Phương án đã cân nhắc

| Phương án | Mô tả | Vì sao không chọn (hoặc để sau) |
|---|---|---|
| **A (đề xuất)** | MCP stdio, client mỏng của `/api`, whitelist R + W tắt mặc định, header `X-Studio-Client` + `refuse_agent` | — |
| B | Như A nhưng **chỉ nhóm R** (không bao giờ ghi) | An toàn nhất, nhưng agent vẫn phải dùng shell / `curl` để tạo job hay tạm dừng, tức là quay lại đường không có header. Có thể chọn nếu chủ dự án muốn bắt đầu hẹp |
| C | MCP import thẳng runner / `ArtifactStore`, không qua gateway | Tạo đường dữ liệu thứ hai, bỏ qua `guard` / capability / "tác vụ UI đang chạy", và dễ ghi checkpoint ngoài orchestrator (quy tắc 5, 7) |
| D | MCP qua HTTP (Streamable HTTP) gắn vào gateway `:8080` | Mở thêm bề mặt mạng, cần xác thực riêng, dễ lộ qua tunnel. Không cần khi mọi agent đều chạy trên chính máy studio |
| E | Chỉ thêm `.mcp.json` đăng ký MCP **bên ngoài** cho việc code (Playwright, GitHub…) | Không giải quyết việc agent điều khiển studio. Mỗi server bên ngoài là một phụ thuộc / quyền mới, nên nếu cần thì làm ADR riêng |

## Câu hỏi mở (chủ dự án chọn)

1. **Phạm vi**: A (R + W tắt mặc định) hay B (chỉ R)? Mặc định đề xuất: **A**.
2. **`stage_run` trong nhóm W**: stage sáng tạo bằng Ollama giữ GPU vài phút. Cho vào W, hay coi là "lệnh chạy lâu" (quy tắc 3) và chỉ trả lệnh? Mặc định đề xuất: **cho vào W** (đã là OpsTask có GPU lease, UI cũng bấm được).
3. **`.mcp.json` có commit vào repo không**, hay mỗi máy tự thêm (`claude mcp add`)? Mặc định đề xuất: **commit**, vì file không chứa bí mật.
4. **Hiện "MCP cho agent" trên app** ở Trạng thái, hay chỉ ghi trong tài liệu? Mặc định đề xuất: **hiện** (đọc từ `/api/capabilities`, không thêm màn mới).

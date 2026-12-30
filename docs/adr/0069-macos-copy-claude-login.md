# ADR-0069: macOS được chép phiên Claude Code từ Keychain vào Docker (ngoại lệ của ADR-0066)

> Ngày: 2026-12-30 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "cho mình đọc phiên Claude Code trong Keychain của máy Mac này và ghi vào volume duti-data của Docker, chấp nhận ngoại lệ với ADR-0066") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (chủ dự án duyệt 2026-12-30)
> Bổ sung [ADR-0066](0066-compose-shares-claude-login.md), chỉ cho macOS: cho phép phương án "chép `.credentials.json` vào volume" mà ADR-0066 đã loại. WSL2 / Linux giữ nguyên.

## Bối cảnh

- WSL2 / Linux: Claude CLI lưu phiên ở `~/.claude/.credentials.json`; `compose.claude.yaml` mount thư mục này nên máy và container dùng chung một file sống.
- macOS: phiên nằm trong Keychain (mục `Claude Code-credentials`), không có file để mount. `make compose-up` bỏ qua `compose.claude.yaml`, nên máy đã đăng nhập mà *Engine & model* vẫn báo chưa.
- ADR-0066 yêu cầu đăng nhập riêng trong container trên macOS. Chủ dự án muốn dùng lại phiên của máy, không đăng nhập lần hai.
- Đã làm một lần trên máy Mac của chủ dự án ngày 2026-12-30, theo xác nhận trong chat: `gateway` và `creative` báo `loggedIn: true`, `claude -p` trong `creative` trả lời được, CLI trên máy vẫn đăng nhập. Chưa quan sát lần làm mới token nào.

## Quyết định

1. Trên macOS, **được phép** chép phiên từ Keychain vào `/var/lib/duti/state/claude/.credentials.json` (volume `duti-data`). Đăng nhập riêng trong container vẫn là cách mặc định trong tài liệu.
2. Chỉ chép khoá `claudeAiOauth`; token khác trong mục Keychain (vd MCP server) không đi theo.
3. Token truyền thẳng qua pipe: không in ra màn hình / log, không nằm trong tham số lệnh, không tạo file tạm trên máy. File trong volume có quyền `600`, thuộc user của container.
4. **Thao tác tay, mỗi lần do người quyết.** Người dùng tự chạy, hoặc agent chạy khi được yêu cầu rõ cho lần đó. `make compose-up`, `./run.sh` và app không tự chép, không tự đồng bộ.
5. Khi một bên bị đăng xuất vì token đã được bên kia làm mới: đăng nhập riêng trong container (`docker compose exec -it gateway claude auth login`), không chép qua lại nhiều lần.
6. Chỉ cho stack compose trên máy của chủ studio. `hosted` không đổi ([ADR-0013](0013-claude-on-hosting.md)).

## Hệ quả

- (+) Mac dùng được engine `claude` trong Docker bằng phiên có sẵn, không qua trình duyệt.
- (+) Container không mount `~/.claude` của máy, nên không đọc / ghi được cài đặt, hook, lịch sử của máy.
- (−) Đây là hai bản của một phiên, không phải phiên dùng chung. Một bên làm mới token thì bên kia có thể bị đăng xuất, kể cả CLI và VS Code trên máy.
- (−) Đổi tài khoản hoặc đăng nhập lại trên máy thì Docker không đổi theo. `claude auth logout` ở một bên có thể làm mất hiệu lực cả hai.
- (−) Token nằm dạng file trong volume, không còn Keychain bảo vệ: ai đọc được volume hoặc bản sao lưu của nó thì dùng được tài khoản. Không chia sẻ volume này.
- (−) Phụ thuộc tên mục Keychain và cấu trúc JSON của CLI; bản CLI mới có thể đổi.
- Xoá volume `duti-data` là mất bản chép; `make compose-down` và build lại image thì không.

## Phương án đã cân nhắc

- **Giữ nguyên ADR-0066 (đăng nhập riêng trong container):** ổn định nhất, hai phiên độc lập. Vẫn là mặc định; không đủ cho yêu cầu dùng lại phiên của máy.
- **Tự chép trong `make compose-up`:** tiện, nhưng ghi đè token container đã làm mới và đọc Keychain mà không hỏi người dùng.
- **Chạy native bằng `./run.sh`:** dùng đúng phiên trong Keychain, nhưng phải bỏ Docker và cài Temporal trên máy.
- **`claude setup-token` + biến môi trường:** token riêng, không phải phiên đang đăng nhập (ADR-0066 đã loại).

## Việc đã làm khi được duyệt (2026-12-30)

- [x] `docs/RUNBOOK.md` §0.4: thêm cách chép cho macOS, sau cách đăng nhập riêng, kèm cảnh báo hai bản và cách xử lý khi bị đăng xuất.
- [x] ADR-0066: thêm liên kết "bổ sung bởi 0069 (macOS)" ở dòng *Trạng thái*.
- [x] Đổi trạng thái ADR này và dòng trong [README.md](README.md) thành *Chấp nhận* kèm ngày.

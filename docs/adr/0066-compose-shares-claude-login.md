# ADR-0066: Docker compose dùng chung phiên đăng nhập Claude Code của máy

> Ngày: 2026-12-28 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Đã login ở claude cli thì khi run docker cũng login cùng session này luôn") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (chủ dự án duyệt 2026-12-28) · bổ sung bởi [ADR-0069](0069-macos-copy-claude-login.md) (macOS)
> Thay một phần: [ADR-0039](0039-compose-full-studio.md) §"Giai đoạn 4" (đăng nhập Claude riêng một lần trong container).

## Bối cảnh

Claude CLI trong container có phiên riêng ở volume `duti-data` (`state/claude`). Máy đã đăng nhập mà UI trong Docker vẫn báo "chưa đăng nhập", người dùng phải đăng nhập lần hai.

## Quyết định

1. File compose phụ `compose.claude.yaml`: mount thư mục `~/.claude` của máy (`DUTI_CLAUDE_HOST_DIR`) vào `/mnt/host-claude` cho `gateway` và `creative` — hai service gọi CLI.
2. Chỉ lấy **phiên đăng nhập**: `CLAUDE_SECURESTORAGE_CONFIG_DIR=/mnt/host-claude`. `CLAUDE_CONFIG_DIR` vẫn ở volume, nên cài đặt, hook, plugin, lịch sử của máy không được dùng trong container.
3. Mount cả thư mục, đọc–ghi: CLI làm mới token bằng file khoá + file tạm + đổi tên. Hai bên dùng một file sống, không chép.
4. `make compose-up` tự thêm file này khi máy có `.credentials.json`. `COMPOSE_FILE` trong `.env` vẫn thắng.
5. Chỉ cho stack compose trên máy của chủ studio. `hosted` không đổi ([ADR-0013](0013-claude-on-hosting.md)).

## Hệ quả

- (+) Đăng nhập một lần trên máy là đủ; đổi tài khoản trên máy thì Docker đổi theo.
- (−) Tiến trình trong hai container đọc và ghi được cả `~/.claude` của máy: phiên, lịch sử chat, và `settings.json` (hook chạy lệnh trên máy). Ai chiếm được container thì với tới máy.
- (−) Đăng xuất trong container = đăng xuất trên máy. Quota gói Claude dùng chung (như `./run.sh`).
- (−) macOS giữ phiên trong Keychain, không có file: vẫn đăng nhập trong container như ADR-0039.
- (−) `CLAUDE_SECURESTORAGE_CONFIG_DIR` không thấy trong tài liệu dự án đang dùng; nâng phiên bản CLI ở `tools/claude-code/` phải thử lại `claude auth status`.

## Phương án đã cân nhắc

- **Chép `.credentials.json` vào volume:** hai bản cùng một refresh token, bên này làm mới thì bên kia có thể bị đăng xuất.
- **Mount riêng file `.credentials.json`:** máy làm mới token bằng đổi tên file → container giữ file cũ.
- **Đặt `CLAUDE_CONFIG_DIR` = `~/.claude` của máy:** kéo theo hook, plugin, cài đặt của máy vào container.
- **`claude setup-token` + biến môi trường:** cô lập tốt hơn (container không thấy `~/.claude`), nhưng là token riêng phải tạo và lưu, không phải "cùng phiên" như yêu cầu.

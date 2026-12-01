# ADR-0042: Di trú dữ liệu AI-film-studio → Duti Entertainment (PLAN G7.1) khi số job trùng nhau

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "G8 hosted tạm thời skip. làm G7") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Liên quan: PLAN G7.1–7.2, [ADR-0021](0021-artifact-store-repositories.md) (kho theo service), [ADR-0038](0038-compose-shares-projects.md) (một bản dữ liệu `projects/` + `library/` cho native và Docker)

## Bối cảnh

PLAN 7.1 viết lúc đích còn rỗng: "chép `projects/`, `library/`, `projects/gateway.db`, `_publish/`, `_series/`, `_beat/`, `public_url.json` → đích". Đo ngày 2026-12-07 (WSL2):

| | Nguồn (`ai-workspace/projects/AI-film-studio`) | Đích (repo này) |
|---|---|---|
| Job | 33 job trong `studio.db`, thư mục `0001`–`0038` (thiếu 0005, 0031–0033), **tất cả `done`**, 9,2 GB | `0001`–`0008` làm thật ở đích (0007, 0008 đã có bản phát hành `releases/v1`) |
| Trùng số | `0001`–`0004`, `0006`–`0008`: **7 số trùng, nội dung khác hẳn** (vd nguồn 0008 "Bẫy mua sắm…", đích 0008 "Vì sao rùa rụt cổ vào mai?") | |
| DB | `projects/studio.db` (tên thật, không phải `gateway.db`): bảng `jobs`, `events`, `tasks` | cùng bảng; `events` có thêm cột `msg` (ADR-0020) |
| `_series` | S01–S10 (tập trỏ tới số job, vd 0006 = "Tập 1") | chưa có |
| `_beat` | 5 bài, 6,2 GB | 2 bài, không trùng tên |
| `_publish` | `accounts.json`, `pending.json`, `quota.json`, `edits/` | `quota.json` |
| `library/` | có file đích không có (vd dataset nhân vật `an-kinh-den`) | có file đã sửa sau port (vd giọng Truffle = Trúc Ly) |
| Khác | `_anim`, `_tasks` (log tác vụ), `_trash` 111 MB, `_smoke`, `_tts_ab`, `_wsl_check`, `_cache`, `gateway.log`, `public_url.json` | `public_url.json` của đích (địa chỉ đang dùng) |

Chép nguyên văn sẽ **ghi đè 7 job thật của đích** (và bản phát hành của chúng). Cần chọn cách xử lý số trùng, rồi mới viết tool.

## Phương án đã cân nhắc

| | Số job trùng | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Giữ số của đích (studio đang chạy ở đây: LINE, bài đã đăng của đích trỏ số này). Job nguồn **không trùng** (0009–0038) giữ nguyên số. 7 job nguồn trùng được **đánh số mới** sau số lớn nhất hiện có (0039…0045); tool ghi lại số cũ → mới ở `projects/_migrate/map.json` và đổi mọi chỗ trỏ tới job đó (hàng `jobs` / `events` / `tasks` trong DB, `job_id` trong artifact JSON, tập của `_series`, `_publish`) | Có đủ 33 video nguồn trên UI đích, không đụng job của đích; chạy lại được (đọc `map.json`) | Video nguồn trùng số có số mới (tin LINE / log cũ của nguồn ghi số cũ — tra `map.json`) |
| B | Bỏ qua 7 job nguồn trùng (để lại ở nguồn, chỉ đọc); chép 0009–0038 | Đơn giản nhất, không đổi số job nào | Mất 7 video nguồn khỏi UI đích (series S01 thiếu tập 0006…) |
| C | Đánh số lại **7 job của đích** (0001–0008 → 0039+), giữ nguyên số của nguồn | Số khớp log / LINE của nguồn | Đổi số job thật đang dùng ở đích (bản phát hành 0007 / 0008, lịch đăng, link đã gửi) — rủi ro hơn A |

## Quyết định (phương án A) — quy tắc của tool `tools/migrate.py`

1. **Chỉ đọc nguồn**: không sửa / xoá gì ở nguồn (PLAN 7.2 chạy song song, nguồn chỉ đọc). Chép (không hardlink: đích ghi đè JSON tại chỗ sẽ làm đổi file nguồn).
2. **Dry-run mặc định**: `uv run python tools/migrate.py <nguồn>` chỉ in kế hoạch (job chép / đổi số / bỏ qua, file thư viện trùng, dung lượng cần, dung lượng trống); `--apply` mới ghi. Chạy lại `--apply` = không đổi gì thêm (idempotent: job đã chép theo `map.json` thì bỏ qua; file giống hệt thì bỏ qua).
3. **Job**: như phương án A. Job nguồn không ở trạng thái kết thúc → không chép, báo (hiện: 0).
4. **DB**: chèn hàng `jobs` / `events` / `tasks` của job đã chép vào `projects/studio.db` của đích (số task mới theo AUTOINCREMENT, đổi tên `_tasks/<id>.log` theo), cột `msg` để trống như hàng cũ (đọc theo cột cũ — ADR-0020). Sao lưu `studio.db` của đích trước khi ghi (`tools/backup.py`).
5. **`library/`**: file chỉ nguồn có → chép; file hai bên giống nhau → bỏ qua; **khác nhau → giữ bản của đích** và liệt kê trong báo cáo (đích là bản đang dùng, có quyết định sau port).
6. **`_beat`, `_series`, `_anim`, `_publish`**: mục chỉ nguồn có → chép (đổi số job theo `map.json`); trùng tên → giữ của đích, báo. `_publish/accounts.json`, `pending.json`: chép khi đích chưa có (không in nội dung; token thật nằm ở `.env` / `tokens.env`, tool **không** chép `.env`).
7. **Không chép**: `_trash`, `_smoke`, `_tts_ab`, `_wsl_check`, `_cache`, `gateway.log`, `public_url.json` (đích giữ địa chỉ của nó).
8. **Báo cáo**: `projects/_migrate/report-<thời điểm>.json` + bản tóm tắt in ra; test `tests/harness/test_migrate.py` với nguồn / đích giả (trùng số, series, task log, file thư viện khác nhau, chạy lại lần 2 không đổi gì).

## Hệ quả

- Lệnh chép thật (9,2 GB + 6,2 GB beat, vài phút) = lệnh chạy lâu → **người dùng chạy** `--apply` sau khi xem dry-run (AGENTS quy tắc 3).
- PLAN 7.1 sửa cho đúng tên DB (`studio.db`) và ghi phương án đã chọn.
- G7.2 (chạy song song 1 tuần) dùng dữ liệu đã chép này.

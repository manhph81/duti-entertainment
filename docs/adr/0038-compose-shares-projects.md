# ADR-0038: Stack compose dùng chung `projects/` và `library/` của source (một bản dữ liệu với studio native)

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Tôi muốn docker sẽ đưa ra đây nữa" — output của Docker phải nằm ở `projects/` của source) · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Thay một phần [ADR-0037](0037-compose-up-new-machine.md) §2 (job lưu trong volume `duti-data`) và AGENTS.md quy tắc 12 ở một điểm: **trong stack compose** container app chạy bằng uid của chủ máy (mặc định 1000) thay cho 10001. Image vẫn mặc định user 10001, root filesystem chỉ đọc, không bí mật (giữ ADR-0015).

## Bối cảnh

ADR-0037 cho job của stack compose vào volume `duti-data` (`/var/lib/duti/projects`). Hệ quả khi dùng thật (2026-12-07):

- Job làm bằng lệnh trên máy (`job new`, `anim.sh`, `./run.sh`) ghi vào `projects/` của source → UI Docker không thấy; phải chép tay (`tar | docker compose exec`) vào volume.
- Output của Docker (video, contact sheet, JSON) nằm trong máy ảo Docker Desktop → muốn mở phải `docker compose cp` ra ngoài.
- Có hai bản dữ liệu tách nhau, sửa bên này bên kia không đổi.
- Giọng đọc VieNeu, render HyperFrames, model GPU vẫn chạy native (ADR-0014 / 0037) — một job hoạt hình luôn đi qua cả hai phía.

Vướng kỹ thuật: bind mount trên WSL2 giữ nguyên chủ file của Linux (`projects/` thuộc uid 1000), container chạy uid 10001 thì **không ghi được**. Trên macOS, Docker Desktop (virtiofs) cho container ghi bất kể uid.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | `./projects` và `./library` bind mount vào mọi container app + `init`. Container app chạy `user: "${DUTI_UID:-1000}:${DUTI_GID:-1000}"`. `init` (root, chạy xong là thoát) chuyển các volume còn lại (`state`, `duti-secrets`) cho uid đó; `projects/` chỉ chown khi Docker vừa tạo nó (thuộc root, máy mới chưa có thư mục). | Một bản dữ liệu; vẫn không chạy root lâu dài; không cần `.env` với user đầu tiên của WSL2 (1000) và mọi máy Mac | Máy Linux có uid khác 1000 phải ghi `DUTI_UID` / `DUTI_GID` vào `.env` (RUNBOOK nói rõ, `init` báo lỗi dễ hiểu khi không ghi được) |
| B | Như A, nhưng container khởi động bằng root, một wrapper đọc chủ của `projects/` rồi hạ quyền (setuid) trước khi chạy service | Không cần cấu hình gì ở mọi máy | Mọi container bắt đầu bằng root; healthcheck chạy root; thêm một lớp khởi động tự viết |
| C | Giữ volume, thêm lệnh đồng bộ (`make compose-sync` chép hai chiều) | Không đổi kiến trúc | Vẫn hai bản dữ liệu, dễ ghi đè nhầm — đúng điều chủ dự án muốn bỏ |

## Quyết định (phương án A)

1. `compose.yaml`: dữ liệu studio native và Docker là **một** (chủ dự án, 2026-12-07: "data từ studio native và docker đồng bộ với nhau"):
   - bind `./projects:/var/lib/duti/projects` (job, `studio.db`, `_beat`, `_tasks`…);
   - bind `./library:/app/library` thay volume `duti-library` (nhân vật, rối, kênh, SFX, nhạc nền); `STUDIO_MUSIC_DIR=/app/library/music`, `STUDIO_LEARNINGS=/app/library/learnings.md` — đúng chỗ studio native đọc;
   - giữ trong volume: `state/` (token đăng bài `tokens.env`, `studio.local.yaml`) và `duti-secrets` — native dùng `.env` / `config/studio.local.yaml`, không đưa bí mật của máy vào chung;
   - `user: "${DUTI_UID:-1000}:${DUTI_GID:-1000}"` cho service app; `init` nhận `DUTI_UID` / `DUTI_GID`, bỏ bước chép library (source đã là library).
2. [tools/compose_init.py](../../tools/compose_init.py): `hand_over` dùng uid / gid từ env (mặc định 1000); `projects/` chỉ chown khi thuộc root; kiểm ghi thử vào `projects/`, không được thì thoát 1 kèm hướng dẫn `DUTI_UID=$(id -u)`.
3. **Không chạy song song** studio native (`./run.sh`) và gateway Docker trên cùng `projects/`: hai runner + `studio.db` (SQLite) qua bind mount. Lệnh CLI lẻ (`job`, `anim.sh voices`, `anim.sh job-render`) chạy native trong lúc UI Docker mở là cách dùng chính.
4. Dữ liệu đang ở volume `duti-data/projects`, `duti-data/music` và `duti-library` (bản chép 2026-12-07, giống source) bị bind mount che đi / thôi dùng; RUNBOOK ghi lệnh xoá khi chủ dự án muốn lấy lại chỗ. Không có gì mới chỉ nằm trong Docker (UI Docker chưa tạo job nào), nên không cần chép ngược.
5. Test `tests/harness/test_compose.py` kiểm: bind `./projects`, `user` theo `DUTI_UID`, `init` chown theo env và không đụng `projects/` đã có chủ. Cập nhật ADR-0037 không sửa (đã chấp nhận) — README ADR, RUNBOOK §0, AGENTS.md quy tắc 12 thêm ngoại lệ compose.

## Hệ quả

- UI Docker thấy ngay job làm trên máy và ngược lại; mở output ở `projects/<job>/` như studio native.
- Trên AWS (ECS) không đổi: không bind mount, user 10001, dữ liệu trên S3 / EFS theo ADR-0015.
- Rủi ro: chạy cả `./run.sh` và Docker cùng lúc (cổng 8080 trùng nên thường lộ ra ngay, nhưng nếu đổi `DUTI_UI_PORT` thì hai runner cùng ghi một job).

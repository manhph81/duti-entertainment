# ADR-0021: `ArtifactStore` và repository theo service ở G3.5 — interface trước, chuyển dần có baseline, không đổi định dạng lưu

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (bổ sung ADR-0004 / ADR-0005)

## Bối cảnh
ADR-0005 đã chốt: giữ layout `projects/<job>/` và 16 schema, mọi truy cập đi qua interface `ArtifactStore` (FS ở
`local`, S3 / R2 / MinIO ở `hosted` / `compose`). ADR-0004 đã chốt: mỗi service một kho riêng qua lớp repository
(SQLite ở `local`, Postgres ở `hosted`), và di trú dữ liệu cũ làm ở G7.1. AGENTS.md quy tắc 7 yêu cầu mỗi stage ghi
artifact qua `ArtifactStore` và validate theo schema. Nghiệm thu của PLAN 3.5 là "import `projects/0001` xanh".

Hiện trạng đo được (sau G3.4):
- **Artifact:** khoảng 190 chỗ trong 9 service dựng thẳng đường `data_dir() / job / …` rồi đọc / ghi file, trong đó
  orchestrator 76, creative 40, bff 25, media 15, qa 13, publish 12, beat 6, edge 2. Thêm 9 script `scripts/*.sh`
  (assets, render…) ghi thẳng vào `projects/<job>/`. Chưa có `ArtifactStore`.
- **Kho riêng:**
  - orchestrator: `studio.db` (SQLite: `jobs`, `events`, `tasks`);
  - publish: các file JSON (`state.json` cho tài khoản, `publish/record.json` cho bài đăng của từng job);
  - beat: `_beat/<id>/beat.json`;
  - series: `_series/<id>/series.json`;
  - kênh / nhân vật: `library/`.

  Định dạng đều theo nguồn. UI cũ, các script và job `0001` đọc thẳng những file này.

## Quyết định
1. **Interface ở `libs/platform/artifacts.py`.** Ở `local` dùng `FsArtifactStore` (chính là `data_dir()` hiện nay),
   lấy qua `artifacts.store()`. Bản S3 thêm ở G5 / G8 sau capability `artifacts.s3`, không viết `if profile`.
   - `read_json(job, rel, schema=None)` / `write_json(job, rel, data, schema=None)`: ghi atomic như `save_json`; khi
     có schema thì validate **trước khi ghi** (quy tắc 7).
   - `read_text` / `write_text`, `exists`, `list(job, prefix)`, `delete(job, rel)` (chuyển vào `_trash/`, như nguồn).
   - `local_path(job, rel)`: chỉ dùng cho tool phải chạy trên file thật (ffmpeg, script `.sh`, gửi file qua
     `FileResponse`). Ở S3 nó tải về hoặc đẩy lên quanh lời gọi; ở FS nó trả đúng đường cũ.
2. **Chuyển dần, có baseline chỉ được giảm** (làm như G3.2 với import chéo):
   - Test harness đếm số chỗ `data_dir() / <job>` còn lại theo từng service, chỉ cho phép giảm.
   - G3.5 chuyển trước những chỗ quy tắc 7 nói tới: read model trong `libs/contracts`, checkpoint / versions /
     releases của orchestrator, và các chỗ ghi artifact có schema (brief, research_brief, proposal, script,
     scene_plan, asset_manifest…).
   - Phần còn lại giảm theo từng PR của G4 / G5, tới 0 trước G8 (hosted).
   - Script `.sh` và tool media chạy trên máy local (ADR-0014) vẫn dùng FS qua `local_path`.
3. **Repository: bọc kho hiện có, không đổi định dạng.**
   - `services/<svc>/repo.py` là lớp duy nhất của service chạm vào kho của nó:
     - orchestrator: `JobRepo` / `EventRepo` / `TaskRepo` trên `studio.db`;
     - publish: `AccountRepo` / `PostRepo` trên các file JSON;
     - beat: `BeatRepo`;
     - creative: `SeriesRepo`.
   - Interface trong `libs/contracts/repos.py` dùng kiểu có sẵn, hiện thực ở `local` là SQLite / JSON như bây giờ.
   - **Không** chuyển JSON sang SQLite ở G3.5. Đổi định dạng đồng nghĩa với di trú dữ liệu (G7.1), và làm vỡ UI cũ
     cùng golden.
   - Test harness: ngoài `repo.py`, không file nào của service mở `sqlite3` hay kho JSON của service đó; không
     service nào mở kho của service khác (ADR-0004).
4. **Nghiệm thu "import `0001` xanh"** = `tests/contracts/test_import_0001.py`:
   - mở job mẫu `tests/golden/0001` qua `ArtifactStore`;
   - validate mọi artifact có schema;
   - đọc qua read model (tiến độ, checkpoint, release, version);
   - golden P-2 / P-4 vẫn phát lại trùng khớp.

## Hệ quả
- **Được:**
  - quy tắc 7 có chỗ thực thi: ghi có schema thì validate tại một chỗ;
  - G5 / G8 thay FS bằng S3 mà người gọi không đổi;
  - mỗi service có đúng một lớp chạm vào kho của mình.
- **Phải trả:**
  - khoảng 190 chỗ phải chuyển dần, trong lúc đó có hai cách truy cập song song (baseline giữ nó chỉ giảm);
  - `local_path` là một lối thoát có chủ ý, nên test đếm số chỗ dùng nó.
- **Không đổi:** layout `projects/<job>/`, 16 schema, định dạng file / DB, `/api/*`, script `.sh`.

## Phương án đã cân nhắc
- **A (đề xuất).** Interface + FS, chuyển dần với baseline, repository bọc kho hiện có, như trên.
- **B.** Chuyển cả khoảng 190 chỗ trong G3.5.
  - Ưu điểm: hết hẳn hai cách truy cập.
  - Nhược điểm: một PR rất lớn đụng mọi service ngay trước G4, rủi ro P-2 / P-4 cao; phần lớn số chỗ đó sẽ bị viết
    lại khi tách activity ở G4 / G5.
- **C.** Chỉ thêm interface và nghiệm thu `0001`, code cũ để nguyên tới G5.
  - Ưu điểm: nhanh.
  - Nhược điểm: quy tắc 7 chưa có chỗ thực thi; không có gì giữ cho code mới khỏi đi thẳng vào FS.
- **D.** Như A, và chuyển luôn kho JSON của publish / beat / series sang SQLite.
  - Ưu điểm: đúng chữ "SQLite" của ADR-0004.
  - Nhược điểm: phải có tool di trú ngay bây giờ, UI cũ và golden đọc file JSON sẽ vỡ; ADR-0004 đã để việc này
    cho G7.1.

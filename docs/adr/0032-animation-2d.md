# ADR-0032: Mảng thứ 4 — hoạt hình rối 2D (port từ nguồn `ec535f8`): service sở hữu, pipeline theo job, capability `media.anim`, GSAP

> Ngày: 2026-12-06 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-06** (PLAN Δ1.1) · **bổ sung ADR-0009** (phạm vi 3 mảng → 4 mảng)

## Bối cảnh
- **Nguồn sau baseline** (commit `ec535f8`, 2026-12-04, chi tiết ở bảng delta của `docs/port/BASELINE.md`, nhóm H)
  có một mảng sản phẩm mới: **hoạt hình rối 2D vector phẳng** (`docs/ANIMATION-PLAN.md`, A0–A8).
  - 12 nhân vật rối (`library/puppets/<id>/`: `puppet.json` + `art.svg` có rig, avatar / preview).
  - Mấp máy miệng theo âm tiết tiếng Việt (`viseme.py`), dựng trang HTML + timeline GSAP (`puppet.py`), render bằng
    **HyperFrames** (Node ≥ 22.19, `npx hyperframes render`, `chrome-headless-shell`, CPU, không GPU).
  - Pipeline thứ hai `pipelines/animation.yaml`, 9 stage: intake → research → proposal → script → **animation_plan**
    (gate) → **voices** (VieNeu, GPU) → compose → render → package.
  - Job chọn pipeline qua `brief.pipeline`, cùng `cast`, `aspect`. Series có `--pipeline animation --cast …`.
  - Tab `#/anim` (nhân vật rối, phông, sản xuất), 10 endpoint `/api/anim/*`, 3 tác vụ UI (`anim_character`,
    `anim_voices`, `anim_render`), 51 test mới.
- **ADR-0009** chỉ port 3 mảng (studio video, beat / karaoke, game). PLAN 0.1: "từ đây nguồn chỉ sửa lỗi, tính năng mới
  làm ở đích". Đưa mảng này vào là **đổi phạm vi**.
- **Hiện trạng ở đích:**
  - một pipeline cố định (`libs/contracts/pipeline.py`, `qa_script.pipeline_min_score` đọc `shorts-viral.yaml`);
  - workflow Temporal chia activity theo loại (`creative` / `assets` / `edit` / `compose` / `finish` / `other`), và
    stage lạ chạy bằng `step_other`;
  - capability theo profile (`config/capabilities.yaml`, ADR-0011);
  - kiểm license dependency (6.2) từ chối giấy phép không phải mã nguồn mở.
- **Vấn đề của nguồn cần sửa khi port:**
  - `config/studio.yaml` → `anim.prompt_dir: "C:/Users/Administrator/Documents/AI/PROMPT"` là đường dẫn cứng của một
    máy (trái quy tắc 4.1 / 4.6);
  - GSAP 3.12.5 (chép trong `library/animation/vendor/`) dùng **GSAP Standard "No Charge" License**: được dùng thương
    mại nhưng **không phải mã nguồn mở**.

## Quyết định
1. **Phạm vi: thêm mảng thứ 4 "hoạt hình rối 2D"**, port 1:1 từ điểm đồng bộ của nguồn (ADR-0033). Sửa SPEC (P-1,
   P-4, P-7, P-8: xem dòng nhật ký 2026-12-06 của SPEC).
2. **Service sở hữu** (quy tắc 6, ADR-0016 / 0018: import chéo đi qua port):

   | Phần (nguồn) | Đích |
   |---|---|
   | `pipelines/animation.yaml`, chọn pipeline theo job (`brief.pipeline`), `_spec()`, `_anim_step()` (voices / compose / render), tác vụ `anim_*` (whitelist) | `orchestrator` (+ read side trong `libs/contracts/pipeline.py`: `pipeline(job)`, `pipeline_name(job)`) |
   | skill `animation_plan` / `animation_script` / `animation_voices`, stage sáng tạo `animation_plan`, series `--pipeline` / `--cast` | `creative` |
   | `puppet.py`, `puppet_kit.py`, `viseme.py`, `anim_edit.py`, `tools/anim_job.py`, `tools/puppet_make.py`, `scripts/anim.sh`, `anim_backgrounds.py`, `library/puppets/`, `library/animation/` | `media` (giống nhân vật LoRA). Lời gọi model của `puppet_make` đi qua `ports.creative()` |
   | `tools/qa_animation.py` | `qa` |
   | 10 endpoint `/api/anim/*` | `bff` (`routes/anim.py`) |
   | `ui/js/views/AnimView.js` + `components/anim/*` | `ui/` cũ, nguyên văn; Track UI thêm màn thứ 18 |
   | `schemas/animation`, `schemas/puppet` | `schemas/` (P-3: 18 schema) |

3. **Pipeline theo job, không đổi workflow:**
   - đích đọc pipeline của job từ `brief.pipeline` (mặc định `shorts-viral`), stage theo manifest (quy tắc 5);
   - `animation_plan` là loại `creative`; `voices` / `compose` / `render` chạy bằng `step_other` / `step_compose`
     như hiện nay. **Không đổi code workflow nên không cần `patched`**; test replay giữ nguyên;
   - nếu sau này muốn activity riêng (`step_voices`, `step_render`) thì làm bằng ADR mới + `patched` + replay.
4. **Runtime và capability:**
   - capability mới **`media.anim`** ("Hoạt hình rối 2D (HyperFrames)"): `local: true`, `hosted: false` (bật hosted là
     việc của G8, cần Chrome trong image hoặc worker local);
   - chặn đủ 5 lớp (quy tắc 11): worker không nhận job `animation` · tạo job / series `animation` → 409
     `feature_disabled` · `/api/anim/*` 409 · app ẩn tab · cảnh báo khởi động khi thiếu Node / HyperFrames;
   - cài Node + HyperFrames + `chrome-headless-shell` = `./scripts/anim.sh install` (**người dùng chạy**, quy tắc 3);
     `make doctor` báo thiếu;
   - `voices` (VieNeu) giữ `gpu-lock` như bước giọng của video thường; `compose` / `render` chạy CPU, không giữ GPU;
   - không vào image Docker (quy tắc 12) chừng nào `hosted: false`.
5. **Đường dẫn bảng thiết kế:** `anim.prompt_dir` trong `config/studio.yaml` để **trống**; giá trị của máy đặt bằng
   `STUDIO_PROMPT_DIR` trong `.env` (thêm vào `MACHINE_KEYS`, `.env.example` chỉ tên). Khai báo bản vá trong
   `tools/port/layout.py` `STATIC_PATCHES`, ghi dòng khác biệt có chủ ý trong `docs/port/BASELINE.md`.
6. **GSAP 3.12.5: chấp nhận có ghi chép.** Giấy phép cho dùng thương mại miễn phí; HyperFrames tua timeline GSAP đăng ký
   ở `window.__timelines`, nên thay thư viện là viết lại `puppet.py` (không còn 1:1).
   - Thêm một **ngoại lệ có tên** vào kiểm license (6.2): đúng file `library/animation/vendor/gsap-3.12.5.min.js`,
     sha384 ghim, lý do và link giấy phép. Mọi file JS chép vào khác vẫn phải là mã nguồn mở.
   - Font Be Vietnam Pro: SIL OFL 1.1, cho phép. Hình nhân vật / phông là thiết kế của chủ studio.
7. **Port theo PLAN Δ1.5**, chia 5 phần, mỗi phần có test nguồn (51 test mới + test sửa), cập nhật inventory / MAP /
   AGENTS / `docs/COMMANDS.md` (bản vá tĩnh). Service mới chạy như mọi service G5: RPC, trace (ADR-0031), `gpu-lock`
   chung (ADR-0028).

## Hệ quả
- **Được:**
  - đích đủ tính năng của nguồn mới (một mảng sản phẩm thật, đang được dùng: series S09);
  - pipeline theo job mở đường cho các pipeline sau;
  - runtime Node / Chrome bị chặn rõ bằng capability, không làm hỏng bản hosted.
- **Phải trả:**
  - khoảng 8 000 dòng thêm vào phạm vi port, thêm 1 màn cho P-8, thêm 1 kịch bản golden P-4;
  - một ngoại lệ license (GSAP);
  - máy studio cần Node ≥ 22.19 + Chrome ẩn (người dùng cài).
- **Không đổi:** pipeline `shorts-viral`, workflow / history, các service và RPC hiện có.

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên.
- **B.** Chưa port hoạt hình; chỉ port beat / karaoke + sửa nhỏ (nhóm B, S). Hoạt hình tiếp tục phát triển ở nguồn.
  - Nhược điểm: nguồn và đích tách xa dần, cutover (G7) không có tính năng đang dùng. Trái "tính năng mới làm ở đích".
- **C.** Port hoạt hình như một service riêng `anim` (tiến trình thứ 8).
  - Nhược điểm: trùng trách nhiệm với `media` (giọng, ghép, render, nhân vật), thêm một port và một tiến trình cho phần
    dùng chung nhiều code với media.
- **D.** Thay GSAP bằng thư viện mã nguồn mở.
  - Nhược điểm: viết lại phần dựng timeline và kiểm lại với HyperFrames, không còn 1:1 với nguồn.

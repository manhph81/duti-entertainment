# Kế hoạch: bảng job theo từng bước — bấm bước để xem, sửa; sửa thì các bước sau thành "chưa làm"

Trạng thái: **xong E1–E5** (2026-11-22) · quyết định ở mục 7. Liên quan: `ui/js/components/job/*`, `gateway/api.py`, `studio/checkpoint.py`, `pipelines/shorts-viral.yaml`.

## 1. Vì sao khó dùng (job 0001)
Bảng job hiện xếp chồng 6 khối:
1. Bước tiếp theo
2. Hành động
3. Công cụ (4 ô)
4. Engine & model
5. Tiến trình
6. 6 tab nội dung

Vấn đề:
- Muốn sửa kịch bản phải kéo qua *Công cụ* rồi xuống tab *Kịch bản*, và chỉ làm lại được bằng model. **Không sửa tay được.**
- "Tiến trình" chỉ để nhìn, không bấm được.
- Công cụ của một bước nằm xa nội dung của bước đó. Ví dụ: làm lại ảnh ở tab Cảnh, nhưng tạo asset lại ở khối Công cụ.
- Sửa một bước giữa chừng không làm các bước sau lỗi thời. Ví dụ: đổi kịch bản nhưng giọng đọc, video vẫn là bản cũ, và vẫn hiện "Xong".

## 2. Bố cục mới: tiến trình là trục chính
```text
┌ Header: #0001 · Thức trắng 1 đêm… · [Xem video] [Tải] [⚙ Engine & model] [⋯ Xoá]
├ Banner "Bước tiếp theo" (giữ, ngắn gọn)
├ TIẾN TRÌNH — 9 ô bấm được (ô đang chọn có viền), mỗi ô: trạng thái · engine/model · "lỗi thời" nếu có
└ CHI TIẾT BƯỚC ĐANG CHỌN
    ├ Tiêu đề bước · trạng thái · làm bởi (Claude/Local-AI/Máy/Bạn) · lúc nào · phiên bản (v3 ▾)
    ├ [Xem]  [Sửa]  [Làm lại bằng model…]  [Duyệt]  [Lịch sử]      ← chỉ hiện nút hợp lệ
    ├ Nội dung: chế độ Xem = panel hiện có; chế độ Sửa = form của bước (mục 4)
    └ Công cụ riêng của bước (đưa từ khối "Công cụ" vào đúng chỗ)
```
- Mở job thì chọn sẵn bước đang chờ / đang chạy / bước tiếp theo. URL: `#/videos/0001?step=script`.
- Bỏ khối "Công cụ" và 6 tab:
  - nội dung tab → panel "Xem" của bước tương ứng;
  - Nhật ký → nút trong header;
  - Engine & model → hộp thoại ⚙.
- **Hành động** (duyệt / chọn góc / góp ý) nằm trong chi tiết bước đang chờ duyệt.

| Bước | Xem (có sẵn → chuyển vào) | Công cụ của bước (chuyển từ "Công cụ") |
|---|---|---|
| Brief | Tổng quan › Brief | Nhân vật cố định |
| Research | Tổng quan › Research | Làm lại bằng model |
| Góc video | Tổng quan › Góc video | Chọn góc (đang ở Hành động) |
| Kịch bản | tab Kịch bản | Làm lại bằng model + góp ý |
| Cảnh | tab Cảnh | Làm lại ảnh đã chọn (đang ở tab Cảnh), nhân vật |
| Giọng · ảnh · nhạc | tab Giọng · ảnh · nhạc | Tạo / làm lại theo phần, đổi nhạc, Giải phóng VRAM |
| Dựng · Render | video + báo cáo QA | Render / Xem thử 15s |
| Caption | tab Caption | Sao chép caption |

## 3. Sửa một bước thì các bước sau thành "chưa làm"

### 3.1 Phụ thuộc (từ `pipelines/shorts-viral.yaml` → `inputs`)
```text
brief → research → proposal → script → scene_plan → assets → edit → compose → package
                     └───────────────┘      │            ↑ (giọng đọc lấy từ script)
                 package cần script + research ┘
```

### 3.2 Bảng ảnh hưởng (sửa bước X → bước nào "chưa làm", file nào phải làm lại)
| Sửa | Bước thành "chưa làm" | File cũ |
|---|---|---|
| Brief | research → package (tất cả) | lưu phiên bản, không xoá |
| Research | proposal → package | như trên |
| Góc video (đổi góc / hook) | script → package | như trên |
| **Kịch bản — đổi số đoạn / thứ tự** | scene_plan, assets, edit, compose, package | giọng đọc + ảnh cũ chuyển vào phiên bản cũ |
| **Kịch bản — chỉ sửa chữ** (cùng đoạn) | assets (*chỉ giọng đọc*), edit, compose, package. **Cảnh + ảnh giữ nguyên** | chỉ giọng đọc của đoạn đã sửa phải làm lại |
| Cảnh | assets (*chỉ ảnh của cảnh đã đổi prompt / loại*), edit, compose, package | ảnh cảnh không đổi được giữ |
| Giọng · ảnh · nhạc (làm lại ảnh / nhạc) | edit, compose, package | như hiện nay (làm lại → duyệt lại) |
| Dựng / Render | package | — |
| Caption | — | — |

"Chưa làm" chính xác tới **từng file**:
- giọng: theo `section.id` + hash của narration;
- ảnh: theo `scene.id` + hash của prompt / visual_type / nhân vật.

Nhờ vậy *Tạo phần còn thiếu* chỉ làm lại đúng phần lỗi thời (tiết kiệm ~5 phút/ảnh).

### 3.3 Luồng khi bấm Lưu
1. **Kiểm tra** bằng `PUT …?dry_run=1`:
   - schema của bước (sai thì không lưu, chỉ rõ trường);
   - QA kịch bản (điểm, lỗi chặn): **cảnh báo**, không chặn;
   - bảng ảnh hưởng thật của lần sửa này.
2. **Hộp xác nhận** liệt kê:
   - "Các bước sẽ thành *chưa làm*: Giọng đọc (3/9 đoạn), Dựng, Render, Caption";
   - "Video cũ `final.mp4` được giữ ở phiên bản cũ".
3. **Lưu:**
   - artifact mới (bản cũ → `versions/<bước>/<thời điểm>/`);
   - checkpoint bước X = `completed`, `approved_by: human`, `feedback: "sửa tay trên UI"`, `engines.json` = "Bạn";
   - các bước sau → **chưa làm** (checkpoint cũ chuyển vào `history/` như hiện nay, qua hàm mới `checkpoint.reset()`, không ghi tay);
   - file lỗi thời → `versions/`.
4. **Không tự chạy tiếp.** Banner hiện "Bước tiếp theo: Giọng · ảnh · nhạc (3 đoạn giọng cần làm lại)" + nút làm luôn. Job LINE thì có nút *Chạy tiếp*.

### 3.4 Phiên bản & hoàn tác
- Mỗi lần lưu (tay hoặc model làm lại) tạo một bản trong `projects/<job>/versions/<bước>/<ts>/` (artifact + file media lỗi thời kèm theo).
- Nút **Lịch sử** của bước: danh sách phiên bản (ai làm, lúc nào, điểm QA). Có **Xem khác biệt** (so chữ từng đoạn) và **Khôi phục**. Khôi phục cũng đi qua bảng ảnh hưởng như một lần sửa.

### 3.5 Khoá
- Không sửa khi runner hoặc một tác vụ nền đang chạy job đó (409, như các tác vụ hiện nay).
- Job LINE đang chờ duyệt: sửa được. Lưu = duyệt bước đó + các bước sau "chưa làm".

## 4. Form sửa từng bước
| Bước | Sửa được gì | Trợ giúp ngay trên form |
|---|---|---|
| **Kịch bản** (ưu tiên 1) | Mỗi đoạn: lời đọc, chữ trên màn hình, phụ đề, nguồn (fact id); thêm / xoá / đổi thứ tự đoạn; tiêu đề | Đếm âm tiết so với ngân sách (≈ giây), cảnh báo đoạn quá dài/ngắn, **Chấm QA** (nút, dùng `qa_script` hiện có), fact id phải có trong research |
| **Cảnh** (ưu tiên 2) | Mỗi cảnh: loại (ảnh AI / thẻ chữ / stock), mô tả, prompt, góc máy, chuyển động, chữ nổi bật; thêm/xoá cảnh; style bible | Ảnh hiện tại cạnh prompt; tỉ lệ cảnh ảnh AI (≥ `scene_ai_image_min`); có nhân vật An hay không; cảnh nào đổi → "ảnh sẽ làm lại" |
| **Caption** | Từng nền tảng: caption, hashtag | Đếm ký tự theo giới hạn nền tảng |
| **Brief** | Chủ đề, đối tượng, độ dài, mục tiêu, giọng điệu, nền tảng | — |
| **Research** | Từng fact: nội dung, nguồn (URL `http(s)`), ghi chú; xoá fact | Cảnh báo fact đang được kịch bản dùng |
| **Góc video** | Chọn góc, sửa tiêu đề / hook của góc | — |
| Giọng · ảnh · nhạc | Không sửa tay. Dùng công cụ: làm lại phần / cảnh, đổi nhạc, đổi giọng | — |
| Dựng / Render | Không sửa tay. Render lại / xem thử | — |

Form dùng component chung `StepEditor`: danh sách mục, thêm / xoá / kéo thả, mỗi trường validate theo schema. Riêng Kịch bản và Cảnh có panel phụ trợ.

## 5. Thay đổi kỹ thuật
**Backend (AI-film):**
- `studio/checkpoint.py`: thêm `reset(job, stage, reason)` (archive vào `history/`, trạng thái về chưa làm). Đây vẫn là lối duy nhất ghi checkpoint.
- `studio/invalidate.py` (mới):
  - `impact(job, stage, new_artifact) → [{stage, reason, files}]` dựa trên bảng 3.2 và hash đoạn/cảnh;
  - `apply(job, stage, new_artifact, by="human")`.
- `studio/versions.py` (mới): `save(job, stage, files)`, `list(job, stage)`, `restore(job, stage, version)`.
- Hash để biết file media lỗi thời:
  - `assets/voice/timings.json` + `assets/images/index.json` ghi hash narration/prompt lúc tạo;
  - `tts.py` / `images.py` bỏ qua file còn hợp lệ, làm lại file lệch hash (thay cho `--force` toàn bộ).
- **API:**
  - `GET /api/jobs/{id}/steps/{stage}`: nội dung, trạng thái, phiên bản, có sửa được không, vì sao;
  - `PUT /api/jobs/{id}/steps/{stage}[?dry_run=1]`: validate + bảng ảnh hưởng / lưu;
  - `GET …/versions`, `POST …/versions/{v}/restore`.

  Job runner sau khi sửa: cập nhật store về bước kế tiếp (đi qua `Runner.handle`, như resume).

**UI:**
- `JobDrawer` viết lại theo bố cục mục 2.
- `PipelineSteps` bấm được, có trạng thái "lỗi thời".
- `StepPanel` (xem / sửa / làm lại / duyệt / lịch sử).
- Editor: `ScriptEditor`, `ScenePlanEditor`, `CaptionEditor`, `BriefEditor`, `ResearchEditor`.
- `ImpactDialog` (hộp xác nhận).
- `VersionList` + so khác biệt chữ.

**Test:**
- bảng ảnh hưởng (từng hàng ở 3.2);
- reset / phiên bản / khôi phục;
- chỉ làm lại đúng giọng/ảnh lệch hash;
- khoá khi đang chạy;
- schema sai → không lưu;
- UI unit cho editor + hộp xác nhận.

## 6. Thứ tự làm
| Đợt | Việc | Dùng được ngay |
|---|---|---|
| **E1 ✅** | Bố cục mới: tiến trình bấm được + chi tiết bước (chế độ Xem + công cụ chuyển vào đúng bước), bỏ khối Công cụ / tab | Dễ dùng hơn, chưa sửa tay |
| **E2 ✅** | Backend: `checkpoint.reset`, `versions`, `invalidate.impact/apply`, API steps (dry-run + lưu + khôi phục) + test | — |
| **E3 ✅** | Sửa **Kịch bản** + hộp ảnh hưởng + hash giọng đọc (chỉ làm lại đoạn đã sửa) | Ý tưởng chính: sửa kịch bản → các bước sau "chưa làm" |
| **E4 ✅** | Sửa **Cảnh** + hash ảnh (chỉ làm lại cảnh đã đổi) | |
| **E5 ✅** | Sửa Caption, Brief, Research, Góc video + Lịch sử / khôi phục trên UI | |

## 7. Đã chốt (2026-11-22)
1. **Sửa tay KHÔNG tự thành bản chính — mô hình Bản nháp / Bản phát hành:**
   - Job đã xong (vd 0001) là **bản phát hành v1** (video, caption, mọi artifact).
   - Bấm *Sửa* / *Làm lại* trên job đã phát hành → mở **bản nháp v2**. Trước đó, bản phát hành được chụp nguyên vào `projects/<job>/releases/v1/`.
   - Video và caption v1 vẫn xem / tải / đăng được trong lúc làm nháp.
   - Trong nháp, lưu một bước = bước đó xong (nháp), các bước sau thành "chưa làm" (mục 3). Không cần duyệt từng bước sửa tay.
   - Làm hết các bước nháp → bấm **Duyệt & phát hành** → nháp thành **bản phát hành v2** (chụp vào `releases/v2/`, đánh dấu bản hiện hành).
   - **Huỷ nháp** → khôi phục nguyên `releases/v1/`.
   - Job chưa từng xong thì chưa có bản phát hành; vẫn duyệt theo cổng như hiện nay.
2. Lưu xong **không** tự chạy các bước sau (hiện "Bước tiếp theo" + nút làm luôn).
3. Sửa chữ kịch bản cùng số đoạn → **giữ Cảnh + ảnh**, chỉ làm lại giọng của đoạn đã sửa.
4. Job LINE **sửa được** khi runner không đang chạy job đó. Lưu xong bấm *Chạy tiếp*. LINE chỉ báo khi bản nháp được phát hành.

Ảnh hưởng tới kế hoạch: E2 thêm `studio/releases.py` (`snapshot`, `open_draft`, `publish`, `discard`) và API `POST /api/jobs/{id}/draft` · `…/publish` · `…/discard`. UI có nhãn **Bản phát hành v1 · Bản nháp v2** ở header, video phát hành luôn mở được.

## 8. E1 đã làm (2026-11-22)
- `components/job/StepPanel.js`: chi tiết 1 bước, gồm
  - tên + mục đích bước, trạng thái, engine/model, lúc nào, ghi chú / lý do lỗi;
  - **khung duyệt** (chọn góc / duyệt / góp ý / làm lại) chỉ ở bước đang chờ;
  - nội dung (panel tách từ tab cũ: `BriefPanel`, `ResearchPanel`, `ProposalPanel`, `ScriptPanel`, `ScenesPanel`, `MediaPanel`, `RenderPanel`, `CaptionPanel`);
  - công cụ đúng bước: `CreativeTool` (làm lại bước đó bằng model, có góp ý + model), `CharacterTool` (Brief, Cảnh), `AssetsTool`, `RenderTool` (Dựng, Render).
- `PipelineSteps`: mỗi ô là nút (`data-action="select-step"`, Enter / Space), ô đang chọn có viền.
- `JobDrawer`:
  - header có Xem video / Tải / Caption / Contact sheet / **Nhật ký** (hộp thoại) + hành động job (Chạy tiếp / Giao cho runner / Huỷ / Xoá);
  - thân: Bước tiếp theo → Tiến trình → chi tiết bước → ⚙ Engine & model (gập);
  - bỏ khối Hành động, Công cụ và 6 tab.
- Bước mở sẵn: đang chờ / đang chạy / bước tiếp theo; job xong → Render (video).
- Link `#/videos/<id>?step=script`; link cũ `?tab=scenes|media|captions|script|overview` vẫn mở đúng bước.
- Chưa có: sửa tay, bản nháp / phát hành (E2+).

## 9. E2 đã làm (2026-11-22)
- `studio/checkpoint.py` → `reset(job, stage, reason)`: bước về "chưa làm", checkpoint cũ vào `history/<stage>-<ts>-reset.json`.
- `studio/versions.py`: phiên bản của 1 bước ở `versions/<stage>/<id>/` (+ `meta.json`). Media lỗi thời được **chuyển** vào `versions/_stale-<bước>/` để công cụ làm lại.
- `studio/releases.py` (`release.json`, `releases/v<n>/`):
  - `ensure_release` (job xong trước đây → v1), `open_draft`, `publish` (chỉ khi mọi bước xong), `discard` (khôi phục nguyên bản phát hành, nháp vào `versions/_draft`);
  - khôi phục chép lại cả `checkpoint_*.json` của bản phát hành — ngoại lệ duy nhất của quy tắc "chỉ ghi checkpoint qua checkpoint.py".
- `studio/invalidate.py`:
  - `impact` / `before_change` / `after_change`, bảng mục 3.2;
  - sửa chữ kịch bản cùng đoạn = `text` (giữ Cảnh + ảnh);
  - media lỗi thời làm lại **theo cả thư mục** (giọng / ảnh). Theo từng đoạn / từng cảnh bằng hash là E3 / E4.
- `gateway/steps.py`: `preview` (dry run: schema, ảnh hưởng, QA kịch bản), `save`, `restore`. Bước sửa tay → `completed`, `approved_by: human`, `engines.json` = `human`.
- **Làm lại bằng model** (`stage.sh run` / nút *Làm lại*) trên bước đã có cũng đi qua `before_change` / `after_change`: giữ bản cũ, mở nháp nếu đã phát hành, các bước sau thành "chưa làm".
- **API:**
  - `GET /api/jobs/{id}/steps/{stage}/impact`;
  - `PUT /api/jobs/{id}/steps/{stage}` (`dry_run`);
  - `GET …/versions`, `POST …/versions/{v}/restore`;
  - `POST /api/jobs/{id}/draft | publish | discard`;
  - `job_detail.release` + `stages[].versions`, `job_card.release`.

  Job runner bị đổi → `paused` (`draft_edit`) ở bước đầu chưa làm, chờ *Chạy tiếp*.
- **UI:**
  - header có **Bản phát hành vN** / **Bản nháp vN** (còn bước nào, *Xem vN*, **Duyệt & phát hành**, **Huỷ nháp**);
  - thẻ video có nhãn `vN` / `Nháp vN`;
  - nút *Làm lại* hỏi trước ("các bước sau sẽ thành chưa làm…, mở bản nháp v2");
  - **Lịch sử (n)** của bước → khôi phục;
  - nhãn "Bạn sửa".
- Chưa có: form sửa tay (E3 Kịch bản, E4 Cảnh, E5 còn lại). API lưu đã sẵn. Runner (LINE "sửa #id …") chưa đi qua bản nháp.

## 10. E3 đã làm (2026-11-22)
- **Sửa tay Kịch bản** (`components/job/ScriptEditor.js`): bước Kịch bản → **Sửa tay**.
  - Mỗi đoạn: mã, loại, ⚡ nhịp tò mò, lời đọc, phụ đề, chữ trên hình, nguồn (gợi ý id fact của research).
  - Thêm (trước CTA) / xoá / lên / xuống.
  - Đếm âm tiết → giây theo `tts.syllables_per_s`, tổng so với độ dài mục tiêu (lệch > 15% thì cảnh báo).
  - **Kiểm tra** = dry run: QA kịch bản + bước nào thành "chưa làm" + đoạn giọng nào làm lại.
  - **Lưu…** hỏi xác nhận đúng những điều đó rồi lưu (`PUT /api/jobs/{id}/steps/script`). Esc không đóng bảng khi đang sửa.
- **Giọng đọc chỉ làm lại đoạn đã đổi:**
  - `studio/tools/tts.py` ghi `hash` (engine + giọng + lời đọc) cho từng đoạn trong `timings.json` và chỉ đọc lại đoạn thiếu / lệch hash. Đổi giọng ở Kho giọng cũng tự đọc lại, không cần `--force`. `timings.json` cũ chưa có hash thì dùng lại file như trước.
  - `invalidate`: sửa chữ cùng các đoạn → chỉ chuyển `assets/voice/<đoạn>.wav` của đoạn có lời đổi. `impact.voice_sections` cho UI.
- Bước đã về "chưa làm" không còn hiện nhãn "ai làm" cũ.
- Đã thử trên bản sao job 0001: sửa lời đoạn `curiosity`.
  - Dry run báo đúng QA 98, 4 bước thành chưa làm, mở nháp v3.
  - Lưu xong chỉ `curiosity.wav` bị chuyển đi; 9 đoạn giọng khác và 6 ảnh giữ nguyên.

## 11. E4 đã làm (2026-11-22)
- **Sửa tay Cảnh** (`components/job/ScenePlanEditor.js`): bước Cảnh → **Sửa tay**.
  - Style bible (phong cách, bảng màu).
  - Mỗi cảnh: ảnh hiện tại cạnh prompt, mã `s01`…, loại (Ảnh AI / Thẻ chữ / stock / video AI), đoạn kịch bản, mô tả, **prompt**, góc máy, chuyển động, chữ nổi bật.
  - Thêm / xoá / đổi thứ tự.
  - Đếm ngay: tỉ lệ cảnh ảnh AI so với `line.scene_ai_image_min`, số cảnh có nhân vật. Nhãn **↻ sẽ vẽ lại / giữ ảnh** từng cảnh.
  - Kiểm tra / Lưu như Kịch bản.
- **Ảnh chỉ vẽ lại cảnh đã đổi:**
  - `studio/tools/images.py` ghi `assets/images/index.json` (`hash` của prompt + seed + model + kích thước + ảnh tham chiếu + LoRA) sau mỗi ảnh, và vẽ lại cảnh có hash lệch. Đổi nhân vật / export LoRA mới cũng tự vẽ lại cảnh có nhân vật.
  - Ảnh có từ trước khi có index thì được nhận luôn, coi như đúng với prompt hiện tại.
- **`invalidate` cho Cảnh:**
  - chỉ đổi mô tả / góc máy / chuyển động / chữ nổi bật → `motion`: Giọng · ảnh · nhạc **giữ nguyên**, chỉ Dựng → Render → Caption thành chưa làm;
  - đổi prompt / loại / thêm cảnh → chỉ ảnh của cảnh đó (`impact.image_scenes`) bị chuyển vào `versions/`.
- `GET /api/jobs/{id}` trả đủ mọi trường của cảnh (cho trình sửa) + `ai_image_min`.
- Đã thử trên bản sao job 0001: đổi prompt cảnh `s03` → chỉ `s03.png` bị chuyển đi, 5 ảnh khác giữ.

## 12. E5 đã làm (2026-11-22)
- **Sửa tay 4 bước còn lại** (`components/job/MoreEditors.js`):
  - **Brief**: chủ đề, đối tượng, độ dài, nền tảng, mục tiêu, giọng điệu, ràng buộc, link tham khảo.
  - **Research**: từng fact (nội dung, chi tiết, caveat, loại bằng chứng, nguồn + link `http(s)`, cỡ mẫu, con số, hợp đoạn); fact kịch bản đang dùng có nhãn; danh sách "không được nói". Các góc giữ nguyên.
  - **Góc video**: các góc (tên, hook, fact), chọn góc, kế hoạch sản xuất. Lưu = duyệt luôn (`approval: approved`, chủ studio (UI)); góc chọn phải có trong danh sách.
  - **Caption**: Markdown, đếm ký tự + hashtag.
- **So sánh phiên bản**: Lịch sử của bước → **So sánh** = khác biệt từng dòng giữa phiên bản cũ và bản hiện tại (`util/diff.js`; JSON được định dạng trước khi so).
- Link mở thẳng trình sửa: `#/videos/<id>?step=<bước>&edit=1`.
- Đổi bước nào thì các bước sau thành "chưa làm" theo bảng mục 3.2. Trong cùng một bản nháp, sửa nhiều bước vẫn là **một** bản nháp.

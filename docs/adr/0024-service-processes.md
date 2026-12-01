# ADR-0024: Tách service thành tiến trình riêng (G5) — RPC nội bộ qua port, gateway giám sát tiến trình con

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (cụ thể hoá ADR-0006, ADR-0018 §2, ADR-0019 §4) · **mục 5 (activity Temporal của media từ G5.7) thay bởi ADR-0028** (sang G8)

## Bối cảnh
PLAN G5 yêu cầu: mỗi service một tiến trình riêng, có kho riêng, worker riêng, healthcheck, test contract hai phía,
được `run.sh` khởi động, và P-1…P-5 vẫn xanh. Thứ tự: catalog → notify + edge → qa → publish → creative → beat → media.

Những gì đã có sau G3 / G4:
- Mọi lời gọi giữa service đi qua port (`libs/common/ports.py`, bảng duy nhất service → adapter). Adapter hiện là
  in-process. ADR-0018 đã định rằng G5 chỉ đổi bảng này, người gọi không đổi.
- ADR-0006: lệnh qua Temporal activity, truy vấn qua REST nội bộ có token service.

Thực tế lời gọi port hiện nay:
- Phần lớn được gọi **đồng bộ từ bên trong một activity** (code runner: `step_creative` gọi `ports.qa()`,
  `ports.catalog()`…). Temporal không cho một activity gọi activity khác. Đưa các lời gọi đó thành activity thì phải
  viết lại `Runner` thành workflow theo từng lời gọi, tức là đổi logic, trái nguyên tắc 1:1.
- Port `catalog` có 10 phương thức, đều là đọc hoặc tính toán, cộng một lệnh ghi (`channel_set_default`).
- `run.sh` → `scripts/dev.sh` → một tiến trình `services.bff.serve`. Hai file này là tài sản tĩnh khớp nguồn.

## Quyết định
1. **Mỗi service một tiến trình:** `python -m services.<svc>.serve --port <p>`.
   - Chạy FastAPI trên `127.0.0.1` (không bao giờ ra LAN hay cổng public).
   - `GET /healthz` trả trạng thái, version và kho dữ liệu của service.
   - `POST /rpc/<phương thức>` cho mỗi phương thức của port, đúng tên và tham số như `Protocol`
     (`libs/contracts/ports/<svc>.py`). Phía service gọi chính adapter in-process hiện có, nên logic không đổi.
   - Header `X-Duti-Service-Token`: token ngẫu nhiên mỗi lần gateway khởi động, truyền qua env. Thiếu hoặc sai → 401.
2. **Adapter từ xa dùng chung:** `libs/common/rpc.py` `RemoteAdapter(svc)`.
   - Hiện thực `Protocol` của port bằng HTTP đồng bộ (`httpx`, timeout theo từng phương thức).
   - Tham số và kết quả là JSON. `Path` mã hoá có kiểu (`{"$path": "…"}`).
   - Lỗi nghiệp vụ (`ValueError`…) trả về cùng lớp và cùng thông báo. Service không trả lời → `ServiceUnavailable`
     kèm tên service, **không âm thầm chạy in-process**.
3. **Bật từng service bằng cấu hình:** `config/services.yaml`.
   - Ví dụ: `remote: [catalog]`. Bảng `ports.ADAPTERS` chọn in-process hay `RemoteAdapter` theo danh sách này.
   - Mặc định của mỗi service đổi sang `remote` trong chính PR tách service đó, sau khi P-1…P-5 xanh. Tới lúc đó, bỏ
     service khỏi danh sách là quay về in-process.
4. **Ai khởi động: gateway giám sát (supervisor),** không sửa `run.sh` / `dev.sh`.
   - Composition root (`services/edge/app.py`, ADR-0019) bật mỗi service `remote` thành tiến trình con khi khởi động.
   - Nó chờ `/healthz` (tối đa 30 s), khởi động lại tiến trình nếu chết (tối đa 3 lần trong 5 phút, sau đó báo lỗi ở
     UI → Trạng thái và log), và tắt cả nhóm khi gateway dừng.
   - Lệnh của người dùng vẫn là một: `./run.sh`.
   - Ở `hosted` (ADR-0015), mỗi service là một ECS task riêng, gọi nhau qua service discovery với cùng `RemoteAdapter`;
     không có supervisor.
5. **Lệnh và truy vấn (cụ thể hoá ADR-0006):**
   - Lời gọi port từ bên trong code của runner hay một activity đi qua RPC đồng bộ (mục 1–2), cho cả lệnh lẫn truy vấn.
   - Temporal activity trên queue riêng của service (`svc-<tên>`) chỉ dùng khi **workflow** gọi thẳng service. Việc
     này bắt đầu từ G5.7 (media: `step_assets` / `step_compose` chạy ở worker media, cùng `gpu-lock` trên Temporal,
     ADR-0023).
   - Ghi trạng thái vẫn chỉ qua orchestrator (quy tắc 7).
6. **Kho riêng:** mỗi service chỉ mở kho của mình qua `repo.py` (ADR-0021). Catalog sở hữu `library/channels/`,
   `library/learnings.md` và thư viện nhạc.
   - Read model trong `libs/contracts` (đọc hồ sơ kênh của job…) vẫn đọc file ở `local`: ADR-0018 cho phép, và mọi
     tiến trình chung một ổ đĩa.
   - Ở `hosted`, read model chuyển sang gọi `/rpc` của service sở hữu (G8).
7. **Test cho mỗi service tách:**
   - **Contract hai phía:** bộ test của port chạy hai lần, một lần in-process và một lần qua `RemoteAdapter` với tiến
     trình service thật trên cổng ngẫu nhiên. Hai kết quả phải giống nhau.
   - **Bảo mật:** sai token → 401; RPC không nghe trên địa chỉ khác `127.0.0.1`.
   - **Supervisor:** service chết thì gateway bật lại; tắt gateway thì không còn tiến trình con.
   - **Golden:** P-2 / P-4 phát lại với service đó ở chế độ `remote`.
8. **G5.1 = catalog**, theo đúng các mục trên. Mỗi service tiếp theo là một PR, cộng một dòng parity trong inventory.

## Hệ quả
- **Được:**
  - mỗi service chạy, chết và khởi động lại riêng; có healthcheck;
  - G8 (hosted) dùng lại cùng adapter;
  - người dùng vẫn chỉ chạy một lệnh;
  - logic không đổi (phía service gọi adapter in-process cũ).
- **Phải trả:**
  - mỗi lời gọi port thêm một vòng HTTP local (khoảng 1–5 ms), không đáng kể so với các bước tính bằng giây hay phút;
  - gateway thêm phần giám sát tiến trình;
  - tham số `Path` chỉ đúng khi các service chung một máy. Ở `hosted`, phải chuyển sang ArtifactStore (G8).
- **Không đổi:** `/api/*`, tin LINE, Temporal workflow, `run.sh` / `dev.sh`.

## Phương án đã cân nhắc
- **A (đề xuất).** RPC đồng bộ qua port + supervisor trong gateway, như trên.
- **B.** Mọi lệnh giữa service là Temporal activity (đúng chữ của ADR-0006).
  - Nhược điểm: các lời gọi nằm trong activity không gọi được activity khác; phải viết lại runner thành workflow theo
    từng lời gọi, tức là đổi logic và P-4 dễ vỡ.
- **C.** Mỗi service do `run.sh` / `dev.sh` bật riêng (sửa script).
  - Nhược điểm: hai script tĩnh khớp nguồn phải thêm bản vá; người dùng thấy nhiều cửa sổ hay log; gateway không biết
    service nào đã chết.
- **D.** Docker compose cho mọi service ở `local`.
  - Nhược điểm: worker GPU / MLX phải native (quy tắc 4.7); chạy Docker trên Mac nặng; trái ADR-0002 / 0011 về
    profile `local`.

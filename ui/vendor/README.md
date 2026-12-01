# ui/vendor — thư viện bên thứ ba, phục vụ từ chính gateway

Trước đây `ui/index.html` tải 2 script này từ CDN, không có SRI. Vì UI chạy cùng origin với cookie token của `/api`,
một CDN bị chiếm sẽ có toàn quyền API. Không thêm SRI được vì `cdn.tailwindcss.com` không trả header CORS
(`Access-Control-Allow-Origin`), nên trình duyệt sẽ chặn luôn script nếu có `integrity`. Vì vậy bản đúng phiên bản được
chép vào đây. Không có bước build (AGENTS.md quy tắc 7). UI vẫn chạy được khi mất mạng.

| File | Nguồn | License | sha384 (lúc chép, 2026-11-23) |
|---|---|---|---|
| `tailwindcss-play-3.4.16.js` | https://cdn.tailwindcss.com/3.4.16 | MIT (Tailwind Labs) | `mS5Uq7sE90lgbBDN8xgf34ibEgbZo4gB3tfLY40ZRle+M188BQw8onzNHg6GUZaA` |
| `lucide-0.469.0.min.js` | https://unpkg.com/lucide@0.469.0/dist/umd/lucide.min.js | ISC (Lucide) | `hJnF5AwidE18GSWTAGHv3ByzzvfNZ1Tcx5y1UUV3WkauuMCEzBJBMSwSt/PUPXnM` |

Nâng phiên bản: tải file mới, kiểm tra hash, đổi tên file và sửa `ui/index.html` + bảng này.
Kiểm hash: `openssl dgst -sha384 -binary <file> | openssl base64 -A`

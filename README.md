# DangVideoTuDong — YouTube Auto Publisher

Hệ thống đăng video YouTube tự động đa kênh, chạy local trên Windows, dashboard tiếng Việt, hàng đợi bền vững và đặt lịch theo giờ Việt Nam.

> **Trạng thái hiện tại (2026-12-12):** Phase 0–2 xong phần code; **đã upload video private thật lên kênh YouTube**
> (video ID `RmU_zpoK55c`, kênh WIND) — Gate Phase 1 **ĐẠT**, bằng chứng ở [`docs/test-report.md`](docs/test-report.md).
> Phase 3 đã có code (Drive, ASR, AI metadata, ffmpeg) nhưng chưa test với Drive thật và API key thật.
> 22 unit test pass, `npm run build` OK.
>
> **Cổng đang dùng:** backend `8010`, dashboard `5280` (đổi được trong `.env`; máy này `8000`/`5173` đã bị ứng dụng khác chiếm).
> Chế độ gọi YouTube: `YOUTUBE_API_MODE=direct` (Python Data API v3, không cần binary Go).

---

## Repository này có gì

```text
.
├── YOUTUBE_AUTO_PUBLISHER_PLAN.md     # Đặc tả gốc (không sửa)
├── docs/
│   ├── architecture.md                # Kiến trúc + bảng năng lực + giới hạn
│   ├── upstream-audit.md              # Audit source 2 repo, commit, bug, license
│   ├── oauth-setup.md                 # Google Cloud, scope, luồng callback, đa kênh
│   ├── data-model.md                  # Schema DB, trạng thái, idempotency
│   ├── troubleshooting.md             # Lỗi thật + cách sửa
│   ├── roadmap.md                     # Phase 0–4 và gate
│   └── decisions/
│       ├── ADR-001-mcp-adapter-vs-direct-api.md
│       └── ADR-002-token-storage.md
└── external/                          # 2 repo upstream (không commit)
    ├── youtube-publisher/             # fe5555d
    └── youtube-uploader-mcp/          # v0.3.1 / 985d80f
```

## Đọc theo thứ tự

1. `YOUTUBE_AUTO_PUBLISHER_PLAN.md` — yêu cầu gốc.
2. `docs/upstream-audit.md` — cái gì **thực sự** có trong 2 repo (khác README của họ ở đâu).
3. `docs/architecture.md` — thiết kế và giới hạn phải sống chung.
4. `docs/oauth-setup.md` — trước khi bấm "Kết nối kênh".
5. `docs/roadmap.md` — làm gì tiếp.

## Sự thật quan trọng nhất

Ba điều dưới đây khác với giả định trong plan gốc, và thay đổi cách thiết kế:

1. **`upload_video` không trả video ID ngay.** Sau 30 giây nó trả `{"status":"running","job_key":"..."}` và bạn phải poll `check_job_status`.
2. **Upload bị huỷ cứng sau 10 phút.** Video lớn hoặc mạng chậm sẽ fail; phải ước lượng trước.
3. **MCP không có progress %, không cancel, không sửa title/description sau upload.** Mọi metadata phải chốt trước khi upload.

Ngoài ra: MCP lưu token YouTube **plaintext** trong file, và luồng OAuth của nó dùng `state` cố định (không chống CSRF) — backend phải tự bù.

## Upstream đã ghim

| Repo | Commit | Ghi chú |
|---|---|---|
| `smixs/youtube-publisher` | `fe5555df3740d6796dc35603cc2699821cb3e5ba` | MIT, chỉ dùng làm tham chiếu |
| `anwerj/youtube-uploader-mcp` | `985d80f9dc717671155415ba6fde7b362af1c216` = tag `v0.3.1` | MIT, binary Windows prebuilt khớp source |

```powershell
git -c http.sslBackend=openssl clone https://github.com/smixs/youtube-publisher.git external/youtube-publisher
git -c http.sslBackend=openssl clone https://github.com/anwerj/youtube-uploader-mcp.git external/youtube-uploader-mcp
git -C external/youtube-publisher checkout fe5555df3740d6796dc35603cc2699821cb3e5ba
git -C external/youtube-uploader-mcp checkout 985d80f9dc717671155415ba6fde7b362af1c216
```

## Môi trường máy hiện tại

| Công cụ | Trạng thái |
|---|---|
| Python 3.12.0 | có |
| Node 24.16.0 / npm 11.13.0 | có |
| git | có (cần `http.sslBackend=openssl` để clone) |
| Go | **chưa có** — không cần nếu dùng `YOUTUBE_API_MODE=direct`; chỉ cần khi build MCP từ source |
| ffmpeg / ffprobe | **có** (ffmpeg 9.1, cài bằng `winget install Gyan.FFmpeg`) |
| Google OAuth client | **có** — kênh WIND đã kết nối, token ở `storage/mcp/token_<channel_id>.json` |
| API key AI/ASR | **chưa có** — hệ thống vẫn chạy ở chế độ thủ công |

## Chạy hệ thống

```powershell
.\scripts\start_windows.bat          # đọc PORT / FRONTEND_PORT từ .env
# hoặc chạy tay:
$env:PYTHONPATH="backend"; python -m uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload
cd frontend; npm run dev             # http://localhost:5280
```

Kiểm tra sức khoẻ: `http://127.0.0.1:8010/api/health` (báo cả `ffmpeg_available`, `asr_configured`, `llm_configured`).

Trang công khai (phục vụ Google OAuth verification, HTML tĩnh, không cần đăng nhập):

| Trang | Local | Production |
|---|---|---|
| Home | `http://localhost:5280/landing.html` | https://you-tube-auto-publisher.vercel.app/ |
| Privacy Policy | `http://localhost:5280/privacy` | https://you-tube-auto-publisher.vercel.app/privacy |
| Terms of Service | `http://localhost:5280/terms` | https://you-tube-auto-publisher.vercel.app/terms |

Nguồn: `frontend/public/landing.html`, `frontend/public/privacy/index.html`, `frontend/public/terms/index.html`.
Rewrite trên Vercel: `frontend/vercel.json` (Root Directory phải là `frontend`).

## Bước tiếp theo

Đã xong: Gate Phase 1 (upload private thật), queue chạy thật, ffmpeg, cổng/proxy.

Còn lại theo `docs/roadmap.md`:

1. **Drive thật** — tạo OAuth client riêng có scope `drive.readonly`, test `POST /api/videos/import-drive`.
2. **ASR/LLM thật** — điền `ASR_API_KEY` / `LLM_API_KEY` trong `.env`, test `/transcribe` và `/generate-metadata`.
3. **Lịch hẹn & retry** — test `publish_at`, ngắt mạng giữa chừng, đảm bảo không upload trùng.
4. **update_video** — thumbnail, phụ đề, playlist trên video thật.
5. **E2E UI** + chính sách backup/cleanup cho `storage/`.

## Giấy phép & ghi công

Code dự án: nội bộ (chưa chọn giấy phép). Tài liệu: nội bộ.

Upstream (MIT):

- `youtube-uploader-mcp` — Copyright (c) 2025 anwerj.
- `youtube-publisher` — Copyright (c) 2026 Serge Shima.

Giữ nguyên LICENSE tương ứng nếu phân phối lại hoặc copy code.

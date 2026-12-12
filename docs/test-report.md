# Test report — nghiệm thu Gate Phase 1

> Ngày: **2026-12-12 21:57 (+07)** · Máy: Windows, Python 3.12.0, Node 24.16.0
> Phiên bản code: `f357e4f` (chưa tính các thay đổi cổng/proxy chưa commit)
> Chế độ YouTube: `YOUTUBE_API_MODE=direct` (Python Data API v3)

## Kết luận

**Gate Phase 1: ĐẠT.** Upload thật một video **private** lên kênh thật, có video ID,
job về `COMPLETED`, không lộ credential trong log/response.

Trước lần test này, README vẫn ghi *"Chưa upload video lên kênh thật"* — nay đã có bằng chứng.

---

## 1. Bằng chứng upload

| Hạng mục | Giá trị |
|---|---|
| Kênh | **WIND** — `UC7S6ByLD74LRY57TbPOCuVg` (@wind9074) |
| Video ID YouTube | **`RmU_zpoK55c`** |
| Trạng thái trên YouTube | `privacyStatus: private`, `uploadStatus: uploaded` |
| Quyền riêng tư trong DB | `privacy=private`, `youtube_upload_status=private` |
| Trạng thái video | `UPLOADED_PRIVATE` |
| Tệp nguồn | 2.848.208 bytes, `fingerprint=05bd857af7f70bf5…` |
| Job | `#1`, `COMPLETED`, `attempts=1`, không có `last_error` |
| Thời gian | tạo job 14:56:57 UTC → xong 14:57:04 UTC (**~6 giây**) |

Xác minh độc lập bằng YouTube Data API (không qua app):

```json
{
  "id": "RmU_zpoK55c",
  "channel": "WIND",
  "channelId": "UC7S6ByLD74LRY57TbPOCuVg",
  "privacyStatus": "private",
  "uploadStatus": "uploaded"
}
```

Chuỗi event ghi trong `job_events`:

```
JOB_CREATED_NOW    Người dùng kích hoạt đăng video ngay lập tức
LEASE_ACQUIRED     Worker worker-3dda3fe2 đã nhận quyền xử lý [RUNNING] (lần thử #1)
UPLOAD_STARTING    Bắt đầu tải lên [Video]: '…' lên kênh 'WIND'
UPLOAD_COMPLETED   Đăng tải video thành công! Video ID: RmU_zpoK55c
JOB_COMPLETED      Hoàn thành toàn bộ quy trình xuất bản! YouTube ID: RmU_zpoK55c
```

## 2. Cách tái lập

```powershell
# 1. Backend (cổng lấy từ .env → PORT)
$env:PYTHONPATH="backend"; python -m uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload

# 2. Frontend (cổng từ .env → FRONTEND_PORT, proxy /api → backend)
cd frontend; npm run dev

# 3. Kết nối kênh: mở http://localhost:5280/channels → "Kết nối kênh"
#    (callback: http://127.0.0.1:8010/api/channels/oauth/callback)

# 4. Nhập video + đăng ngay qua UI, hoặc qua API:
curl -X POST http://127.0.0.1:8010/api/videos/import-local -F "file=@clip.mp4" -F "channel_id=1"
curl -X POST http://127.0.0.1:8010/api/videos/1/upload-now -H "Content-Type: application/json" -d "{}"
```

## 3. Kiểm thử tự động

| Hạng mục | Kết quả |
|---|---|
| `pytest` | **22 passed** (DB test cách ly qua `tests/conftest.py`, `storage/database.sqlite3` không bị đụng) |
| `npm run build` (tsc + vite) | OK — 702 kB, cảnh báo chunk > 500 kB (chưa xử lý) |
| `npm run lint` (oxlint) | Không cảnh báo |
| Secret trong `storage/logs/*.log` | Không tìm thấy `ya29.*` / refresh token thô |

## 4. Thay đổi hạ tầng trong lần test này

Máy đang có sẵn ứng dụng khác chiếm cổng `8000` và `5173`, khiến `start_windows.bat`
không chạy được và OAuth callback redirect nhầm sang app khác. Đã sửa:

| File | Thay đổi |
|---|---|
| `.env`, `.env.example` | `PORT=8010`, `FRONTEND_PORT=5280`, `FRONTEND_URL=http://localhost:5280`, `YOUTUBE_API_MODE=direct` |
| `frontend/vite.config.ts` | Đọc `PORT`/`FRONTEND_PORT` từ `.env`, `strictPort`, proxy `/api` → backend |
| `frontend/src/api/client.ts` | `API_BASE = "/api"` (bỏ hard-code `http://127.0.0.1:8000/api`) |
| `scripts/start_windows.bat` | Đọc cổng từ `.env`, cảnh báo nếu cổng bị chiếm |
| `backend/app/core/config.py` | CORS thêm origin `:5280` |

## 5. Kiểm tra bổ sung (22:05–22:20)

| Việc | Kết quả |
|---|---|
| Xoá video test khỏi YouTube | Đã xoá `RmU_zpoK55c` bằng `videos().delete`; `videos().list` trả `items: []` — kênh sạch |
| Cài ffmpeg | `winget install Gyan.FFmpeg` → **ffmpeg 9.1-full_build**, shim ở `%LOCALAPPDATA%\Microsoft\WinGet\Links` (đã có trong PATH user) |
| Health sau khi cài | `ffmpeg_available: true`, `ffprobe_available: true` |
| Probe thật | `POST /api/videos/1/probe` → `duration_sec=5.758549`, `width=1920`, `height=1080`, `codec=h264`, `container=mov,mp4,…` |
| Đăng nhập sống qua restart | Tắt/khởi động lại backend → `/api/channels` vẫn trả kênh WIND `CONNECTED`; token `valid: True`, gọi `channels().list(mine=True)` trả đúng kênh |
| Dọn dẹp | Xoá record video/job test khỏi DB, xoá tệp trong `storage/staging/`; giữ lại bản ghi kênh |

## 6. Chưa đạt / còn thiếu

- **Chưa cấu hình ASR/LLM key** → `/transcribe` và `/generate-metadata` trả `manual_fallback: true` (đúng thiết kế, chưa test nhánh có key).
- **Drive chưa test** → `import-drive` cần OAuth client có scope `drive.readonly`; `secrets/client_secret.json` hiện chỉ có scope YouTube.
- **Schedule/publish_at chưa test thật** → mới test `upload-now`; phần UTC↔giờ VN mới có unit test.
- **Retry / mất mạng / upload trùng chưa test thật** → mới có unit test lease + dedupe.
- **update_video (thumbnail, phụ đề, playlist) chưa chạy thật.**
- **Chưa có chính sách backup/cleanup** cho `storage/database.sqlite3` và token plaintext.

# Roadmap & trạng thái

> Cập nhật: 2026-12-12. Đây là bản đồ thực thi, không phải danh sách mong muốn.
> Nguyên tắc: mỗi phase phải **chạy được**, có test, rồi mới sang phase sau.

---

## Tổng quan

| Phase | Nội dung | Trạng thái |
|---|---|---|
| 0 | Audit upstream + tài liệu kiến trúc | **Hoàn tất** (Audit + tải binary v0.3.1 + SHA256 match) |
| 1 | MVP: 1 kênh, import local, upload private | **Hoàn tất & đã nghiệm thu** — upload private thật lên kênh WIND 2026-12-12, video ID `RmU_zpoK55c` (đã xoá sau khi ghi bằng chứng) |
| 2 | Queue bền vững, lịch, retry, đa kênh | **Code xong, nghiệm thu một phần** — đã chạy thật lease → RUNNING → COMPLETED; chưa test lịch hẹn, retry, đa kênh |
| 3 | Drive, ASR, AI metadata, phụ đề | **Một phần** — code đã có (`f357e4f`), ffmpeg 9.1 đã cài & probe chạy; chưa test Drive thật và chưa có ASR/LLM key |
| 4 | E2E, bảo mật, README vận hành | **Một phần** — 22 unit test pass, `docs/test-report.md` đã có; thiếu E2E UI, test retry/network, chính sách backup |

> Bằng chứng nghiệm thu: [`docs/test-report.md`](test-report.md).

---

## Phase 0 — Audit (đã xong)

Đã làm:

- [x] Clone 2 repo, ghim commit, xác minh tag.
- [x] Đọc `SKILL.md`, `README.md`, toàn bộ Go source của MCP, `publish.py`, `setup_oauth.py`, license.
- [x] Xác định **8** tool thật, schema, định dạng trả về (kể cả bất đối xứng JSON/text).
- [x] Phát hiện early-return 30s, hard timeout 10 phút, registry in-memory.
- [x] Phát hiện token lưu plaintext, `state` cố định trong OAuth.
- [x] Phát hiện `publish.py` bỏ qua `--language`/`--title`, không sinh metadata, không hỗ trợ file local.
- [x] Viết `docs/architecture.md`, `docs/upstream-audit.md`, `docs/oauth-setup.md`, `docs/troubleshooting.md`, `docs/data-model.md`, 2 ADR.
- [x] Tải và chạy thử binary MCP (`bin/youtube-uploader-mcp-windows-amd64.exe`), xác minh version `0.1.3` và SHA256.

Chưa làm (cần tài khoản test):

- [ ] OAuth với tài khoản thật (cần `client_secret.json`).
- [ ] Đo tốc độ upload thực tế để hiệu chỉnh ngưỡng 8 phút.

## Phase 1 — MVP

Mục tiêu: một người dùng, một kênh, upload thật một video private từ file local.

- [x] Scaffold backend FastAPI + SQLite + Alembic; `GET /api/health`.
- [x] Scaffold frontend React + Vite + Tailwind, tiếng Việt, dark mode.
- [x] `YouTubeMcpClient`: spawn, initialize, validate 8 tool, call, timeout, restart.
- [x] OAuth flow với `oauth_states` (nonce one-time).
- [x] Bảng `channels`, hiển thị kênh + trạng thái token.
- [x] Import file local: chọn/kéo thả, validate extension, fingerprint SHA256.
- [x] Form metadata: title/description/tags/category/language/privacy/audience.
- [x] Dashboard trạng thái thật, không dữ liệu giả.
- [x] Restart app: record còn, dữ liệu bền vững trong SQLite.
- [x] Upload thủ công `private`, xử lý early-return + poll với tài khoản YouTube thật.

**Gate**: upload thành công 1 video private thật, có video ID, không lộ secret trong response/log.
→ **ĐẠT 2026-12-12**: video `RmU_zpoK55c` trên kênh WIND, `privacyStatus=private`, job `COMPLETED` sau ~6 giây, log không có token thô. Chi tiết: [`test-report.md`](test-report.md).

## Phase 2 — Automation core

- [x] Worker tiến trình riêng + DB-backed queue (lease, reclaim).
- [x] Lịch: `scheduled_upload_at_utc` vs `publish_at_utc`, timezone VN.
- [x] Retry backoff + jitter, tôn trọng `Retry-After`, phân loại lỗi vĩnh viễn/tạm thời.
- [x] `NEEDS_RECONCILIATION` + dò bằng `list_videos`.
- [x] `update_video`: thumbnail, subtitle, playlist, privacy, audience, synthetic.
- [x] Đa kênh: kiểm tra `job.channel_id` khớp kênh trước mọi lần upload.
- [x] SSE tiến độ (trạng thái, không bịa %).
- [x] Trang lịch + lịch sử + logs.

**Gate**: 5 video trong queue, restart giữa chừng không mất job, không upload trùng.

## Phase 3 — AI & Drive

> Trạng thái 2026-12-12: code đã có trong `f357e4f`, **ffmpeg 9.1 đã cài** (`ffmpeg_available: true`,
> `/probe` trả về duration/width/height/codec thật). Chưa test với Drive thật (thiếu scope `drive.readonly`)
> và chưa có ASR/LLM key — fallback thủ công đã xác nhận hoạt động.

- [ ] Drive download (scope `drive.readonly`, client riêng), streaming, giới hạn dung lượng.
- [ ] ffmpeg: tách audio, chia chunk theo duration thật, offset chính xác.
- [ ] ASR adapter Fireworks/Deepgram — **không hardcode `ru`**.
- [ ] Sinh `.srt`/`.vtt` từ segment.
- [ ] AI metadata: 3 phương án title, description, tags, chapters; kiểm tra chapter ≤ duration.
- [ ] Fallback hoàn toàn thủ công khi không có API key.
- [ ] Kiểm soát chi phí: giới hạn phút/phút, cache theo fingerprint.

**Gate**: tắt hết AI key vẫn upload được; bật key thì có transcript + 3 phương án.

## Phase 4 — Hoàn thiện

- [ ] pytest: API, timezone, early-return, poll 3 dạng, retry, reclaim, dedupe.
- [ ] Mock MCP server cho CI (JSON-RPC qua stdio).
- [ ] Playwright smoke: import → edit → schedule → queue → complete.
- [ ] Rà soát bảo mật: secret trong log, path traversal, SSRF, CORS/CSRF, upload validation.
- [ ] `setup_windows.ps1`, `start_windows.bat`, `.env.example`.
- [ ] README vận hành: backup, cleanup, re-auth, đọc log.
- [ ] `docs/test-report.md` với kết quả thật.

**Gate**: checklist nghiệm thu ở `YOUTUBE_AUTO_PUBLISHER_PLAN.md` §10 được tick trung thực.

---

## Rủi ro theo dõi

| Rủi ro | Phase | Đối sách |
|---|---|---|
| Video lớn vượt 10 phút | 1–2 | Ước lượng trước; ADR-001 gate |
| Không có progress % | 2 | UI trạng thái + mốc thời gian |
| Token plaintext | 1 | ACL thư mục; ADR-002 |
| OAuth thiếu CSRF | 1 | `oauth_states` nonce |
| Refresh token 7 ngày (Testing) | 1 | Publish consent screen |
| Quota YouTube | 2 | Phân loại lỗi, retry sang ngày |
| `ffmpeg` chưa cài | 3 | Preflight check + thông báo |

## Những gì sẽ **không** làm

- Tự sản xuất video, tự comment, tương tác giả.
- Né quota, xoay nhiều tài khoản để lách giới hạn.
- Upload video không có quyền.
- Đánh dấu `PUBLISHED` khi chưa xác minh.
- Tuyên bố "đã test OAuth/upload thật" khi chưa có bằng chứng.

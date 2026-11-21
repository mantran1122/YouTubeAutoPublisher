# TÀI KHOẢN VÀ THÔNG TIN BẢO MẬT HỆ THỐNG

> Tài liệu này lưu trữ các thông số vận hành và hướng dẫn bảo mật cho hệ thống **DangVideoTuDong**.
> Không commit file này chứa thông tin bí mật thực tế lên kho mã nguồn công khai.

---

### 1. Thông tin dịch vụ & Cổng truy cập cục bộ

- **Web Dashboard (Giao diện người dùng):**
  - Địa chỉ: `http://localhost:5173` hoặc `http://127.0.0.1:5173`
  - Môi trường: Local Native Windows (Node.js + Vite + React)
- **Backend API & Swagger Documentation:**
  - Địa chỉ API: `http://127.0.0.1:8000/api`
  - Tài liệu Swagger UI: `http://127.0.0.1:8000/docs`
  - Health check: `http://127.0.0.1:8000/api/health`

---

### 2. Cấu hình Google Cloud OAuth2

Để kết nối và phân quyền xuất bản video lên kênh YouTube của bạn:
1. Tạo một OAuth 2.0 Client ID loại **Desktop App** trên Google Cloud Console (xem chi tiết tại `docs/oauth-setup.md`).
2. Tải tệp thông tin xác thực xuống và đổi tên thành:
   ```text
   client_secret.json
   ```
3. Lưu tệp tại đường dẫn:
   ```text
   C:\Users\Administrator\Desktop\DangVideoTuDong\secrets\client_secret.json
   ```
4. Đảm bảo email quản lý kênh YouTube đã được thêm vào danh sách **Test users** trong phần OAuth Consent Screen.

---

### 3. Vị trí lưu trữ dữ liệu nội bộ

- **Cơ sở dữ liệu SQLite:** `storage/database.sqlite3`
- **Video tạm (Staging):** `storage/staging/`
- **Ảnh thu nhỏ (Thumbnails):** `storage/thumbnails/`
- **Bản ghi phụ đề & Transcript:** `storage/transcripts/`
- **Tokens cache của Go MCP:** `storage/mcp/.youtube_uploader_channels_cache` (được bảo vệ quyền truy cập cục bộ)

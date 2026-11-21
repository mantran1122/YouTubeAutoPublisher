const API_BASE = "http://127.0.0.1:8000/api";

export interface KPICounters {
  total_videos: number;
  draft_videos: number;
  queued_jobs: number;
  uploading_jobs: number;
  published_videos: number;
  failed_jobs: number;
  connected_channels: number;
}

export interface ChartPoint {
  date: string;
  uploads: number;
  views_estimated: number;
}

export interface StatsResponse {
  kpi: KPICounters;
  upload_trend: ChartPoint[];
  storage_used_bytes: number;
  mcp_binary_available: boolean;
}

export interface Channel {
  id: number;
  youtube_channel_id: string;
  display_name: string;
  custom_url?: string;
  status: string;
  last_verified_at?: string;
  created_at: string;
  updated_at: string;
}

export interface Video {
  id: number;
  source_type: string;
  source_uri: string;
  fingerprint: string;
  file_size: number;
  duration_sec?: number;
  title: string;
  description: string;
  tags: string[];
  category_id: string;
  language: string;
  audience_made_for_kids: boolean;
  synthetic_content_flag?: boolean;
  privacy: string;
  target_channel_id?: number;
  youtube_video_id?: string;
  state: string;
  created_at: string;
}

export interface JobEvent {
  id: number;
  level: string;
  event_type: string;
  message_redacted: string;
  created_at: string;
}

export interface Job {
  id: number;
  video_id: number;
  channel_id: number;
  kind: string;
  status: string;
  priority: number;
  scheduled_upload_at_utc: string;
  publish_at_utc?: string;
  attempts: number;
  max_attempts: number;
  last_error_code?: string;
  last_error_detail?: string;
  created_at: string;
  events: JobEvent[];
}

export interface SystemSettings {
  timezone: string;
  log_level: string;
  google_client_secret_path: string;
  mcp_binary_path: string;
  staging_path: string;
  client_secret_exists: boolean;
}

export const api = {
  async getHealth() {
    const res = await fetch(`${API_BASE}/health`);
    if (!res.ok) throw new Error("Lỗi kiểm tra health check");
    return res.json();
  },

  async getStats(): Promise<StatsResponse> {
    const res = await fetch(`${API_BASE}/stats`);
    if (!res.ok) throw new Error("Lỗi tải thông số thống kê");
    return res.json();
  },

  async getChannels(): Promise<Channel[]> {
    const res = await fetch(`${API_BASE}/channels`);
    if (!res.ok) throw new Error("Lỗi tải danh sách kênh");
    return res.json();
  },

  async startOAuth(): Promise<{ auth_url: string; nonce: string }> {
    const res = await fetch(`${API_BASE}/channels/oauth/start`, { method: "POST" });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Lỗi khởi tạo liên kết OAuth");
    }
    return res.json();
  },

  async disconnectChannel(id: number) {
    const res = await fetch(`${API_BASE}/channels/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Lỗi ngắt kết nối kênh");
    return res.json();
  },

  async getVideos(params?: { state?: string; search?: string }): Promise<Video[]> {
    const query = new URLSearchParams();
    if (params?.state) query.set("state", params.state);
    if (params?.search) query.set("search", params.search);
    const res = await fetch(`${API_BASE}/videos?${query.toString()}`);
    if (!res.ok) throw new Error("Lỗi tải danh sách video");
    return res.json();
  },

  async importLocalVideo(formData: FormData): Promise<Video> {
    const res = await fetch(`${API_BASE}/videos/import-local`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Lỗi tải video lên");
    }
    return res.json();
  },

  async updateVideo(id: number, data: Partial<Video>): Promise<Video> {
    const res = await fetch(`${API_BASE}/videos/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Lỗi cập nhật thông tin video");
    return res.json();
  },

  async scheduleVideo(id: number, payload: { channel_id: number; scheduled_upload_at: string; publish_at?: string; priority?: number }) {
    const res = await fetch(`${API_BASE}/videos/${id}/schedule`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Lỗi lên lịch đăng video");
    }
    return res.json();
  },

  async getJobs(status?: string): Promise<Job[]> {
    const query = new URLSearchParams();
    if (status) query.set("status", status);
    const res = await fetch(`${API_BASE}/jobs?${query.toString()}`);
    if (!res.ok) throw new Error("Lỗi tải danh sách tác vụ");
    return res.json();
  },

  async retryJob(id: number) {
    const res = await fetch(`${API_BASE}/jobs/${id}/retry`, { method: "POST" });
    if (!res.ok) throw new Error("Lỗi thử lại tác vụ");
    return res.json();
  },

  async cancelJob(id: number) {
    const res = await fetch(`${API_BASE}/jobs/${id}/cancel`, { method: "POST" });
    if (!res.ok) throw new Error("Lỗi hủy tác vụ");
    return res.json();
  },

  async getSettings(): Promise<SystemSettings> {
    const res = await fetch(`${API_BASE}/settings`);
    if (!res.ok) throw new Error("Lỗi tải cấu hình hệ thống");
    return res.json();
  },

  async updateSettings(data: Partial<SystemSettings>) {
    const res = await fetch(`${API_BASE}/settings`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Lỗi lưu cấu hình hệ thống");
    return res.json();
  },
};

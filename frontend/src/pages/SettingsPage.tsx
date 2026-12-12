import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { SystemSettings } from '../api/client';
import { Save, CheckCircle2, AlertCircle } from 'lucide-react';

export const SettingsPage: React.FC = () => {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      setLoading(true);
      const data = await api.getSettings();
      setSettings(data);
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Lỗi tải cấu hình' });
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    try {
      setSaving(true);
      await api.updateSettings(settings);
      setStatusMsg({ type: 'success', text: 'Cấu hình đã được lưu thành công' });
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Lỗi khi lưu cấu hình' });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Cấu hình hệ thống</h1>
        <p className="text-sm text-slate-500 mt-1">Thông số múi giờ, bảo mật và tích hợp Google Cloud</p>
      </div>

      {statusMsg && (
        <div className={`p-4 rounded-lg flex items-start text-sm ${
          statusMsg.type === 'success' ? 'bg-emerald-50 text-emerald-800 border border-emerald-200' : 'bg-red-50 text-red-800 border border-red-200'
        }`}>
          {statusMsg.type === 'success' ? (
            <CheckCircle2 className="w-5 h-5 mr-3 shrink-0 text-emerald-600" />
          ) : (
            <AlertCircle className="w-5 h-5 mr-3 shrink-0 text-red-600" />
          )}
          <span>{statusMsg.text}</span>
        </div>
      )}

      {settings && (
        <form onSubmit={handleSave} className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Múi giờ đặt lịch mặc định</label>
              <select
                value={settings.timezone}
                onChange={(e) => setSettings({ ...settings, timezone: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="Asia/Ho_Chi_Minh">Việt Nam (Asia/Ho_Chi_Minh — GMT+7)</option>
                <option value="Europe/London">Vương quốc Anh / UK (Europe/London — GMT/BST)</option>
              </select>
              <p className="text-xs text-slate-500 mt-1">Áp dụng làm múi giờ mặc định khi mở hộp thoại lên lịch</p>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Mức ghi nhật ký (Log Level)</label>
              <select
                value={settings.log_level}
                onChange={(e) => setSettings({ ...settings, log_level: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="INFO">INFO</option>
                <option value="DEBUG">DEBUG</option>
                <option value="WARNING">WARNING</option>
                <option value="ERROR">ERROR</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Đường dẫn Google client_secret.json</label>
              <input
                type="text"
                value={settings.google_client_secret_path}
                onChange={(e) => setSettings({ ...settings, google_client_secret_path: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm font-mono"
              />
              <p className="text-xs text-slate-500 mt-1">
                Trạng thái: {settings.client_secret_exists ? (
                  <span className="text-emerald-600 font-medium">Đã phát hiện file</span>
                ) : (
                  <span className="text-amber-600 font-medium">Chưa có file tại vị trí này</span>
                )}
              </p>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">Đường dẫn Binary MCP Uploader</label>
              <input
                type="text"
                readOnly
                value={settings.mcp_binary_path}
                className="w-full px-3 py-2 border border-slate-200 bg-slate-50 rounded-lg text-sm font-mono text-slate-600"
              />
            </div>
          </div>

          <div className="pt-4 border-t border-slate-200 flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-sm font-medium shadow-sm transition-colors disabled:opacity-50"
            >
              <Save className="w-4 h-4 mr-2" />
              {saving ? 'Đang lưu...' : 'Lưu cấu hình'}
            </button>
          </div>
        </form>
      )}
    </div>
  );
};

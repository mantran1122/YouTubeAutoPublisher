import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Channel } from '../api/client';
import { Tv, Plus, CheckCircle, AlertCircle, Trash2, RefreshCw } from 'lucide-react';

export const ChannelsPage: React.FC = () => {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchChannels = async () => {
    try {
      setLoading(true);
      setErrorMsg(null);
      const data = await api.getChannels();
      setChannels(data);
    } catch (err: any) {
      setErrorMsg(err.message || 'Lỗi khi tải danh sách kênh');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchChannels();
    // Check URL params for callback status
    const params = new URLSearchParams(window.location.search);
    const status = params.get('status');
    const msg = params.get('msg');
    if (status === 'error') {
      setErrorMsg(`Lỗi kết nối OAuth: ${msg || 'Không rõ'}`);
    } else if (status === 'success') {
      // Clear URL params
      window.history.replaceState({}, document.title, window.location.pathname);
      fetchChannels();
    }
  }, []);

  const handleConnectOAuth = async () => {
    try {
      setConnecting(true);
      setErrorMsg(null);
      const res = await api.startOAuth();
      if (res.auth_url) {
        window.location.href = res.auth_url;
      }
    } catch (err: any) {
      setErrorMsg(err.message || 'Không thể bắt đầu luồng OAuth');
      setConnecting(false);
    }
  };

  const handleDisconnect = async (id: number) => {
    if (!window.confirm('Bạn có chắc chắn muốn ngắt kết nối kênh này không?')) return;
    try {
      await api.disconnectChannel(id);
      await fetchChannels();
    } catch (err: any) {
      alert(err.message || 'Lỗi ngắt kết nối');
    }
  };

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Kênh YouTube</h1>
          <p className="text-sm text-slate-500 mt-1">Quản lý và cấp quyền OAuth cho các kênh xuất bản video</p>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={fetchChannels}
            className="inline-flex items-center px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <RefreshCw className={`w-4 h-4 mr-2 ${loading ? 'animate-spin' : ''}`} />
            Làm mới
          </button>
          <button
            onClick={handleConnectOAuth}
            disabled={connecting}
            className="inline-flex items-center px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-sm font-medium shadow-sm transition-colors disabled:opacity-50"
          >
            <Plus className="w-4 h-4 mr-2" />
            {connecting ? 'Đang kết nối...' : 'Đăng nhập Google'}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-4 bg-red-50 border border-red-200 rounded-lg flex items-start text-sm text-red-800">
          <AlertCircle className="w-5 h-5 mr-3 shrink-0 text-red-500" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-700 uppercase">
              <tr>
                <th className="px-6 py-3">Tên kênh</th>
                <th className="px-6 py-3">YouTube Channel ID</th>
                <th className="px-6 py-3">Trạng thái</th>
                <th className="px-6 py-3">Lần xác thực cuối</th>
                <th className="px-6 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {channels.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-12 text-center text-slate-500">
                    <Tv className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                    Chưa có kênh YouTube nào được kết nối. Bấm "Đăng nhập Google" để kết nối kênh.
                  </td>
                </tr>
              ) : (
                channels.map((ch) => (
                  <tr key={ch.id} className="hover:bg-slate-50/80">
                    <td className="px-6 py-4 font-medium text-slate-900 flex items-center">
                      <Tv className="w-4 h-4 mr-2 text-slate-400" />
                      {ch.display_name}
                    </td>
                    <td className="px-6 py-4 font-mono text-xs text-slate-600">
                      {ch.youtube_channel_id}
                    </td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        ch.status === 'CONNECTED' ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-800'
                      }`}>
                        {ch.status === 'CONNECTED' ? (
                          <CheckCircle className="w-3 h-3 mr-1 text-emerald-600" />
                        ) : (
                          <AlertCircle className="w-3 h-3 mr-1 text-red-600" />
                        )}
                        {ch.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-500">
                      {ch.last_verified_at ? new Date(ch.last_verified_at).toLocaleString('vi-VN') : 'Chưa xác thực'}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => handleDisconnect(ch.id)}
                        className="p-1.5 text-slate-400 hover:text-red-600 rounded hover:bg-slate-100"
                        title="Ngắt kết nối"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Job } from '../api/client';
import { History, RefreshCw, RotateCcw } from 'lucide-react';

export const HistoryPage: React.FC = () => {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);

  const loadHistory = async () => {
    try {
      setLoading(true);
      const data = await api.getJobs();
      setJobs(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleRetry = async (id: number) => {
    try {
      await api.retryJob(id);
      await loadHistory();
      alert('Đã đưa tác vụ trở lại hàng đợi');
    } catch (err: any) {
      alert(err.message || 'Lỗi khi thử lại tác vụ');
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Lịch sử xuất bản & Nhật ký</h1>
          <p className="text-sm text-slate-500 mt-1">Lịch sử thực thi, kết quả tải lên YouTube và nhật ký chi tiết</p>
        </div>
        <button
          onClick={loadHistory}
          className="inline-flex items-center px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
        >
          <RefreshCw className={`w-4 h-4 mr-2 ${loading ? 'animate-spin' : ''}`} />
          Làm mới
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-700 uppercase">
              <tr>
                <th className="px-6 py-3">Mã Job</th>
                <th className="px-6 py-3">Video / Kênh</th>
                <th className="px-6 py-3">Trạng thái</th>
                <th className="px-6 py-3">Số lần thử</th>
                <th className="px-6 py-3">Thời gian</th>
                <th className="px-6 py-3">Chi tiết lỗi</th>
                <th className="px-6 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center text-slate-500">
                    <History className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                    Chưa có lịch sử xuất bản nào được ghi nhận.
                  </td>
                </tr>
              ) : (
                jobs.map((j) => (
                  <tr key={j.id} className="hover:bg-slate-50/80">
                    <td className="px-6 py-4 font-mono text-xs text-slate-900">#{j.id}</td>
                    <td className="px-6 py-4 font-medium text-slate-900">
                      Video #{j.video_id} / Kênh #{j.channel_id}
                    </td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        j.status === 'COMPLETED' ? 'bg-emerald-100 text-emerald-800' :
                        j.status === 'RUNNING' ? 'bg-blue-100 text-blue-800' :
                        j.status === 'FAILED' ? 'bg-red-100 text-red-800' :
                        'bg-slate-100 text-slate-800'
                      }`}>
                        {j.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs font-mono">{j.attempts} / {j.max_attempts}</td>
                    <td className="px-6 py-4 text-xs text-slate-500">
                      {new Date(j.created_at).toLocaleString('vi-VN')}
                    </td>
                    <td className="px-6 py-4 text-xs text-red-600 max-w-xs truncate">
                      {j.last_error_detail || '-'}
                    </td>
                    <td className="px-6 py-4 text-right">
                      {j.status === 'FAILED' && (
                        <button
                          onClick={() => handleRetry(j.id)}
                          className="inline-flex items-center text-xs text-brand-600 hover:text-brand-800 font-medium"
                        >
                          <RotateCcw className="w-3.5 h-3.5 mr-1" />
                          Thử lại
                        </button>
                      )}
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

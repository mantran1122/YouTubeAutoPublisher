import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Job } from '../api/client';
import { CalendarClock, RefreshCw, XCircle, Clock } from 'lucide-react';

export const SchedulePage: React.FC = () => {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);

  const loadJobs = async () => {
    try {
      setLoading(true);
      const data = await api.getJobs('PENDING');
      setJobs(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();
  }, []);

  const handleCancel = async (id: number) => {
    if (!window.confirm('Bạn có chắc chắn muốn hủy tác vụ này?')) return;
    try {
      await api.cancelJob(id);
      await loadJobs();
    } catch (err: any) {
      alert(err.message || 'Lỗi hủy tác vụ');
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Hàng đợi xuất bản</h1>
          <p className="text-sm text-slate-500 mt-1">Danh sách video đang chờ hoặc đã lên lịch tải lên theo múi giờ Việt Nam</p>
        </div>
        <button
          onClick={loadJobs}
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
                <th className="px-6 py-3">Video</th>
                <th className="px-6 py-3">Kênh</th>
                <th className="px-6 py-3">Lịch xuất bản (VN)</th>
                <th className="px-6 py-3">Độ ưu tiên</th>
                <th className="px-6 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center text-slate-500">
                    <CalendarClock className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                    Không có tác vụ nào đang chờ trong hàng đợi.
                  </td>
                </tr>
              ) : (
                jobs.map((j) => (
                  <tr key={j.id} className="hover:bg-slate-50/80">
                    <td className="px-6 py-4 font-mono text-xs text-slate-900">#{j.id}</td>
                    <td className="px-6 py-4 font-medium text-slate-900">Video #{j.video_id}</td>
                    <td className="px-6 py-4">Kênh #{j.channel_id}</td>
                    <td className="px-6 py-4 text-xs font-medium text-slate-900 flex items-center">
                      <Clock className="w-3.5 h-3.5 mr-1.5 text-slate-400" />
                      {new Date(j.scheduled_upload_at_utc).toLocaleString('vi-VN')}
                    </td>
                    <td className="px-6 py-4 text-xs">{j.priority}</td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => handleCancel(j.id)}
                        className="inline-flex items-center text-xs text-red-600 hover:text-red-800 font-medium"
                      >
                        <XCircle className="w-4 h-4 mr-1" />
                        Hủy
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

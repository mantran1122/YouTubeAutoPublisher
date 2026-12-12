import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Job } from '../api/client';
import {
  CalendarClock,
  RefreshCw,
  XCircle,
  Clock,
  Play,
  CheckCircle2,
  Tv
} from 'lucide-react';

export const SchedulePage: React.FC = () => {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'ALL' | 'PENDING' | 'RUNNING' | 'RETRY_WAIT'>('ALL');
  const [actionLoading, setActionLoading] = useState<number | null>(null);
  const [displayTimezone, setDisplayTimezone] = useState<'Asia/Ho_Chi_Minh' | 'Europe/London'>('Asia/Ho_Chi_Minh');

  const loadJobs = async () => {
    try {
      setLoading(true);
      const data = await api.getJobs();
      // Filter jobs that belong in queue (not completed or cancelled)
      const queueJobs = data.filter(j => ['PENDING', 'RUNNING', 'RECONCILING', 'LEASED', 'RETRY_WAIT', 'NEEDS_RECONCILIATION'].includes(j.status));
      setJobs(queueJobs);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();

    // Connect to live SSE stream for real-time queue updates
    const cleanupSSE = api.createJobEventSource((event) => {
      if (event.type === 'JOB_STATUS_CHANGE' || event.type === 'JOB_EVENT') {
        loadJobs();
      }
    });

    return () => {
      cleanupSSE();
    };
  }, []);

  const handleCancel = async (id: number) => {
    if (!window.confirm(`Xác nhận hủy tác vụ #${id}?`)) return;
    try {
      setActionLoading(id);
      await api.cancelJob(id);
      await loadJobs();
    } catch (err: any) {
      alert(err.message || 'Lỗi hủy tác vụ');
    } finally {
      setActionLoading(null);
    }
  };

  const handleRunNow = async (id: number) => {
    try {
      setActionLoading(id);
      await api.runJobNow(id);
      await loadJobs();
    } catch (err: any) {
      alert(err.message || 'Lỗi kích hoạt chạy ngay');
    } finally {
      setActionLoading(null);
    }
  };

  const filteredJobs = jobs.filter(j => {
    if (activeTab === 'ALL') return true;
    if (activeTab === 'PENDING') return j.status === 'PENDING' || j.status === 'LEASED';
    if (activeTab === 'RUNNING') return j.status === 'RUNNING' || j.status === 'RECONCILING';
    if (activeTab === 'RETRY_WAIT') return j.status === 'RETRY_WAIT';
    return true;
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Hàng đợi & Lịch xuất bản</h1>
          <p className="text-sm text-slate-500 mt-1">
            Điều phối tác vụ tải lên YouTube tự động ({displayTimezone === 'Europe/London' ? 'Giờ UK — Europe/London' : 'Giờ Việt Nam — GMT+7'})
          </p>
        </div>
        <div className="flex items-center space-x-2">
          <select
            value={displayTimezone}
            onChange={(e) => setDisplayTimezone(e.target.value as 'Asia/Ho_Chi_Minh' | 'Europe/London')}
            className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 shadow-sm"
            title="Chọn múi giờ hiển thị"
          >
            <option value="Asia/Ho_Chi_Minh">Múi giờ: Việt Nam (GMT+7)</option>
            <option value="Europe/London">Múi giờ: UK (GMT/BST)</option>
          </select>
          <button
            onClick={loadJobs}
            className="inline-flex items-center px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <RefreshCw className={`w-4 h-4 mr-2 ${loading ? 'animate-spin' : ''}`} />
            Làm mới
          </button>
        </div>
      </div>

      {/* Filter Tabs */}
      <div className="flex space-x-1 border-b border-slate-200">
        <button
          onClick={() => setActiveTab('ALL')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === 'ALL'
              ? 'border-brand-600 text-brand-600'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Tất cả ({jobs.length})
        </button>
        <button
          onClick={() => setActiveTab('PENDING')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === 'PENDING'
              ? 'border-brand-600 text-brand-600'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Chờ xử lý ({jobs.filter(j => j.status === 'PENDING' || j.status === 'LEASED').length})
        </button>
        <button
          onClick={() => setActiveTab('RUNNING')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === 'RUNNING'
              ? 'border-brand-600 text-brand-600'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Đang tải lên ({jobs.filter(j => j.status === 'RUNNING' || j.status === 'RECONCILING').length})
        </button>
        <button
          onClick={() => setActiveTab('RETRY_WAIT')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
            activeTab === 'RETRY_WAIT'
              ? 'border-brand-600 text-brand-600'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Chờ thử lại ({jobs.filter(j => j.status === 'RETRY_WAIT').length})
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-700 uppercase">
              <tr>
                <th className="px-6 py-3">Mã Job</th>
                <th className="px-6 py-3">Video</th>
                <th className="px-6 py-3">Kênh đích</th>
                <th className="px-6 py-3">Bắt đầu tải lên ({displayTimezone === 'Europe/London' ? 'UK' : 'VN'})</th>
                <th className="px-6 py-3">Giờ công bố ({displayTimezone === 'Europe/London' ? 'UK' : 'VN'})</th>
                <th className="px-6 py-3">Trạng thái</th>
                <th className="px-6 py-3">Ưu tiên</th>
                <th className="px-6 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filteredJobs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-slate-500">
                    <CalendarClock className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                    Không có tác vụ nào trong danh mục này.
                  </td>
                </tr>
              ) : (
                filteredJobs.map((j) => (
                  <tr key={j.id} className="hover:bg-slate-50/80">
                    <td className="px-6 py-4 font-mono text-xs text-slate-900">#{j.id}</td>
                    <td className="px-6 py-4">
                      <div className="font-medium text-slate-900 line-clamp-1 max-w-xs" title={j.video_title || `Video #${j.video_id}`}>
                        {j.video_title || `Video #${j.video_id}`}
                      </div>
                      <span className="text-xs text-slate-400 font-mono">ID: {j.video_id}</span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center text-slate-700 text-xs font-medium">
                        <Tv className="w-3.5 h-3.5 mr-1.5 text-slate-400 flex-shrink-0" />
                        <span className="truncate max-w-[150px]">{j.channel_name || `Kênh #${j.channel_id}`}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4 text-xs font-medium text-slate-900">
                      <div className="flex items-center">
                        <Clock className="w-3.5 h-3.5 mr-1 text-slate-400" />
                        {new Date(j.scheduled_upload_at_utc).toLocaleString('vi-VN', { timeZone: displayTimezone })}
                      </div>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-600">
                      {j.publish_at_utc ? (
                        <div className="flex items-center text-emerald-700 font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5 mr-1 text-emerald-500" />
                          {new Date(j.publish_at_utc).toLocaleString('vi-VN', { timeZone: displayTimezone })}
                        </div>
                      ) : (
                        <span className="text-slate-400">Đăng sau upload</span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        j.status === 'RUNNING' ? 'bg-blue-100 text-blue-800 animate-pulse' :
                        j.status === 'RETRY_WAIT' ? 'bg-amber-100 text-amber-800' :
                        j.status === 'NEEDS_RECONCILIATION' ? 'bg-purple-100 text-purple-800' :
                        'bg-slate-100 text-slate-800'
                      }`}>
                        {j.status === 'RUNNING' ? 'Đang tải lên' :
                         j.status === 'RETRY_WAIT' ? `Chờ thử lại (${j.attempts}/${j.max_attempts})` :
                         j.status === 'NEEDS_RECONCILIATION' ? 'Cần đối chiếu' :
                         'Chờ thực thi'}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs font-mono">{j.priority}</td>
                    <td className="px-6 py-4 text-right space-x-2">
                      {j.status !== 'RUNNING' && (
                        <button
                          onClick={() => handleRunNow(j.id)}
                          disabled={actionLoading === j.id}
                          className="inline-flex items-center px-2 py-1 bg-brand-50 text-brand-700 hover:bg-brand-100 rounded text-xs font-medium"
                          title="Tải lên ngay bây giờ"
                        >
                          <Play className="w-3 h-3 mr-1 fill-current" />
                          Chạy ngay
                        </button>
                      )}
                      {j.status !== 'RUNNING' && (
                        <button
                          onClick={() => handleCancel(j.id)}
                          disabled={actionLoading === j.id}
                          className="inline-flex items-center px-2 py-1 bg-red-50 text-red-700 hover:bg-red-100 rounded text-xs font-medium"
                          title="Hủy tác vụ"
                        >
                          <XCircle className="w-3 h-3 mr-1" />
                          Hủy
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

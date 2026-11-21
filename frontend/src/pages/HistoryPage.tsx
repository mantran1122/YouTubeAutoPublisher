import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Job, JobEvent } from '../api/client';
import {
  History,
  RefreshCw,
  RotateCcw,
  ExternalLink,
  Search,
  Tv,
  FileText,
  X
} from 'lucide-react';

export const HistoryPage: React.FC = () => {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [eventsLoading, setEventsLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState<number | null>(null);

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

    const cleanupSSE = api.createJobEventSource((event) => {
      if (event.type === 'JOB_STATUS_CHANGE' || event.type === 'JOB_EVENT') {
        loadHistory();
      }
    });

    return () => {
      cleanupSSE();
    };
  }, []);

  const handleRetry = async (id: number) => {
    try {
      setActionLoading(id);
      await api.retryJob(id);
      await loadHistory();
    } catch (err: any) {
      alert(err.message || 'Lỗi khi thử lại tác vụ');
    } finally {
      setActionLoading(null);
    }
  };

  const handleReconcile = async (id: number) => {
    try {
      setActionLoading(id);
      await api.reconcileJob(id);
      await loadHistory();
    } catch (err: any) {
      alert(err.message || 'Lỗi khi yêu cầu đối chiếu tác vụ');
    } finally {
      setActionLoading(null);
    }
  };

  const handleViewEvents = async (job: Job) => {
    setSelectedJob(job);
    try {
      setEventsLoading(true);
      const evs = await api.getJobEvents(job.id);
      setEvents(evs);
    } catch (err) {
      console.error(err);
      setEvents(job.events || []);
    } finally {
      setEventsLoading(false);
    }
  };

  const filteredJobs = jobs.filter((j) => {
    if (statusFilter === 'ALL') return true;
    return j.status === statusFilter;
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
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

      {/* Status Filter Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          { key: 'ALL', label: 'Tất cả' },
          { key: 'COMPLETED', label: 'Thành công' },
          { key: 'RUNNING', label: 'Đang chạy' },
          { key: 'NEEDS_RECONCILIATION', label: 'Cần đối chiếu' },
          { key: 'FAILED', label: 'Thất bại' },
          { key: 'REAUTH_REQUIRED', label: 'Lỗi xác thực' },
          { key: 'CANCELLED', label: 'Đã hủy' }
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setStatusFilter(tab.key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
              statusFilter === tab.key
                ? 'bg-slate-900 text-white'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            {tab.label} ({tab.key === 'ALL' ? jobs.length : jobs.filter(j => j.status === tab.key).length})
          </button>
        ))}
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-700 uppercase">
              <tr>
                <th className="px-6 py-3">Mã Job</th>
                <th className="px-6 py-3">Video / Kênh</th>
                <th className="px-6 py-3">Trạng thái</th>
                <th className="px-6 py-3">Kết quả YouTube</th>
                <th className="px-6 py-3">Số lần thử</th>
                <th className="px-6 py-3">Thời gian</th>
                <th className="px-6 py-3">Lỗi / Ghi chú</th>
                <th className="px-6 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filteredJobs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-slate-500">
                    <History className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                    Không có bản ghi lịch sử nào phù hợp.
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
                      <div className="flex items-center text-xs text-slate-500 mt-0.5">
                        <Tv className="w-3 h-3 mr-1 text-slate-400" />
                        <span>{j.channel_name || `Kênh #${j.channel_id}`}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        j.status === 'COMPLETED' ? 'bg-emerald-100 text-emerald-800' :
                        j.status === 'RUNNING' ? 'bg-blue-100 text-blue-800 animate-pulse' :
                        j.status === 'NEEDS_RECONCILIATION' ? 'bg-purple-100 text-purple-800' :
                        j.status === 'REAUTH_REQUIRED' ? 'bg-amber-100 text-amber-800' :
                        j.status === 'FAILED' ? 'bg-red-100 text-red-800' :
                        'bg-slate-100 text-slate-800'
                      }`}>
                        {j.status === 'COMPLETED' ? 'Thành công' :
                         j.status === 'RUNNING' ? 'Đang chạy' :
                         j.status === 'NEEDS_RECONCILIATION' ? 'Cần đối chiếu' :
                         j.status === 'REAUTH_REQUIRED' ? 'Cần đăng nhập lại' :
                         j.status === 'FAILED' ? 'Thất bại' :
                         j.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs font-mono">
                      {j.youtube_video_id ? (
                        <a
                          href={`https://youtube.com/watch?v=${j.youtube_video_id}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center text-brand-600 hover:text-brand-800 font-semibold"
                        >
                          <ExternalLink className="w-3.5 h-3.5 mr-1" />
                          {j.youtube_video_id}
                        </a>
                      ) : (
                        <span className="text-slate-400">-</span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-xs font-mono">{j.attempts} / {j.max_attempts}</td>
                    <td className="px-6 py-4 text-xs text-slate-500">
                      {new Date(j.created_at).toLocaleString('vi-VN')}
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-600 max-w-xs truncate" title={j.last_error_detail || ''}>
                      {j.last_error_detail ? (
                        <span className="text-red-600">{j.last_error_detail}</span>
                      ) : (
                        <span className="text-slate-400">-</span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-right space-x-1 whitespace-nowrap">
                      <button
                        onClick={() => handleViewEvents(j)}
                        className="inline-flex items-center px-2 py-1 bg-slate-100 text-slate-700 hover:bg-slate-200 rounded text-xs font-medium"
                        title="Xem nhật ký sự kiện"
                      >
                        <FileText className="w-3 h-3 mr-1" />
                        Nhật ký
                      </button>
                      {(j.status === 'NEEDS_RECONCILIATION' || j.status === 'FAILED') && (
                        <button
                          onClick={() => handleReconcile(j.id)}
                          disabled={actionLoading === j.id}
                          className="inline-flex items-center px-2 py-1 bg-purple-50 text-purple-700 hover:bg-purple-100 rounded text-xs font-medium"
                          title="Đối chiếu kiểm tra với YouTube"
                        >
                          <Search className="w-3 h-3 mr-1" />
                          Đối chiếu
                        </button>
                      )}
                      {(j.status === 'FAILED' || j.status === 'RETRY_WAIT') && (
                        <button
                          onClick={() => handleRetry(j.id)}
                          disabled={actionLoading === j.id}
                          className="inline-flex items-center px-2 py-1 bg-brand-50 text-brand-700 hover:bg-brand-100 rounded text-xs font-medium"
                          title="Thử lại tác vụ"
                        >
                          <RotateCcw className="w-3 h-3 mr-1" />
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

      {/* Modal / Slide-over Drawer for Job Event Logs */}
      {selectedJob && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex justify-end">
          <div className="bg-white w-full max-w-xl h-full shadow-2xl flex flex-col">
            <div className="p-6 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold text-slate-900">Nhật ký sự kiện (Audit Log)</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Tác vụ #{selectedJob.id} - {selectedJob.video_title || `Video #${selectedJob.video_id}`}
                </p>
              </div>
              <button
                onClick={() => setSelectedJob(null)}
                className="p-1 rounded-lg hover:bg-slate-100 text-slate-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-4">
              {eventsLoading ? (
                <div className="py-12 text-center text-slate-400">
                  <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-slate-400" />
                  Đang tải nhật ký sự kiện...
                </div>
              ) : events.length === 0 ? (
                <div className="py-12 text-center text-slate-400 text-sm">
                  Chưa có nhật ký sự kiện nào cho tác vụ này.
                </div>
              ) : (
                <div className="relative border-l-2 border-slate-200 ml-3 space-y-6">
                  {events.map((ev) => (
                    <div key={ev.id} className="ml-6 relative">
                      <span className={`absolute -left-[31px] top-1 w-4 h-4 rounded-full border-2 border-white ${
                        ev.level === 'error' ? 'bg-red-500' :
                        ev.level === 'warn' ? 'bg-amber-500' :
                        'bg-brand-500'
                      }`} />
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs font-semibold text-slate-800">
                          {ev.event_type}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {new Date(ev.created_at).toLocaleString('vi-VN')}
                        </span>
                      </div>
                      <p className="text-xs text-slate-600 mt-1 bg-slate-50 p-2.5 rounded-lg border border-slate-100 font-mono">
                        {ev.message_redacted}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="p-4 border-t border-slate-200 bg-slate-50 flex justify-end">
              <button
                onClick={() => setSelectedJob(null)}
                className="px-4 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                Đóng
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

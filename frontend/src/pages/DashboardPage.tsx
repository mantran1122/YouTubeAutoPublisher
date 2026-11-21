import React, { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { StatsResponse, Job } from '../api/client';
import {
  Film,
  CalendarClock,
  CheckCircle2,
  AlertCircle,
  Tv,
  HardDrive,
  RefreshCw,
  Cpu
} from 'lucide-react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer
} from 'recharts';

export const DashboardPage: React.FC = () => {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [recentJobs, setRecentJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    try {
      setLoading(true);
      const [s, j] = await Promise.all([api.getStats(), api.getJobs()]);
      setStats(s);
      setRecentJobs(j.slice(0, 5));
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Tổng quan hệ thống</h1>
        <button
          onClick={loadData}
          className="inline-flex items-center px-3 py-1.5 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
        >
          <RefreshCw className={`w-4 h-4 mr-2 ${loading ? 'animate-spin' : ''}`} />
          Làm mới
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Tổng video trong kho</span>
            <div className="p-2 bg-slate-100 rounded-lg text-slate-700">
              <Film className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-slate-900">{stats?.kpi.total_videos ?? 0}</span>
            <span className="text-xs font-medium text-slate-500">
              {stats?.kpi.draft_videos ?? 0} bản nháp
            </span>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Hàng đợi xuất bản</span>
            <div className="p-2 bg-blue-50 rounded-lg text-brand-600">
              <CalendarClock className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-slate-900">{stats?.kpi.queued_jobs ?? 0}</span>
            <span className="text-xs font-medium text-blue-600">
              {stats?.kpi.uploading_jobs ?? 0} đang tải
            </span>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Đã đăng lên YouTube</span>
            <div className="p-2 bg-emerald-50 rounded-lg text-emerald-600">
              <CheckCircle2 className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-slate-900">{stats?.kpi.published_videos ?? 0}</span>
            <span className="text-xs font-medium text-emerald-600">Thành công</span>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-slate-500">Kênh hoạt động</span>
            <div className="p-2 bg-indigo-50 rounded-lg text-indigo-600">
              <Tv className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-slate-900">{stats?.kpi.connected_channels ?? 0}</span>
            <span className={`text-xs font-medium ${stats?.kpi.failed_jobs ? 'text-red-600' : 'text-slate-500'}`}>
              {stats?.kpi.failed_jobs ?? 0} lỗi cần xử lý
            </span>
          </div>
        </div>
      </div>

      {/* Main Charts & Infrastructure Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white p-6 rounded-xl border border-slate-200 shadow-sm flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900">Biểu đồ tải lên (7 ngày gần nhất)</h2>
            <span className="text-xs text-slate-500">Múi giờ Asia/Ho_Chi_Minh</span>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats?.upload_trend || []} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="uploadGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0284c7" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#0284c7" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="date" stroke="#94a3b8" fontSize={12} tickLine={false} />
                <YAxis stroke="#94a3b8" fontSize={12} tickLine={false} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', borderRadius: '8px', color: '#fff' }}
                  itemStyle={{ color: '#38bdf8' }}
                />
                <Area type="monotone" dataKey="uploads" name="Lượt đăng" stroke="#0284c7" strokeWidth={2} fillOpacity={1} fill="url(#uploadGradient)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 mb-4">Hạ tầng & Lưu trữ</h2>
            <div className="space-y-4">
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="flex items-center justify-between text-sm">
                  <div className="flex items-center text-slate-700">
                    <HardDrive className="w-4 h-4 mr-2 text-slate-500" />
                    <span>Dung lượng Staging</span>
                  </div>
                  <span className="font-semibold text-slate-900">{formatBytes(stats?.storage_used_bytes || 0)}</span>
                </div>
              </div>

              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="flex items-center justify-between text-sm">
                  <div className="flex items-center text-slate-700">
                    <Cpu className="w-4 h-4 mr-2 text-slate-500" />
                    <span>Trạng thái Go MCP</span>
                  </div>
                  <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                    stats?.mcp_binary_available
                      ? 'bg-emerald-100 text-emerald-800'
                      : 'bg-amber-100 text-amber-800'
                  }`}>
                    {stats?.mcp_binary_available ? 'Đã cài đặt' : 'Chưa có binary'}
                  </span>
                </div>
              </div>

              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="flex items-center justify-between text-sm">
                  <div className="flex items-center text-slate-700">
                    <AlertCircle className="w-4 h-4 mr-2 text-slate-500" />
                    <span>Lỗi phát sinh</span>
                  </div>
                  <span className="font-semibold text-slate-900">{stats?.kpi.failed_jobs ?? 0}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Recent Jobs Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">Tác vụ xuất bản gần đây</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-700 uppercase">
              <tr>
                <th className="px-6 py-3">Mã Job</th>
                <th className="px-6 py-3">Video ID</th>
                <th className="px-6 py-3">Kênh</th>
                <th className="px-6 py-3">Trạng thái</th>
                <th className="px-6 py-3">Thời gian tạo</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {recentJobs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-8 text-center text-slate-500">
                    Chưa có tác vụ nào trong hàng đợi
                  </td>
                </tr>
              ) : (
                recentJobs.map((job) => (
                  <tr key={job.id} className="hover:bg-slate-50/80">
                    <td className="px-6 py-4 font-mono text-xs text-slate-900">#{job.id}</td>
                    <td className="px-6 py-4 font-medium text-slate-900">Video #{job.video_id}</td>
                    <td className="px-6 py-4">Kênh #{job.channel_id}</td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        job.status === 'COMPLETED' ? 'bg-emerald-100 text-emerald-800' :
                        job.status === 'RUNNING' ? 'bg-blue-100 text-blue-800' :
                        job.status === 'FAILED' ? 'bg-red-100 text-red-800' :
                        'bg-slate-100 text-slate-800'
                      }`}>
                        {job.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-500">
                      {new Date(job.created_at).toLocaleString('vi-VN')}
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

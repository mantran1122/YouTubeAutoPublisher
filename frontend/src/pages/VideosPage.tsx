import React, { useEffect, useState, useRef } from 'react';
import { api } from '../api/client';
import type { Video, Channel } from '../api/client';
import { Film, UploadCloud, RefreshCw, Calendar, Edit3, X, Play, Sparkles, Subtitles, HardDriveDownload } from 'lucide-react';

export const VideosPage: React.FC = () => {
  const [videos, setVideos] = useState<Video[]>([]);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [importFormat, setImportFormat] = useState<'VIDEO' | 'SHORT'>('VIDEO');
  const [selectedVideo, setSelectedVideo] = useState<Video | null>(null);
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [scheduleDate, setScheduleDate] = useState('');
  const [scheduleTimezone, setScheduleTimezone] = useState<'Asia/Ho_Chi_Minh' | 'Europe/London'>('Asia/Ho_Chi_Minh');
  const [scheduleChannelId, setScheduleChannelId] = useState<number | ''>('');
  const [driveModalOpen, setDriveModalOpen] = useState(false);
  const [driveUrl, setDriveUrl] = useState('');
  const [driveTitle, setDriveTitle] = useState('');
  const [driveImporting, setDriveImporting] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [asrLoading, setAsrLoading] = useState(false);
  const [aiOptions, setAiOptions] = useState<Array<{ title: string; description: string; tags: string[]; chapters?: Array<{ timestamp: string; label: string }> }>>([]);
  const [aiNotice, setAiNotice] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const [v, c, sys] = await Promise.all([api.getVideos(), api.getChannels(), api.getSettings().catch(() => null)]);
      setVideos(v);
      setChannels(c.filter(ch => ch.status === 'CONNECTED'));
      if (sys?.timezone === 'Europe/London' || sys?.timezone === 'Asia/Ho_Chi_Minh') {
        setScheduleTimezone(sys.timezone);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      setUploading(true);
      const formData = new FormData();
      formData.append('file', file);
      formData.append('title', file.name.replace(/\.[^/.]+$/, ''));
      formData.append('video_format', importFormat);
      await api.importLocalVideo(formData);
      await loadData();
    } catch (err: any) {
      alert(err.message || 'Lỗi tải video lên');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDriveImport = async () => {
    if (!driveUrl.trim()) {
      alert('Vui lòng nhập link hoặc File ID Google Drive');
      return;
    }
    try {
      setDriveImporting(true);
      await api.importDriveVideo({
        drive_url: driveUrl.trim(),
        title: driveTitle.trim() || undefined,
        video_format: importFormat,
      });
      setDriveModalOpen(false);
      setDriveUrl('');
      setDriveTitle('');
      await loadData();
    } catch (err: any) {
      alert(err.message || 'Lỗi tải video từ Google Drive');
    } finally {
      setDriveImporting(false);
    }
  };

  const handleTranscribe = async () => {
    if (!selectedVideo) return;
    try {
      setAsrLoading(true);
      setAiNotice(null);
      const res = await api.transcribeVideo(selectedVideo.id, selectedVideo.language || 'vi');
      if (res.manual_fallback) {
        setAiNotice(res.message || 'Chưa cấu hình ASR API key.');
      } else {
        setAiNotice(`Đã tạo phụ đề: ${res.subtitle_path}`);
        await loadData();
      }
    } catch (err: any) {
      alert(err.message || 'Lỗi tạo phụ đề');
    } finally {
      setAsrLoading(false);
    }
  };

  const handleGenerateMetadata = async () => {
    if (!selectedVideo) return;
    try {
      setAiLoading(true);
      setAiNotice(null);
      const res = await api.generateMetadata(selectedVideo.id);
      setAiOptions(res.options || []);
      if (res.message) setAiNotice(res.message);
    } catch (err: any) {
      alert(err.message || 'Lỗi gợi ý metadata');
    } finally {
      setAiLoading(false);
    }
  };

  const applyAiOption = (opt: { title: string; description: string; tags: string[]; chapters?: Array<{ timestamp: string; label: string }> }) => {
    if (!selectedVideo) return;
    const chapterText = opt.chapters && opt.chapters.length > 0
      ? '\n\nChapters:\n' + opt.chapters.map(c => `${c.timestamp} ${c.label}`).join('\n')
      : '';
    setSelectedVideo({
      ...selectedVideo,
      title: opt.title.slice(0, 100),
      description: `${opt.description}${chapterText}`.slice(0, 5000),
      tags: opt.tags || selectedVideo.tags,
    });
  };

  const handleSaveMetadata = async () => {
    if (!selectedVideo) return;
    try {
      await api.updateVideo(selectedVideo.id, {
        title: selectedVideo.title,
        description: selectedVideo.description,
        privacy: selectedVideo.privacy,
        video_format: selectedVideo.video_format || 'VIDEO',
        audience_made_for_kids: selectedVideo.audience_made_for_kids
      });
      setSelectedVideo(null);
      await loadData();
    } catch (err: any) {
      alert(err.message || 'Lỗi cập nhật metadata');
    }
  };

  const handleScheduleSubmit = async () => {
    if (!selectedVideo || !scheduleChannelId || !scheduleDate) {
      alert('Vui lòng chọn kênh và thời gian xuất bản');
      return;
    }
    try {
      await api.scheduleVideo(selectedVideo.id, {
        channel_id: Number(scheduleChannelId),
        scheduled_upload_at: scheduleDate,
        timezone: scheduleTimezone,
        priority: 10
      });
      setScheduleModalOpen(false);
      setSelectedVideo(null);
      await loadData();
      alert('Đã lên lịch thành công');
    } catch (err: any) {
      alert(err.message || 'Lỗi lên lịch đăng');
    }
  };

  const handleUploadNowSubmit = async () => {
    if (!selectedVideo || !scheduleChannelId) {
      alert('Vui lòng chọn kênh xuất bản');
      return;
    }
    try {
      await api.uploadVideoNow(selectedVideo.id, Number(scheduleChannelId));
      setScheduleModalOpen(false);
      setSelectedVideo(null);
      await loadData();
      alert('Đã đưa video vào hàng đợi để tải lên ngay lập tức');
    } catch (err: any) {
      alert(err.message || 'Lỗi bắt đầu tải lên');
    }
  };

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Quản lý Video</h1>
          <p className="text-sm text-slate-500 mt-1">Kho video cục bộ, chỉnh sửa tiêu đề và phân công xuất bản</p>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={loadData}
            className="inline-flex items-center px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <RefreshCw className={`w-4 h-4 mr-2 ${loading ? 'animate-spin' : ''}`} />
            Làm mới
          </button>
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleFileUpload}
            accept=".mp4,.mov,.mkv,.webm"
            className="hidden"
          />
          <select
            value={importFormat}
            onChange={(e) => setImportFormat(e.target.value as 'VIDEO' | 'SHORT')}
            className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 shadow-sm"
            title="Chọn định dạng khi nhập video"
          >
            <option value="VIDEO">Định dạng: Video dài</option>
            <option value="SHORT">Định dạng: YouTube Shorts</option>
          </select>
          <button
            onClick={() => setDriveModalOpen(true)}
            className="inline-flex items-center px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <HardDriveDownload className="w-4 h-4 mr-2" />
            Nhập từ Drive
          </button>
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="inline-flex items-center px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-sm font-medium shadow-sm transition-colors disabled:opacity-50"
          >
            <UploadCloud className="w-4 h-4 mr-2" />
            {uploading ? 'Đang nhập video...' : 'Nhập video từ máy'}
          </button>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-700 uppercase">
              <tr>
                <th className="px-6 py-3">Tiêu đề video</th>
                <th className="px-6 py-3">Định dạng</th>
                <th className="px-6 py-3">Dung lượng</th>
                <th className="px-6 py-3">Quyền riêng tư</th>
                <th className="px-6 py-3">Trạng thái</th>
                <th className="px-6 py-3">Ngày tạo</th>
                <th className="px-6 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {videos.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center text-slate-500">
                    <Film className="w-8 h-8 mx-auto text-slate-300 mb-2" />
                    Chưa có video nào. Nhấn "Nhập video từ máy" để thêm tệp mp4/mov.
                  </td>
                </tr>
              ) : (
                videos.map((vid) => (
                  <tr key={vid.id} className="hover:bg-slate-50/80">
                    <td className="px-6 py-4 font-medium text-slate-900 max-w-xs truncate">
                      {vid.title}
                    </td>
                    <td className="px-6 py-4">
                      <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                        vid.video_format === 'SHORT'
                          ? 'bg-rose-100 text-rose-700'
                          : 'bg-indigo-50 text-indigo-700'
                      }`}>
                        {vid.video_format === 'SHORT' ? 'Shorts' : 'Video'}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs font-mono">{formatBytes(vid.file_size)}</td>
                    <td className="px-6 py-4">
                      <span className="capitalize px-2 py-0.5 rounded text-xs bg-slate-100 text-slate-700 font-medium">
                        {vid.privacy}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        vid.state === 'PUBLISHED' ? 'bg-emerald-100 text-emerald-800' :
                        vid.state === 'QUEUED' ? 'bg-blue-100 text-blue-800' :
                        'bg-slate-100 text-slate-800'
                      }`}>
                        {vid.state}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-500">
                      {new Date(vid.created_at).toLocaleString('vi-VN')}
                    </td>
                    <td className="px-6 py-4 text-right space-x-2">
                      <button
                        onClick={() => {
                          setSelectedVideo(vid);
                          setAiOptions([]);
                          setAiNotice(null);
                        }}
                        className="p-1.5 text-slate-600 hover:text-brand-600 rounded hover:bg-slate-100"
                        title="Chỉnh sửa thông tin"
                      >
                        <Edit3 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => {
                          setSelectedVideo(vid);
                          setScheduleModalOpen(true);
                        }}
                        className="p-1.5 text-slate-600 hover:text-brand-600 rounded hover:bg-slate-100"
                        title="Lên lịch đăng"
                      >
                        <Calendar className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Edit Metadata Modal */}
      {selectedVideo && !scheduleModalOpen && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-xl w-full p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-lg font-semibold text-slate-900">Chỉnh sửa thông tin video</h2>
              <button onClick={() => setSelectedVideo(null)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Tiêu đề (Tối đa 100 ký tự)</label>
                <input
                  type="text"
                  maxLength={100}
                  value={selectedVideo.title}
                  onChange={(e) => setSelectedVideo({ ...selectedVideo, title: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Mô tả (Tối đa 5000 ký tự)</label>
                <textarea
                  rows={4}
                  maxLength={5000}
                  value={selectedVideo.description}
                  onChange={(e) => setSelectedVideo({ ...selectedVideo, description: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Định dạng đăng</label>
                  <select
                    value={selectedVideo.video_format || 'VIDEO'}
                    onChange={(e) => setSelectedVideo({ ...selectedVideo, video_format: e.target.value as 'VIDEO' | 'SHORT' })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                  >
                    <option value="VIDEO">Video dài (Standard)</option>
                    <option value="SHORT">YouTube Shorts</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Quyền riêng tư</label>
                  <select
                    value={selectedVideo.privacy}
                    onChange={(e) => setSelectedVideo({ ...selectedVideo, privacy: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                  >
                    <option value="private">Private (Riêng tư)</option>
                    <option value="unlisted">Unlisted (Không công khai)</option>
                    <option value="public">Public (Công khai)</option>
                  </select>
                </div>
              </div>
              {selectedVideo.video_format === 'SHORT' && (
                <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
                  Lưu ý YouTube Shorts: video nên có tỉ lệ dọc/vuông (9:16 hoặc 1:1) và thời lượng ≤ 3 phút. Hệ thống sẽ tự gắn <code>#Shorts</code> khi tải lên.
                </p>
              )}
              <div className="flex items-center pt-1">
                <label className="flex items-center text-sm text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedVideo.audience_made_for_kids}
                    onChange={(e) => setSelectedVideo({ ...selectedVideo, audience_made_for_kids: e.target.checked })}
                    className="rounded border-slate-300 text-brand-600 focus:ring-brand-500 mr-2"
                  />
                  Nội dung cho trẻ em
                </label>
              </div>
              <div className="pt-2 border-t border-slate-200 space-y-2">
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={handleTranscribe}
                    disabled={asrLoading}
                    className="inline-flex items-center px-3 py-1.5 text-xs font-medium bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-lg disabled:opacity-50"
                  >
                    <Subtitles className="w-3.5 h-3.5 mr-1.5" />
                    {asrLoading ? 'Đang tách phụ đề...' : 'Tạo phụ đề (ASR)'}
                  </button>
                  <button
                    type="button"
                    onClick={handleGenerateMetadata}
                    disabled={aiLoading}
                    className="inline-flex items-center px-3 py-1.5 text-xs font-medium bg-indigo-50 hover:bg-indigo-100 text-indigo-700 rounded-lg disabled:opacity-50"
                  >
                    <Sparkles className="w-3.5 h-3.5 mr-1.5" />
                    {aiLoading ? 'Đang gợi ý...' : 'Gợi ý 3 phương án Metadata'}
                  </button>
                </div>
                {aiNotice && (
                  <p className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">{aiNotice}</p>
                )}
                {aiOptions.length > 0 && (
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {aiOptions.map((opt, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => applyAiOption(opt)}
                        className="w-full text-left p-2 text-xs border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/40 rounded-lg transition-colors"
                      >
                        <div className="font-semibold text-slate-900">Phương án {idx + 1}: {opt.title}</div>
                        <div className="text-slate-500 truncate">{opt.description}</div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
            <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
              <button
                onClick={() => setSelectedVideo(null)}
                className="px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 rounded-lg"
              >
                Hủy bỏ
              </button>
              <button
                onClick={handleSaveMetadata}
                className="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-lg"
              >
                Lưu thay đổi
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Drive Import Modal */}
      {driveModalOpen && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-lg font-semibold text-slate-900">Nhập video từ Google Drive</h2>
              <button onClick={() => setDriveModalOpen(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Link hoặc File ID Google Drive</label>
                <input
                  type="text"
                  placeholder="https://drive.google.com/file/d/.../view"
                  value={driveUrl}
                  onChange={(e) => setDriveUrl(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Tiêu đề (tùy chọn)</label>
                <input
                  type="text"
                  placeholder="Để trống sẽ lấy tên file gốc"
                  value={driveTitle}
                  onChange={(e) => setDriveTitle(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
            </div>
            <div className="flex justify-end space-x-2 pt-3 border-t border-slate-200">
              <button onClick={() => setDriveModalOpen(false)} className="px-4 py-2 text-sm text-slate-700 hover:bg-slate-100 rounded-lg">
                Hủy bỏ
              </button>
              <button
                onClick={handleDriveImport}
                disabled={driveImporting}
                className="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-lg disabled:opacity-50"
              >
                {driveImporting ? 'Đang tải về...' : 'Tải về & Nhập'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Schedule Modal */}
      {selectedVideo && scheduleModalOpen && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-lg font-semibold text-slate-900">Lên lịch xuất bản video</h2>
              <button onClick={() => setScheduleModalOpen(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Chọn kênh xuất bản</label>
                <select
                  value={scheduleChannelId}
                  onChange={(e) => setScheduleChannelId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                >
                  <option value="">-- Chọn kênh YouTube --</option>
                  {channels.map(c => (
                    <option key={c.id} value={c.id}>{c.display_name} ({c.youtube_channel_id})</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 uppercase mb-1">Múi giờ đặt lịch</label>
                <select
                  value={scheduleTimezone}
                  onChange={(e) => setScheduleTimezone(e.target.value as 'Asia/Ho_Chi_Minh' | 'Europe/London')}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                >
                  <option value="Asia/Ho_Chi_Minh">Việt Nam (Asia/Ho_Chi_Minh — GMT+7)</option>
                  <option value="Europe/London">Vương quốc Anh / UK (Europe/London — GMT/BST)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 uppercase mb-1">
                  Thời gian đăng ({scheduleTimezone === 'Europe/London' ? 'Giờ UK' : 'Giờ Việt Nam'})
                </label>
                <input
                  type="datetime-local"
                  value={scheduleDate}
                  onChange={(e) => setScheduleDate(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:ring-brand-500"
                />
              </div>
            </div>
            <div className="flex justify-between items-center pt-4 border-t border-slate-200">
              <button
                type="button"
                onClick={handleUploadNowSubmit}
                className="px-3 py-2 text-sm font-medium text-brand-700 bg-brand-50 hover:bg-brand-100 rounded-lg inline-flex items-center"
              >
                <Play className="w-3.5 h-3.5 mr-1 fill-current" />
                Đăng ngay
              </button>
              <div className="flex space-x-2">
                <button
                  onClick={() => setScheduleModalOpen(false)}
                  className="px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 rounded-lg"
                >
                  Hủy bỏ
                </button>
                <button
                  onClick={handleScheduleSubmit}
                  className="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-lg"
                >
                  Xác nhận lên lịch
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

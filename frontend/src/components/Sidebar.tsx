import React from 'react';
import {
  LayoutDashboard,
  Tv,
  Film,
  CalendarClock,
  History,
  Settings as SettingsIcon,
  Server
} from 'lucide-react';

interface SidebarProps {
  currentTab: string;
  onSelectTab: (tab: string) => void;
  systemStatus: {
    healthy: boolean;
    mcpAvailable: boolean;
  };
}

export const Sidebar: React.FC<SidebarProps> = ({ currentTab, onSelectTab, systemStatus }) => {
  const menuItems = [
    { id: 'dashboard', label: 'Tổng quan', icon: LayoutDashboard },
    { id: 'channels', label: 'Kênh YouTube', icon: Tv },
    { id: 'videos', label: 'Quản lý Video', icon: Film },
    { id: 'schedule', label: 'Hàng đợi & Lịch', icon: CalendarClock },
    { id: 'history', label: 'Lịch sử tải lên', icon: History },
    { id: 'settings', label: 'Cấu hình hệ thống', icon: SettingsIcon },
  ];

  return (
    <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col border-r border-slate-800">
      <div className="h-16 flex items-center px-6 border-b border-slate-800">
        <Server className="w-6 h-6 text-brand-400 mr-3" />
        <span className="font-bold text-lg tracking-tight">DangVideoTuDong</span>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1">
        {menuItems.map((item) => {
          const Icon = item.icon;
          const isActive = currentTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`w-full flex items-center px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-brand-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60'
              }`}
            >
              <Icon className="w-4 h-4 mr-3 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800 space-y-2 text-xs">
        <div className="flex items-center justify-between text-slate-400">
          <span>Backend API</span>
          <span className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium ${
            systemStatus.healthy ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-red-950 text-red-400 border border-red-800'
          }`}>
            <span className={`w-1.5 h-1.5 rounded-full mr-1.5 ${systemStatus.healthy ? 'bg-emerald-400' : 'bg-red-400'}`} />
            {systemStatus.healthy ? 'Kết nối OK' : 'Mất kết nối'}
          </span>
        </div>
        <div className="flex items-center justify-between text-slate-400">
          <span>Engine MCP</span>
          <span className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium ${
            systemStatus.mcpAvailable ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-amber-950 text-amber-400 border border-amber-800'
          }`}>
            <span className={`w-1.5 h-1.5 rounded-full mr-1.5 ${systemStatus.mcpAvailable ? 'bg-emerald-400' : 'bg-amber-400'}`} />
            {systemStatus.mcpAvailable ? 'Sẵn sàng' : 'Chưa cài'}
          </span>
        </div>
      </div>
    </aside>
  );
};

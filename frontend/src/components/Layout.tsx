import React from 'react';
import { Sidebar } from './Sidebar';

interface LayoutProps {
  currentTab: string;
  onSelectTab: (tab: string) => void;
  systemStatus: {
    healthy: boolean;
    mcpAvailable: boolean;
  };
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({
  currentTab,
  onSelectTab,
  systemStatus,
  children
}) => {
  return (
    <div className="flex h-screen bg-slate-50 overflow-hidden">
      <Sidebar
        currentTab={currentTab}
        onSelectTab={onSelectTab}
        systemStatus={systemStatus}
      />
      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        <main className="flex-1 p-8">
          {children}
        </main>
      </div>
    </div>
  );
};

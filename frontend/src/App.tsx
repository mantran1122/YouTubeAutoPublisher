import { useState, useEffect } from 'react';
import { Layout } from './components/Layout';
import { DashboardPage } from './pages/DashboardPage';
import { ChannelsPage } from './pages/ChannelsPage';
import { VideosPage } from './pages/VideosPage';
import { SchedulePage } from './pages/SchedulePage';
import { HistoryPage } from './pages/HistoryPage';
import { SettingsPage } from './pages/SettingsPage';
import { api } from './api/client';

const validTabs = ['dashboard', 'channels', 'videos', 'schedule', 'history', 'settings'];

function tabFromPath() {
  const tab = window.location.pathname.replace(/^\/+|\/+$/g, '');
  return validTabs.includes(tab) ? tab : 'dashboard';
}

export function App() {
  const [currentTab, setCurrentTab] = useState(tabFromPath);

  const selectTab = (tab: string) => {
    window.history.pushState({}, '', tab === 'dashboard' ? '/' : `/${tab}`);
    setCurrentTab(tab);
  };

  useEffect(() => {
    const handlePopState = () => setCurrentTab(tabFromPath());
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);
  const [systemStatus, setSystemStatus] = useState({
    healthy: false,
    mcpAvailable: false
  });

  const checkStatus = async () => {
    try {
      const data = await api.getHealth();
      setSystemStatus({
        healthy: data.status === 'healthy',
        mcpAvailable: data.mcp_binary_installed
      });
    } catch {
      setSystemStatus({
        healthy: false,
        mcpAvailable: false
      });
    }
  };

  useEffect(() => {
    checkStatus();
    const interval = setInterval(checkStatus, 15000);
    return () => clearInterval(interval);
  }, []);

  const renderContent = () => {
    switch (currentTab) {
      case 'dashboard':
        return <DashboardPage />;
      case 'channels':
        return <ChannelsPage />;
      case 'videos':
        return <VideosPage />;
      case 'schedule':
        return <SchedulePage />;
      case 'history':
        return <HistoryPage />;
      case 'settings':
        return <SettingsPage />;
      default:
        return <DashboardPage />;
    }
  };

  return (
    <Layout
      currentTab={currentTab}
      onSelectTab={selectTab}
      systemStatus={systemStatus}
    >
      {renderContent()}
    </Layout>
  );
}

export default App;

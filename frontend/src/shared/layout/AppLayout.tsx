import { useMemo, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { useSession } from '@/shared/hooks/useSession';
import ScopedStaffWorkspace from './ScopedStaffWorkspace';
import PortalCompanyWorkspace from './PortalCompanyWorkspace';
import { isPortalOnly } from './navigation';
import AppSidebar from './AppSidebar';
import AppHeader from './AppHeader';
import Breadcrumb from './Breadcrumb';
import { PageHeadingContext, type PageHeading } from './pageHeading';

export default function AppLayout() {
  const { data: session } = useSession();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [heading, setHeading] = useState<PageHeading>(null);
  const trail = useMemo(() => ({ heading, setHeading }), [heading]);

  return (
    <PageHeadingContext.Provider value={trail}>
    <div className="flex h-full min-h-0 flex-col bg-slate-50">
      <AppHeader onMenuClick={() => setSidebarOpen(true)} />
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <AppSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
        <main className="flex min-w-0 flex-1 flex-col overflow-y-auto">
          <Breadcrumb />
          {session && isPortalOnly(session.roles) ? <PortalCompanyWorkspace session={session} />
            : session?.scoped_msp ? <ScopedStaffWorkspace session={session} /> : <Outlet />}
        </main>
      </div>
    </div>
    </PageHeadingContext.Provider>
  );
}

import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import { useSession } from '@/shared/hooks/useSession';
import { findNavItem, getPagesForRoles, scopedStaffSections } from './navigation';
import { usePageHeading } from './pageHeading';

const crumbLink =
  'rounded-sm text-slate-500 transition-colors hover:text-blue-600 hover:underline underline-offset-2';

const Breadcrumb: React.FC = () => {
  const { pathname } = useLocation();
  const { data: session } = useSession();
  const { heading } = usePageHeading();

  const pages = session?.scoped_msp
    ? scopedStaffSections.flatMap((section) => section.items)
    : getPagesForRoles(session?.roles);
  const current = findNavItem(pathname, pages);
  const home = pages[0];
  const isHome = current.id === home?.id;

  return (
    <div className="px-6 pt-6">
      {/* on the home page the trail would only repeat the title below it */}
      {(!isHome || heading) && <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-xs">
        <Link to={home?.path ?? '/msp'} className={crumbLink}>
          {home?.label ?? 'Home'}
        </Link>

        {!isHome && (
          <>
            <ChevronRight size={13} className="shrink-0 text-slate-300" />
            {heading ? (
              <Link to={current.path} className={crumbLink}>
                {current.label}
              </Link>
            ) : (
              <span aria-current="page" className="font-medium text-slate-700">
                {current.label}
              </span>
            )}
          </>
        )}

        {/* a detail page names what is open, and carries its own title below */}
        {heading && (
          <>
            <ChevronRight size={13} className="shrink-0 text-slate-300" />
            <span aria-current="page" className="truncate font-medium text-slate-700">
              {heading.crumb}
            </span>
          </>
        )}
      </nav>}

      {!heading && (
        <h1 className={`truncate text-2xl font-semibold tracking-tight text-slate-900 ${isHome ? '' : 'mt-1.5'}`}>{current.label}</h1>
      )}
    </div>
  );
};

export default Breadcrumb;

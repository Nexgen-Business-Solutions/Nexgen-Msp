import { useEffect } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { SessionContext } from '@/lib/api/session';
import { usePortalFilters } from '@/features/portal/store/usePortalFilters';

/** A company choice is a navigation so an open draft gets to finish its leave guard. */
export default function PortalCompanyWorkspace({ session }: { session: SessionContext }) {
  const location = useLocation();
  const navigate = useNavigate();
  const selected = usePortalFilters((state) => state.customer);
  const setCustomer = usePortalFilters((state) => state.setCustomer);
  const companies = session.customers;
  const params = new URLSearchParams(location.search);
  const requested = params.get('company') ?? params.get('scope');
  const customer = requested
    ? companies.includes(requested) ? requested : null
    : selected && companies.includes(selected) ? selected : companies.length === 1 ? companies[0] : null;

  useEffect(() => () => setCustomer(null), [session.user, setCustomer]);

  useEffect(() => {
    if (selected !== customer) setCustomer(customer);
  }, [selected, customer, setCustomer]);

  return <>
    <div className="mx-6 mt-4 flex flex-wrap items-center gap-2">
      <label htmlFor="portal-company-workspace" className="text-sm font-medium text-slate-700">Company workspace</label>
      <select
        id="portal-company-workspace"
        value={customer ?? ''}
        className="min-w-0 max-w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
        onChange={(event) => {
          const next = event.target.value;
          if (next !== customer && companies.includes(next)) {
            if (!customer) {
              const query = new URLSearchParams(location.search);
              query.set('company', next);
              navigate({ pathname: location.pathname, search: query.toString(), hash: location.hash },
                { replace: true, state: location.state });
            } else {
              navigate(`/msp?company=${encodeURIComponent(next)}`);
            }
          }
        }}
      >
        <option value="" disabled>Choose a company</option>
        {companies.map((name) => <option key={name} value={name} translate="no">{name}</option>)}
      </select>
    </div>
    {!customer ? <p className="mx-6 my-4 rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
      {companies.length ? 'Choose a company to open its workspace.' : 'No company is linked to your account.'}
    </p> : selected === customer ? <Outlet /> : null}
  </>;
}

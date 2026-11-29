import { useScopedWorkspace } from '@/shared/layout/useScopedWorkspace';
import BusinessText from '@/shared/components/BusinessText';
import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Eye, FilePlus2, Layers, Search, Users } from 'lucide-react';
import DataTable from '@/shared/components/DataTable';
import RowActionsMenu from '@/shared/components/RowActionsMenu';
import Select from '@/shared/components/Select';
import type { ServicePortfolioRow } from '@/lib/api/portal';
import { useMyApprovalRights, useServicePortfolio } from '../hooks/usePortal';

const AVAILABILITY_TONE: Record<ServicePortfolioRow['availability'], string> = {
  'Available to request': 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  'History only': 'bg-slate-50 text-slate-600 ring-slate-200',
  'Temporarily unavailable': 'bg-amber-50 text-amber-700 ring-amber-200',
};

const SCOPE_LABEL: Record<string, string> = {
  User: 'Per person',
  Device: 'Per machine',
  Both: 'Person or machine',
  Customer: 'Per customer',
};

/** A service is in use when something is actually running, not merely because it is on file. */
const inUse = (row: ServicePortfolioRow) =>
  row.active > 0 || row.suspended > 0 || row.pending_setup > 0;

const VIEWS = [
  ['all', 'All services'],
  ['available', 'Available'],
  ['in_use', 'In use'],
  ['ended', 'Ended'],
] as const;

/**
 * The company's service portfolio: what it may ask for, what it runs, and what it has run.
 *
 * A service that ended stays here. It is part of what this company has had, and hiding it
 * would make the history unreadable the moment the last assignment closed.
 */
export default function PortalServices() {
  const scoped = useScopedWorkspace();
  const rights = useMyApprovalRights();
  const canSubmit = !scoped && rights.data?.can_submit === true;
  const navigate = useNavigate();
  const portfolio = useServicePortfolio();
  const [search, setSearch] = useState('');
  const [view, setView] = useState<(typeof VIEWS)[number][0]>('all');

  const all = useMemo(() => portfolio.data?.rows ?? [], [portfolio.data]);

  const countOf = (scope: (typeof VIEWS)[number][0]) =>
    all.filter((row) =>
      scope === 'available'
        ? row.availability === 'Available to request'
        : scope === 'in_use'
          ? inUse(row)
          : scope === 'ended'
            ? row.ended > 0
            : true
    ).length;

  const rows = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const kept = all.filter((row) =>
      view === 'available'
        ? row.availability === 'Available to request'
        : view === 'in_use'
          ? inUse(row)
          : view === 'ended'
            ? row.ended > 0
            : true
    );

    if (!needle) return kept;

    return kept.filter((row) =>
      `${row.service_name} ${row.service_item}`.toLowerCase().includes(needle)
    );
  }, [all, search, view]);

  const running = all.reduce((sum, row) => sum + row.active, 0);
  const available = all.filter((row) => row.availability === 'Available to request').length;
  const ended = all.filter((row) => row.ended > 0 && !inUse(row)).length;

  // one click each, with the numbers the old cards carried
  const quick: { id: (typeof VIEWS)[number][0]; label: string; value?: number; hint?: string }[] = [
    // not "All services": that is the name of the view picker beside the search
    { id: 'all', label: 'Everything', value: portfolio.data ? all.length : undefined },
    {
      id: 'available',
      label: 'Available to request',
      value: portfolio.data ? available : undefined,
      hint: 'Covered by a live contract and ready',
    },
    {
      id: 'in_use',
      label: 'Active assignments',
      value: portfolio.data ? running : undefined,
      hint: 'Currently running service assignments',
    },
    {
      id: 'ended',
      label: 'History only',
      value: portfolio.data ? ended : undefined,
      hint: 'Ran in the past, nothing running now',
    },
  ];

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <p className="text-sm text-slate-500">
        What your company can ask for, what runs now, and what ran before.
      </p>

      <div className="-mx-1 -mt-3 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
        {quick.map((item) => {
          const selected = view === item.id;

          return (
            <button
              key={item.id}
              type="button"
              aria-pressed={selected}
              title={item.hint}
              onClick={() => setView(item.id)}
              className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-control px-3.5 py-2 text-sm font-medium transition-colors ${
                selected
                  ? 'bg-blue-500 text-white'
                  : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-slate-900'
              }`}
            >
              {item.label}
              {item.value !== undefined && (
                <span
                  className={`rounded-full px-1.5 text-xs font-semibold tabular-nums ${
                    selected ? 'bg-white/20 text-white' : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {item.value}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className="flex items-center gap-3">
        <div className="relative min-w-0 flex-1">
          <Search size={16} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search a service…"
            className="h-10 w-full rounded-control border-0 bg-white pl-10 pr-3 text-sm text-slate-900 shadow-sm outline-none ring-1 ring-slate-200/70 transition placeholder:text-slate-400 focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <Select
          className="w-40 shrink-0 sm:w-48"
          value={view}
          onChange={(value) => setView(value as (typeof VIEWS)[number][0])}
          options={VIEWS.map(([value, label]) => ({
            value,
            label,
            description: `${countOf(value)} ${countOf(value) === 1 ? 'service' : 'services'}`,
          }))}
        />
      </div>

      <DataTable
        title="Service portfolio"
        columns={['Service', 'Availability', 'Active', 'Suspended', 'Ended', 'Scope', '']}
        rowCount={rows.length}
        isLoading={portfolio.isLoading}
        error={portfolio.error}
        emptyLabel={
          all.length > 0
            ? 'No service matches. Clear the search or pick All services.'
            : portfolio.data && !portfolio.data.has_contract
              ? 'No live contract yet, so there is nothing to order. Ask us to set one up.'
              : 'No service is recorded for your company yet.'
        }
        showToolbar={false}
        showPagination={false}
      >
        {rows.map((row) => {
          const onDevices = row.scope === 'Device';
          const holders = `/msp/${onDevices ? 'devices' : 'users'}?service=${encodeURIComponent(
            row.service_item
          )}`;
          const requestable = row.availability === 'Available to request' && canSubmit;

          return (
            <tr key={row.service_item} className="transition-colors hover:bg-slate-50/80">
              <td className="px-4 py-3">
                <p className="text-sm font-semibold text-slate-900">
                  <BusinessText>{row.service_name}</BusinessText>
                </p>
                <p className="mt-0.5 text-xs text-slate-400">
                  <BusinessText>{row.service_item}</BusinessText>
                </p>
              </td>
              <td className="whitespace-nowrap px-4 py-3">
                <span
                  className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${
                    AVAILABILITY_TONE[row.availability]
                  }`}
                >
                  {row.availability}
                </span>
              </td>
              <td className="whitespace-nowrap px-4 py-3 text-sm tabular-nums">
                {row.active > 0 ? (
                  <span className="font-semibold text-emerald-700">{row.active}</span>
                ) : (
                  <span className="text-slate-300">0</span>
                )}
              </td>
              <td className="whitespace-nowrap px-4 py-3 text-sm tabular-nums">
                {row.suspended > 0 ? (
                  <span className="font-semibold text-amber-700">{row.suspended}</span>
                ) : (
                  <span className="text-slate-300">0</span>
                )}
              </td>
              <td className="whitespace-nowrap px-4 py-3 text-sm tabular-nums">
                {row.ended > 0 ? (
                  <span className="font-semibold text-slate-700">{row.ended}</span>
                ) : (
                  <span className="text-slate-300">0</span>
                )}
              </td>
              <td className="whitespace-nowrap px-4 py-3 text-sm text-slate-600">
                <span className="flex items-center gap-1.5">
                  <Layers size={14} className="text-slate-300" />
                  {SCOPE_LABEL[row.scope] ?? row.scope}
                </span>
              </td>
              <td className="whitespace-nowrap px-4 py-3">
                <div className="flex justify-end">
                  {requestable ? (
                    <RowActionsMenu
                      actions={[
                        {
                          label: 'Request change',
                          icon: FilePlus2,
                          onClick: () =>
                            navigate(
                              `/msp/requests/new?service=${encodeURIComponent(row.service_item)}`
                            ),
                        },
                        {
                          label: onDevices ? 'See the machines' : 'See the people',
                          icon: Users,
                          disabled: !inUse(row),
                          onClick: () => navigate(holders),
                        },
                      ]}
                    />
                  ) : (
                    <button
                      type="button"
                      onClick={() => navigate(holders)}
                      disabled={row.total === 0}
                      className="inline-flex items-center gap-1.5 rounded-control bg-white px-3.5 py-2.5 text-xs font-medium text-slate-700 ring-1 ring-slate-200 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:text-slate-300 disabled:hover:bg-white"
                    >
                      <Eye size={13} />
                      View assignments
                    </button>
                  )}
                </div>
              </td>
            </tr>
          );
        })}
      </DataTable>
    </div>
  );
}

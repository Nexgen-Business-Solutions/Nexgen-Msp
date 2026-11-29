import { useScopedWorkspace } from '@/shared/layout/useScopedWorkspace';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ChevronRight, Eye, FilePlus2, SearchX, UserRound } from 'lucide-react';
import TablePagination from '@/shared/components/TablePagination';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import ColumnsModal from '@/shared/components/ColumnsModal';
import { PORTAL_USERS, loadChoice } from '@/shared/exportColumns';
import { PORTAL_USER_LIST } from '@/shared/listColumns';
import StatusBadge from '@/shared/components/StatusBadge';
import type { ClientUser } from '@/lib/api/portal';
import RowActionsMenu from '@/shared/components/RowActionsMenu';
import { formatDate } from '@/shared/lib/formatDate';
import * as portal from '@/lib/api/portal';
import { useClientUserPage, usePortalFilterOptions, usePortalSummary, useSubscribedServices } from '../hooks/usePortal';
import { useMyApprovalRights } from '../hooks/usePortal';
import { usePortalFilters } from '../store/usePortalFilters';

const EMPTY: FilterState = { status: '', service: '' };

type View = {
  id: string;
  label: string;
  status: string;
  count?: 'active_client_users' | 'disabled_client_users' | 'client_users';
};

// the handful of cuts people reach for, one click each, instead of cards and a filter sheet
const VIEWS: View[] = [
  { id: 'all', label: 'Everyone', status: '', count: 'client_users' },
  { id: 'active', label: 'Active', status: 'Active', count: 'active_client_users' },
  { id: 'disabled', label: 'Disabled', status: 'Disabled', count: 'disabled_client_users' },
];

export default function PortalUsers() {
  const scoped = useScopedWorkspace();
  const [picking, setPicking] = useState(false);
  const [choosingColumns, setChoosingColumns] = useState(false);
  // what this person chose to see, kept in their browser
  const [shown, setShown] = useState(() => loadChoice(PORTAL_USER_LIST).columns);
  const rights = useMyApprovalRights();
  const canSubmit = !scoped && rights.data?.can_submit !== false;
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [filters, setFilters] = useState<FilterState>({
    ...EMPTY,
    status: params.get('status') ?? '',
    service: params.get('service') ?? '',
  });
  const [search, setSearch] = useState('');
  const [start, setStart] = useState(0);
  const [pageLength, setPageLength] = useState(20);

  const summary = usePortalSummary();
  const services = useSubscribedServices();
  // staff read a customer's register through the portal: the sheet is that customer's too
  const customer = usePortalFilters((state) => state.customer);
  const filterOptions = usePortalFilterOptions();
  const list = useClientUserPage({
    search: search || undefined,
    status: (filters.status as string) || undefined,
    service: (filters.service as string) || undefined,
    start,
    page_length: pageLength,
  });

  const rows = list.data?.rows ?? [];
  const labels = Object.fromEntries(PORTAL_USER_LIST.columns.map((column) => [column.key, column.label]));
  const span = shown.length + 2;
  const open = (row: ClientUser) => navigate(`/msp/users/${row.name}`);

  const cell = (key: string, row: ClientUser) => {
    switch (key) {
      case 'user':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <div className="flex items-center gap-3">
              <span
                aria-hidden
                className="grid size-9 shrink-0 place-items-center rounded-full bg-blue-50 text-blue-600 ring-1 ring-blue-100"
              >
                <UserRound size={16} strokeWidth={1.75} />
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-900">{row.full_name}</p>
                {row.username && <p className="mt-0.5 text-xs text-slate-500">{row.username}</p>}
                {row.email && <p className="text-xs text-slate-400">{row.email}</p>}
              </div>
            </div>
          </td>
        );
      case 'status':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <StatusBadge value={row.lifecycle_status} />
          </td>
        );
      case 'devices':
        return (
          <td key={key} className="max-w-[14rem] px-4 py-3">
            {row.hostnames ? (
              <>
                <p className="truncate text-sm text-slate-700" title={row.hostnames}>
                  {row.hostnames}
                </p>
                {row.device_type && <p className="text-xs text-slate-400">{row.device_type}</p>}
              </>
            ) : (
              <span className="text-sm text-slate-400">None</span>
            )}
          </td>
        );
      case 'active_services':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span className="inline-flex min-w-[2rem] justify-center rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 tabular-nums ring-1 ring-emerald-100">
              {row.active_services}
            </span>
          </td>
        );
      case 'suspended_services':
      case 'ended_services':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span
              className={`inline-flex min-w-[2rem] justify-center rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${
                row[key] ? 'bg-slate-100 text-slate-600 ring-1 ring-slate-200' : 'bg-transparent text-slate-300'
              }`}
            >
              {row[key]}
            </span>
          </td>
        );
      case 'open_requests':
      case 'current_devices':
      case 'personal_services':
      case 'device_services':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span
              className={`inline-flex min-w-[2rem] justify-center rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${
                row[key]
                  ? key === 'open_requests'
                    ? 'bg-blue-50 text-blue-700 ring-1 ring-blue-100'
                    : 'bg-slate-100 text-slate-600 ring-1 ring-slate-200'
                  : 'bg-transparent text-slate-300'
              }`}
            >
              {row[key] ?? 0}
            </span>
          </td>
        );
      case 'start_date':
      case 'disabled_date':
      case 'last_billed_on':
      case 'covered_until':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm tabular-nums text-slate-600">
            {formatDate(row[key])}
          </td>
        );
      default: {
        const value = row[key as 'username' | 'department' | 'serial_numbers' | 'services'];

        return (
          <td key={key} className="max-w-[16rem] px-4 py-3 text-sm text-slate-600">
            {value ? <span className="line-clamp-2" title={value}>{value}</span> : <span className="text-slate-400">N/A</span>}
          </td>
        );
      }
    }
  };

  const apply = (values: FilterState) => {
    setFilters({ ...EMPTY, ...values });
    setStart(0);
  };
  const clear = () => {
    apply(EMPTY);
    setSearch('');
  };

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
        {VIEWS.map((view) => {
          const selected = (filters.status ?? '') === view.status;
          const value = view.count ? summary.data?.[view.count] : undefined;

          return (
            <button
              key={view.id}
              type="button"
              aria-pressed={selected}
              onClick={() => apply({ ...filters, status: view.status })}
              className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-control px-3.5 py-2 text-sm font-medium transition-colors ${
                selected
                  ? 'bg-blue-500 text-white'
                  : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-slate-900'
              }`}
            >
              {view.label}
              {value !== undefined && (
                <span
                  className={`rounded-full px-1.5 text-xs font-semibold tabular-nums ${
                    selected ? 'bg-white/20 text-white' : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {value}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <FilterBar
        values={filters}
        search={search}
        searchPlaceholder="Search by name, username or email"
        subtitle="Narrow the list further."
        inline={['service', 'status']}
        onSearch={(value) => {
          setSearch(value);
          setStart(0);
        }}
        onApply={apply}
        onClear={clear}
        onExport={() => setPicking(true)}
        onColumns={() => setChoosingColumns(true)}
        fields={[
          {
            key: 'service',
            label: 'Service',
            kind: 'select',
            allLabel: 'Any service',
            protect: true,
            options: (services.data?.services ?? []).map((row) => ({
              value: row.service_item,
              label: row.item_name,
            })),
          },
          {
            key: 'status',
            label: 'Status',
            kind: 'select',
            allLabel: 'All statuses',
            options: (filterOptions.data?.user_statuses ?? []).map((value) => ({
              value,
              label: value,
            })),
          },
        ]}
      />

      <div className="overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
        <div className="max-h-[62vh] overflow-auto px-2 pb-1 sm:px-3">
          <table className="w-full">
            <thead className="[&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:bg-white">
              <tr>
                {[...shown, 'actions', 'open'].map((key) => (
                  <th
                    key={key}
                    className="whitespace-nowrap border-b border-slate-200 px-4 pb-3 pt-4 text-left text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500"
                  >
                    {labels[key] ?? ''}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!!list.error && (
                <tr>
                  <td colSpan={span} className="px-4 py-12 text-center text-sm text-red-600">
                    {(list.error as Error)?.message || 'Failed to load people.'}
                  </td>
                </tr>
              )}

              {!list.error && list.isLoading && (
                <tr>
                  <td colSpan={span} className="px-4 py-12">
                    <div className="flex items-center justify-center gap-3 text-sm text-slate-500">
                      <span className="size-5 animate-spin rounded-full border-2 border-blue-100 border-t-blue-500" />
                      Loading…
                    </div>
                  </td>
                </tr>
              )}

              {!list.error && !list.isLoading && rows.length === 0 && (
                <tr>
                  <td colSpan={span} className="px-4 py-12">
                    <div className="flex items-center justify-center gap-3 text-sm text-slate-500">
                      <span className="grid size-9 shrink-0 place-items-center rounded-full bg-slate-50 text-slate-400 ring-1 ring-slate-200">
                        <SearchX className="size-[18px]" strokeWidth={1.75} />
                      </span>
                      No one matches.
                      <button
                        type="button"
                        onClick={clear}
                        className="font-medium text-blue-600 transition-colors hover:text-blue-700"
                      >
                        Clear search and filters
                      </button>
                    </div>
                  </td>
                </tr>
              )}

              {!list.error &&
                !list.isLoading &&
                rows.map((row) => (
                  <tr
                    key={row.name}
                    tabIndex={0}
                    onClick={() => open(row)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' && event.target === event.currentTarget) open(row);
                    }}
                    className="group cursor-pointer transition-colors hover:bg-slate-50/80 focus:bg-slate-50 focus:outline-none"
                  >
                    {shown.map((key) => cell(key, row))}
                    <td className="whitespace-nowrap px-4 py-3" onClick={(event) => event.stopPropagation()}>
                      <div className="flex justify-end">
                        <RowActionsMenu
                          actions={[
                            {
                              label: 'Open profile',
                              icon: Eye,
                              onClick: () => open(row),
                            },
                            ...(canSubmit
                              ? [
                                  {
                                    label: 'Raise a request for them',
                                    icon: FilePlus2,
                                    onClick: () =>
                                      navigate(`/msp/requests/new?client_user=${encodeURIComponent(row.name)}`),
                                  },
                                ]
                              : []),
                          ]}
                        />
                      </div>
                    </td>
                    <td className="w-8 px-2 py-3 text-right">
                      <ChevronRight
                        size={16}
                        aria-hidden
                        className="text-slate-300 transition-colors group-hover:text-slate-500"
                      />
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>

        <TablePagination
          start={start}
          pageLength={pageLength}
          total={list.data?.total ?? 0}
          loading={list.isLoading}
          onPrevious={() => setStart(Math.max(start - pageLength, 0))}
          onNext={() => setStart(start + pageLength)}
          onPageLengthChange={(size) => {
            setPageLength(size);
            setStart(0);
          }}
        />
      </div>

      <ColumnsModal
        open={choosingColumns}
        mode="listing"
        catalogue={PORTAL_USER_LIST}
        onClose={() => setChoosingColumns(false)}
        onConfirm={(choice) => setShown(choice.columns)}
      />

      <ColumnsModal
        open={picking}
        catalogue={PORTAL_USERS}
        onClose={() => setPicking(false)}
        onConfirm={(picks) =>
          portal.exportMyPeople(
            {
              customer: customer || undefined,
              search: search || undefined,
              status: (filters.status as string) || undefined,
              service: (filters.service as string) || undefined,
            },
            picks
          )
        }
      />
    </div>
  );
}

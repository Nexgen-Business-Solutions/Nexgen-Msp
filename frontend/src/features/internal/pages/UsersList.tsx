import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import * as internal from '@/lib/api/internal';
import { ChevronRight, Plus, SearchX, UserRound } from 'lucide-react';
import TablePagination from '@/shared/components/TablePagination';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import ColumnsModal from '@/shared/components/ColumnsModal';
import { INTERNAL_USERS, loadChoice } from '@/shared/exportColumns';
import { INTERNAL_USER_LIST } from '@/shared/listColumns';
import type { UserRow } from '@/lib/api/internal';
import StatusBadge from '@/shared/components/StatusBadge';
import NewUserModal from '../components/NewUserModal';
import { useUserFilterOptions, useUserFilters, useUserList, useUserStats } from '../hooks/useUsers';

const COVERAGE_OPTIONS = [
  { value: 'no_device', label: 'No device', description: 'Active, but holds no device' },
  { value: 'no_personal_service', label: 'No service of their own', description: 'Active, with no personal service' },
  { value: 'no_service', label: 'Device without a service', description: 'Holds a device that has no service on it' },
  {
    value: 'disabled_with_personal_services',
    label: 'Disabled, still has services',
    description: 'Disabled or archived, but personal services are still open',
  },
  {
    value: 'disabled_holding_device',
    label: 'Disabled, still has a device',
    description: 'Disabled or archived, but still recorded as holding a device',
  },
  { value: 'open_requests', label: 'Has open requests', description: 'A request for them is in progress' },
  {
    value: 'needs_attention',
    label: 'Needs attention',
    description: 'A missing serial number, or disabled with open personal services',
  },
];

type View = {
  id: string;
  label: string;
  status: string;
  coverage: string;
  count?: keyof internal.UserStats;
  /** a count above zero here is something to clear up, not just a number */
  alert?: boolean;
};

// the handful of cuts people reach for, one click each, instead of cards and a filter sheet
const VIEWS: View[] = [
  { id: 'all', label: 'Everyone', status: '', coverage: '' },
  { id: 'active', label: 'Active', status: 'Active', coverage: '', count: 'active_users' },
  { id: 'no_device', label: 'No device', status: '', coverage: 'no_device', count: 'without_device' },
  {
    id: 'disabled_services',
    label: 'Disabled, still has services',
    status: '',
    coverage: 'disabled_with_personal_services',
    count: 'disabled_with_personal_services',
    alert: true,
  },
  {
    id: 'disabled_device',
    label: 'Disabled, still has a device',
    status: '',
    coverage: 'disabled_holding_device',
    count: 'disabled_holding_device',
    alert: true,
  },
];

const fmtDate = (value?: string | null) => (value ? String(value).slice(0, 10) : 'N/A');

export default function UsersList() {
  const [picking, setPicking] = useState(false);
  const [choosingColumns, setChoosingColumns] = useState(false);
  // what this person chose to see, kept in their browser
  const [shown, setShown] = useState(() => loadChoice(INTERNAL_USER_LIST).columns);
  const navigate = useNavigate();
  const [newUserOpen, setNewUserOpen] = useState(false);
  const { filters, patch, clear } = useUserFilters();
  const options = useUserFilterOptions();
  // the cards describe the whole population; a filter narrows the list below, never them
  const stats = useUserStats();
  // what the list (and its export) is narrowed to
  const listParams = {
    search: filters.search || undefined,
    customer: filters.customer || undefined,
    status: filters.status || undefined,
    department: filters.department || undefined,
    service: filters.service || undefined,
    coverage: filters.coverage || undefined,
  };
  const list = useUserList(filters);

  const rows = list.data?.rows ?? [];
  const labels = Object.fromEntries(INTERNAL_USER_LIST.columns.map((column) => [column.key, column.label]));
  const span = shown.length + 1;
  const open = (row: UserRow) => navigate(`/msp/users/${row.name}`);

  const count = (value: number, tone: string) => (
    <span
      className={`inline-flex min-w-[2rem] justify-center rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${
        value ? tone : 'bg-transparent text-slate-300'
      }`}
    >
      {value}
    </span>
  );

  const cell = (key: string, row: UserRow) => {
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
                {row.email && <p className="mt-0.5 text-xs text-slate-500">{row.email}</p>}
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
            <span
              title={`${row.personal_services ?? 0} of their own · ${row.device_services ?? 0} on the machines they hold`}
              className="inline-flex min-w-[2rem] justify-center rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 tabular-nums ring-1 ring-emerald-100"
            >
              {row.active_services}
            </span>
          </td>
        );
      case 'suspended_services':
      case 'ended_services':
      case 'personal_services':
      case 'device_services':
      case 'current_devices':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            {count(row[key], 'bg-slate-100 text-slate-600 ring-1 ring-slate-200')}
          </td>
        );
      case 'open_requests':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            {count(row.open_requests, 'bg-blue-50 text-blue-700 ring-1 ring-blue-100')}
          </td>
        );
      case 'start_date':
      case 'disabled_date':
      case 'last_billed_on':
      case 'covered_until':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm tabular-nums text-slate-600">
            {fmtDate(row[key])}
          </td>
        );
      default: {
        const value = row[key as 'username' | 'department' | 'customer' | 'serial_numbers' | 'services'];

        return (
          <td key={key} className="max-w-[16rem] px-4 py-3 text-sm text-slate-600">
            {value ? <span className="line-clamp-2" title={value}>{value}</span> : <span className="text-slate-400">N/A</span>}
          </td>
        );
      }
    }
  };

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
          {VIEWS.map((view) => {
            const selected = filters.status === view.status && filters.coverage === view.coverage;
            const value = view.count ? stats.data?.[view.count] : undefined;

            return (
              <button
                key={view.id}
                type="button"
                aria-pressed={selected}
                onClick={() => patch({ status: view.status, coverage: view.coverage })}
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
                      selected
                        ? 'bg-white/20 text-white'
                        : view.alert && value > 0
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {value}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => setNewUserOpen(true)}
          className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600"
        >
          <Plus size={15} />
          New user
        </button>
      </div>

      <FilterBar
        values={filters as unknown as FilterState}
        search={filters.search}
        searchPlaceholder="Search by name, email, device or serial number"
        subtitle="Narrow the list further."
        inline={['customer', 'department']}
        onSearch={(value) => patch({ search: value })}
        onApply={(values) =>
          patch({
            customer: (values.customer as string) ?? '',
            status: (values.status as string) ?? '',
            department: (values.department as string) ?? '',
            service: (values.service as string) ?? '',
            coverage: (values.coverage as string) ?? '',
          })
        }
        onClear={clear}
        onExport={() => setPicking(true)}
        onColumns={() => setChoosingColumns(true)}
        fields={[
          {
            key: 'customer',
            label: 'Customer',
            kind: 'select',
            allLabel: 'All customers',
            options: (options.data?.customers ?? []).map((value) => ({ value, label: value })),
          },
          {
            key: 'status',
            label: 'Status',
            kind: 'select',
            allLabel: 'All statuses',
            options: (options.data?.statuses ?? []).map((value) => ({ value, label: value })),
          },
          {
            key: 'department',
            label: 'Department',
            kind: 'select',
            allLabel: 'All departments',
            options: (options.data?.departments ?? []).map((value) => ({ value, label: value })),
          },
          {
            key: 'service',
            label: 'Service',
            kind: 'select',
            allLabel: 'Any service',
            options: options.data?.services ?? [],
          },
          {
            key: 'coverage',
            label: 'Situation',
            kind: 'select',
            allLabel: 'Any situation',
            options: COVERAGE_OPTIONS,
          },
        ]}
      />

      <div className="overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
        <div className="max-h-[62vh] overflow-auto px-2 pb-1 sm:px-3">
          <table className="w-full">
            <thead className="[&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:bg-white">
              <tr>
                {[...shown, ''].map((key) => (
                  <th
                    key={key || 'actions'}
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
                    {(list.error as Error)?.message || 'Failed to load users.'}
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
                      if (event.key === 'Enter') open(row);
                    }}
                    className="group cursor-pointer transition-colors hover:bg-slate-50/80 focus:bg-slate-50 focus:outline-none"
                  >
                    {shown.map((key) => cell(key, row))}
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
          start={filters.start}
          pageLength={filters.pageLength}
          total={list.data?.total ?? 0}
          loading={list.isLoading}
          onPrevious={() => patch({ start: Math.max(filters.start - filters.pageLength, 0) })}
          onNext={() => patch({ start: filters.start + filters.pageLength })}
          onPageLengthChange={(size) => patch({ pageLength: size, start: 0 })}
        />
      </div>

      <NewUserModal
        open={newUserOpen}
        onClose={() => setNewUserOpen(false)}
        onCreated={(clientUser) => {
          setNewUserOpen(false);
          navigate(`/msp/users/${clientUser}`);
        }}
      />

      <ColumnsModal
        open={choosingColumns}
        mode="listing"
        catalogue={INTERNAL_USER_LIST}
        onClose={() => setChoosingColumns(false)}
        onConfirm={(choice) => setShown(choice.columns)}
      />

      <ColumnsModal
        open={picking}
        catalogue={INTERNAL_USERS}
        onClose={() => setPicking(false)}
        onConfirm={(picks) => internal.exportUsers(listParams, picks)}
      />
    </div>
  );
}

import { useScopedWorkspace } from '@/shared/layout/useScopedWorkspace';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, ChevronRight, FilePlus2, FileText, SearchX, ShieldCheck } from 'lucide-react';
import TablePagination from '@/shared/components/TablePagination';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import StatusBadge from '@/shared/components/StatusBadge';
import { formatDate } from '@/shared/lib/formatDate';
import type { ServiceRequest } from '@/lib/api/portal';
import {
  useMyApprovalRights,
  usePortalRequestList,
  usePortalRequestOptions,
} from '../hooks/usePortal';

const COLUMNS = ['Request', 'Type', 'Priority', 'Status', 'Raised', ''];

const fmtDate = (value?: string | null) => formatDate(value);

const EMPTY: FilterState = { status: '', priority: '', request_type: '' };

const AWAITING = 'Awaiting Customer Approval';

// one-click cuts by status; each shows only when requests can be in that status here
const STATUS_VIEWS = [
  { status: 'Submitted', label: 'Sent to Nexgen' },
  { status: 'In Progress', label: 'In progress' },
  { status: 'Completed', label: 'Completed' },
  { status: 'Rejected', label: 'Rejected' },
];

export default function PortalRequests() {
  const scoped = useScopedWorkspace();
  const navigate = useNavigate();
  const options = usePortalRequestOptions();
  const rights = useMyApprovalRights();

  const [filters, setFilters] = useState<FilterState>(EMPTY);
  const [search, setSearch] = useState('');
  const [start, setStart] = useState(0);
  const [pageLength, setPageLength] = useState(20);

  const list = usePortalRequestList({
    status: (filters.status as string) || undefined,
    priority: (filters.priority as string) || undefined,
    request_type: (filters.request_type as string) || undefined,
    search: search || undefined,
    start,
    page_length: pageLength,
  });

  const rows = list.data?.rows ?? [];

  const apply = (values: FilterState) => {
    setFilters(values);
    setStart(0);
  };

  const awaiting = rights.data?.can_approve ? rights.data.awaiting : 0;
  const statuses = options.data?.statuses ?? [];
  const filtered = Boolean(search) || Object.values(filters).some(Boolean);
  const span = COLUMNS.length;

  const views = [
    { id: 'all', label: 'All requests', status: '' },
    ...(rights.data?.can_approve
      ? [{ id: 'awaiting', label: 'Waiting for your approval', status: AWAITING, count: awaiting, alert: true }]
      : []),
    ...STATUS_VIEWS.filter((view) => statuses.includes(view.status)).map((view) => ({ id: view.status, ...view })),
  ] as { id: string; label: string; status: string; count?: number; alert?: boolean }[];

  const open = (row: ServiceRequest) =>
    navigate(
      row.status === 'Draft' && !scoped
        ? `/msp/requests/new?draft=${encodeURIComponent(row.name)}`
        : `/msp/requests/${row.name}`
    );

  const clear = () => {
    setSearch('');
    apply(EMPTY);
  };

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      {awaiting > 0 && (
        <button
          type="button"
          onClick={() => apply({ ...EMPTY, status: AWAITING })}
          className="group flex w-full flex-col gap-3 rounded-2xl bg-amber-50 px-5 py-4 text-left ring-1 ring-amber-200 transition-colors hover:bg-amber-100/60 sm:flex-row sm:items-center sm:justify-between"
        >
          <span className="flex items-start gap-3">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-white text-amber-600 ring-1 ring-amber-200">
              <ShieldCheck className="size-5" strokeWidth={1.75} />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-semibold text-amber-900">
                {awaiting} request{awaiting > 1 ? 's' : ''} waiting for your approval
              </span>
              <span className="mt-0.5 block text-sm text-amber-800">
                They reach Nexgen only once you have approved them.
              </span>
            </span>
          </span>
          <span className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-control bg-white px-3.5 py-2 text-sm font-medium text-amber-800 ring-1 ring-amber-200 transition-colors group-hover:bg-amber-50 sm:self-auto">
            Review them
            <ArrowRight size={14} />
          </span>
        </button>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
          {views.map((view) => {
            const selected = filters.status === view.status && !filters.priority && !filters.request_type;

            return (
              <button
                key={view.id}
                type="button"
                aria-pressed={selected}
                onClick={() => apply({ ...EMPTY, status: view.status })}
                className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-control px-3.5 py-2 text-sm font-medium transition-colors ${
                  selected
                    ? 'bg-blue-500 text-white'
                    : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                {view.label}
                {view.count !== undefined && (
                  <span
                    className={`rounded-full px-1.5 text-xs font-semibold tabular-nums ${
                      selected
                        ? 'bg-white/20 text-white'
                        : view.alert && view.count > 0
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {view.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {!scoped && rights.data?.can_submit === true && (
          <button
            type="button"
            onClick={() => navigate('/msp/requests/new')}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600"
          >
            <FilePlus2 size={15} />
            New request
          </button>
        )}
      </div>

      <FilterBar
        values={filters}
        search={search}
        searchPlaceholder="Search a request by its number"
        subtitle="Narrow the list further."
        inline={['status', 'request_type']}
        onSearch={(value) => {
          setSearch(value);
          setStart(0);
        }}
        onApply={apply}
        onClear={() => apply(EMPTY)}
        fields={[
          {
            key: 'status',
            label: 'Status',
            kind: 'select',
            allLabel: 'All statuses',
            options: statuses.map((value) => ({ value, label: value })),
          },
          {
            key: 'priority',
            label: 'Priority',
            kind: 'select',
            allLabel: 'Any priority',
            options: (options.data?.priorities ?? []).map((value) => ({ value, label: value })),
          },
          {
            key: 'request_type',
            label: 'Type',
            kind: 'select',
            allLabel: 'Any type',
            options: (options.data?.request_types ?? []).map((value) => ({ value, label: value })),
          },
        ]}
      />

      <div className="overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
        <div className="max-h-[62vh] overflow-auto px-2 pb-1 sm:px-3">
          <table className="w-full">
            <thead className="[&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:bg-white">
              <tr>
                {COLUMNS.map((column) => (
                  <th
                    key={column || 'open'}
                    className="whitespace-nowrap border-b border-slate-200 px-4 pb-3 pt-4 text-left text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500"
                  >
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!!list.error && (
                <tr>
                  <td colSpan={span} className="px-4 py-12 text-center text-sm text-red-600">
                    {(list.error as Error)?.message || 'Failed to load requests.'}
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
                      {filtered ? (
                        <>
                          No request matches.
                          <button
                            type="button"
                            onClick={clear}
                            className="font-medium text-blue-600 transition-colors hover:text-blue-700"
                          >
                            Clear search and filters
                          </button>
                        </>
                      ) : (
                        'No request yet.'
                      )}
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
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="flex items-center gap-3">
                        <span
                          aria-hidden
                          className="grid size-9 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600 ring-1 ring-blue-100"
                        >
                          <FileText size={16} strokeWidth={1.75} />
                        </span>
                        <span className="text-sm font-semibold text-slate-900">{row.name}</span>
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-sm text-slate-700">{row.request_type}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <StatusBadge value={row.priority} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <StatusBadge value={row.status} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-sm tabular-nums text-slate-500">
                      {fmtDate(row.creation)}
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
    </div>
  );
}

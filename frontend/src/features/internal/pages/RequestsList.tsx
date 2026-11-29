import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import * as internal from '@/lib/api/internal';
import { ChevronRight, FileText, Plus, SearchX } from 'lucide-react';
import StatusBadge from '@/shared/components/StatusBadge';
import TablePagination from '@/shared/components/TablePagination';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import ColumnsModal from '@/shared/components/ColumnsModal';
import { INTERNAL_REQUESTS, loadChoice } from '@/shared/exportColumns';
import { INTERNAL_REQUEST_LIST } from '@/shared/listColumns';
import type { RequestRow, RequestStats } from '@/lib/api/internal';
import { formatDate } from '@/shared/lib/formatDate';
import {
  useRequestFilterOptions,
  useRequestFilters,
  useRequestList,
  useRequestStats,
} from '../hooks/useRequests';

type View = {
  id: string;
  label: string;
  scope: string;
  status: string;
  count?: (stats: RequestStats) => number;
  /** a count above zero here is something to deal with first, not just a number */
  alert?: boolean;
};

// the cuts of the queue people reach for, one click each, instead of cards and a filter sheet
const VIEWS: View[] = [
  {
    id: 'all',
    label: 'All requests',
    scope: 'all',
    status: '',
    count: (stats) => Object.values(stats.by_status ?? {}).reduce((sum, value) => sum + value, 0),
  },
  { id: 'open', label: 'Open', scope: 'open', status: '', count: (stats) => stats.open },
  { id: 'new', label: 'Not picked up yet', scope: 'all', status: 'Submitted', count: (stats) => stats.awaiting_review },
  { id: 'review', label: 'Under review', scope: 'all', status: 'Under Review', count: (stats) => stats.under_review },
  { id: 'progress', label: 'In progress', scope: 'all', status: 'In Progress', count: (stats) => stats.in_progress },
  { id: 'urgent', label: 'Urgent or high', scope: 'attention', status: '', count: (stats) => stats.urgent_open, alert: true },
  { id: 'ageing', label: 'Open over 2 days', scope: 'ageing', status: '', count: (stats) => stats.ageing_open, alert: true },
];

const fmtDate = (value?: string | null) => formatDate(value);

/**
 * A moment, on the clock of whoever is reading it.
 *
 * The server sends it with the offset the site was on when it happened, so the instant is
 * unambiguous and the browser can put it where the reader is. A stamp without an offset
 * would be read as local time and shifted by the reader's own — an hour nobody wrote.
 */
const fmtMoment = (value?: string | null) => {
  if (!value) return 'N/A';

  const when = new Date(value);

  return Number.isNaN(when.getTime())
    ? String(value).slice(0, 16)
    : new Intl.DateTimeFormat(undefined, {
        weekday: 'short',
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      }).format(when);
};

const formatAge = (hours: number) => {
  if (hours === null || hours === undefined) return 'N/A';
  if (hours < 1) return 'just now';
  if (hours < 24) return `${Math.floor(hours)}h`;
  return `${Math.floor(hours / 24)}d`;
};

const openPath = (row: { name: string; billing_run: string | null; status?: string }) =>
  row.billing_run
    ? `/msp/billing/${row.billing_run}`
    : row.status === 'Draft'
      ? `/msp/requests/new?draft=${encodeURIComponent(row.name)}`
      : `/msp/requests/${row.name}`;

export default function RequestsList() {
  const [picking, setPicking] = useState(false);
  const [choosingColumns, setChoosingColumns] = useState(false);
  // what this person chose to see, kept in their browser
  const [shown, setShown] = useState(() => loadChoice(INTERNAL_REQUEST_LIST).columns);
  const navigate = useNavigate();
  const { filters, patch, clear } = useRequestFilters();
  const options = useRequestFilterOptions();
  // the quick-view counts describe the whole queue; a filter narrows the list below, never them
  const stats = useRequestStats();
  // what the list (and its export) is narrowed to
  const listParams = {
    search: filters.search || undefined,
    status: filters.status || undefined,
    priority: filters.priority || undefined,
    request_type: filters.request_type || undefined,
    customer: filters.customer || undefined,
    scope: filters.scope || undefined,
  };
  const list = useRequestList(filters);

  const rows = list.data?.rows ?? [];
  const labels = Object.fromEntries(INTERNAL_REQUEST_LIST.columns.map((column) => [column.key, column.label]));
  const span = shown.length + 1;
  const open = (row: RequestRow) => navigate(openPath(row));

  const cell = (key: string, row: RequestRow) => {
    switch (key) {
      case 'request':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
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
        );
      case 'users':
        return (
          <td key={key} className="max-w-[16rem] px-4 py-3">
            <p className="truncate text-sm font-medium text-slate-800" title={row.users ?? ''}>
              {row.users || 'N/A'}
            </p>
          </td>
        );
      case 'request_type':
      case 'priority':
      case 'status':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <StatusBadge value={row[key]} />
          </td>
        );
      case 'lines':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span className="inline-flex min-w-[2rem] justify-center rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700 tabular-nums ring-1 ring-slate-200">
              {row.line_count}
            </span>
            {row.pending_lines > 0 && (
              <span className="ml-1.5 inline-flex rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700 tabular-nums ring-1 ring-amber-200">
                {row.pending_lines} pending
              </span>
            )}
          </td>
        );
      case 'creation':
      case 'modified':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm text-slate-500 tabular-nums">
            {fmtDate(row[key])}
          </td>
        );
      case 'submitted_on':
        // the day it reached us, with the hour: "2d" says how long we have had it, not
        // when it landed, and an audit asks for the second one
        return (
          <td
            key={key}
            className="whitespace-nowrap px-4 py-3 text-sm text-slate-500 tabular-nums"
            title={row.submitted_on ?? undefined}
          >
            {fmtMoment(row.submitted_on)}
          </td>
        );
      case 'age':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm text-slate-500 tabular-nums">
            {formatAge(row.age_hours)}
          </td>
        );
      default: {
        const value = row[key as 'customer' | 'requester' | 'source'];

        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm text-slate-600">
            {value || <span className="text-slate-400">N/A</span>}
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
            const selected = filters.scope === view.scope && filters.status === view.status;
            const value = stats.data && view.count ? view.count(stats.data) : undefined;

            return (
              <button
                key={view.id}
                type="button"
                aria-pressed={selected}
                onClick={() => patch({ scope: view.scope, status: view.status, priority: '' })}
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
          onClick={() => navigate('/msp/requests/new')}
          className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600"
        >
          <Plus size={15} />
          New request
        </button>
      </div>

      <FilterBar
        values={filters as unknown as FilterState}
        search={filters.search}
        searchPlaceholder="Search a request number, customer or the person who raised it"
        subtitle="Narrow the list further."
        inline={['customer', 'status']}
        onSearch={(value) => patch({ search: value })}
        onApply={(values) =>
          patch({
            status: (values.status as string) ?? '',
            priority: (values.priority as string) ?? '',
            request_type: (values.request_type as string) ?? '',
            customer: (values.customer as string) ?? '',
            scope: (values.scope as string) ?? '',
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
            options: (options.data?.request_types ?? []).map((value) => ({
              value,
              label: value,
              description:
                value === 'Billing Dispute' ? 'An invoice the customer contests' : undefined,
            })),
          },
          {
            key: 'scope',
            label: 'Queue',
            kind: 'select',
            // 'open' is the landing state, so 'all' is what "no filter" means here
            clearValue: 'all',
            options: [
              { value: 'all', label: 'Everything' },
              { value: 'open', label: 'Open only', description: 'Still awaiting a decision' },
              { value: 'closed', label: 'Closed only', description: 'Already decided' },
              { value: 'attention', label: 'Urgent or high', description: 'Open, to deal with first' },
              { value: 'ageing', label: 'Open over 2 days', description: 'Open for more than 48 hours' },
              { value: 'to_execute', label: 'Approved, work to do', description: 'Approved, with work still to complete' },
            ],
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
                      No request matches.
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
          onPrevious={() =>
            patch({ start: Math.max(filters.start - filters.pageLength, 0) }, true)
          }
          onNext={() => patch({ start: filters.start + filters.pageLength }, true)}
          onPageLengthChange={(size) => patch({ pageLength: size, start: 0 })}
        />
      </div>

      <ColumnsModal
        open={choosingColumns}
        mode="listing"
        catalogue={INTERNAL_REQUEST_LIST}
        onClose={() => setChoosingColumns(false)}
        onConfirm={(choice) => setShown(choice.columns)}
      />

      <ColumnsModal
        open={picking}
        catalogue={INTERNAL_REQUESTS}
        onClose={() => setPicking(false)}
        onConfirm={(picks) => internal.exportRequests(listParams, picks)}
      />
    </div>
  );
}

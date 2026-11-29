import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ChevronRight,
  History,
  Inbox,
  Laptop,
  PlugZap,
  PowerOff,
  Receipt,
  ReceiptText,
  UserPlus,
} from 'lucide-react';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import TablePagination from '@/shared/components/TablePagination';
import type { ActivityKind } from '@/lib/api/internal';
import { formatDate, formatDateTime } from '@/shared/lib/formatDate';
import { useActivity, useActivityOptions } from '../hooks/useActivity';

const TONES: Record<ActivityKind, { icon: typeof Inbox; surround: string; color: string }> = {
  invoice: { icon: Receipt, surround: 'bg-emerald-50 ring-emerald-100', color: 'text-emerald-600' },
  credit_note: { icon: ReceiptText, surround: 'bg-slate-100 ring-slate-200', color: 'text-slate-600' },
  request: { icon: Inbox, surround: 'bg-blue-50 ring-blue-100', color: 'text-blue-600' },
  user: { icon: UserPlus, surround: 'bg-sky-50 ring-sky-100', color: 'text-sky-600' },
  device: { icon: Laptop, surround: 'bg-violet-50 ring-violet-100', color: 'text-violet-600' },
  service_started: { icon: PlugZap, surround: 'bg-emerald-50 ring-emerald-100', color: 'text-emerald-600' },
  service_ended: { icon: PowerOff, surround: 'bg-amber-50 ring-amber-100', color: 'text-amber-600' },
};

/** a time when the event has one ("Wed 17 Jun 2026, 14:30"), else just the day */
const fmtWhen = (value?: string | null) =>
  /[ T]\d{1,2}:\d{2}/.test(String(value ?? '')) ? formatDateTime(value, '') : formatDate(value, '');

const EMPTY: FilterState = { customers: [], kinds: [], date_from: '', date_to: '' };

export default function ActivityLog() {
  const navigate = useNavigate();
  const options = useActivityOptions();

  const [filters, setFilters] = useState<FilterState>(EMPTY);
  const [search, setSearch] = useState('');
  const [start, setStart] = useState(0);
  const [pageLength, setPageLength] = useState(25);

  const list = useActivity({
    customers: filters.customers as string[],
    kinds: filters.kinds as string[],
    date_from: (filters.date_from as string) || undefined,
    date_to: (filters.date_to as string) || undefined,
    start,
    page_length: pageLength,
  });

  const needle = search.trim().toLowerCase();

  const rows = (list.data?.rows ?? []).filter((event) =>
    needle
      ? `${event.title} ${event.detail} ${event.customer}`.toLowerCase().includes(needle)
      : true
  );

  const apply = (values: FilterState) => {
    setFilters(values);
    setStart(0);
  };

  const clear = () => {
    setSearch('');
    apply(EMPTY);
  };

  const kinds = (filters.kinds as string[]) ?? [];
  // one click per kind of event; the full pick (several kinds, customers, dates) stays in the filters
  const views = [{ value: '', label: 'Everything' }, ...(options.data?.kinds ?? [])];

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
        {views.map((view) => {
          const selected = view.value ? kinds.length === 1 && kinds[0] === view.value : kinds.length === 0;

          return (
            <button
              key={view.value || 'all'}
              type="button"
              aria-pressed={selected}
              onClick={() => apply({ ...filters, kinds: view.value ? [view.value] : [] })}
              className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-control px-3.5 py-2 text-sm font-medium transition-colors ${
                selected
                  ? 'bg-blue-500 text-white'
                  : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-slate-900'
              }`}
            >
              {view.label}
            </button>
          );
        })}
      </div>

      <FilterBar
        values={filters}
        search={search}
        searchPlaceholder="Search this page by what happened or customer"
        subtitle="Narrow the history."
        onSearch={setSearch}
        onApply={apply}
        onClear={clear}
        fields={[
          {
            key: 'customers',
            label: 'Customers',
            kind: 'multiselect',
            options: (options.data?.customers ?? []).map((value) => ({ value, label: value })),
          },
          {
            key: 'kinds',
            label: 'What happened',
            kind: 'multiselect',
            options: options.data?.kinds ?? [],
          },
          {
            key: 'happened',
            label: 'Happened between',
            kind: 'daterange',
            fromKey: 'date_from',
            toKey: 'date_to',
          },
        ]}
      />

      <div className="overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 pb-4 pt-5">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">Activity</h2>
            <p className="mt-0.5 text-sm text-slate-500">
              New people, devices, requests, services and billing, newest first.
            </p>
          </div>
          {!list.isLoading && !list.error && (
            <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-600 ring-1 ring-slate-200">
              {list.data?.total ?? 0}
            </span>
          )}
        </div>

        <div className="px-2 pb-2 sm:px-3">
          {list.isLoading && (
            <div className="flex items-center justify-center gap-3 py-12 text-sm text-slate-500">
              <span className="size-5 animate-spin rounded-full border-2 border-blue-100 border-t-blue-500" />
              <p>Loading…</p>
            </div>
          )}

          {list.error instanceof Error && (
            <p className="py-12 text-center text-sm text-red-600">{list.error.message}</p>
          )}

          {!list.isLoading && !list.error && rows.length === 0 && (
            <div className="flex items-center justify-center gap-3 py-12 text-sm text-slate-500">
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-slate-50 text-slate-400 ring-1 ring-slate-200">
                <History className="size-[18px]" strokeWidth={1.75} />
              </span>
              <p>Nothing matches.</p>
              <button
                type="button"
                onClick={clear}
                className="font-medium text-blue-600 transition-colors hover:text-blue-700"
              >
                Clear search and filters
              </button>
            </div>
          )}

          <ol className="divide-y divide-slate-100">
            {rows.map((event, index) => {
              const tone = TONES[event.kind] ?? TONES.request;
              const Icon = tone.icon;

              return (
                <li key={`${event.kind}-${event.on}-${index}`}>
                  <button
                    type="button"
                    disabled={!event.link}
                    onClick={() => event.link && navigate(event.link)}
                    className="group flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left transition-colors focus:outline-none enabled:hover:bg-slate-50/80 enabled:focus-visible:bg-slate-50 disabled:cursor-default"
                  >
                    <span
                      aria-hidden
                      className={`grid size-9 shrink-0 place-items-center rounded-lg ring-1 ${tone.surround}`}
                    >
                      <Icon size={16} strokeWidth={1.75} className={tone.color} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium text-slate-800">
                        {event.title}
                      </span>
                      <span className="mt-0.5 block truncate text-xs text-slate-500">{event.detail}</span>
                    </span>
                    <span className="hidden max-w-[14rem] shrink-0 truncate rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200 sm:block">
                      {event.customer}
                    </span>
                    <span className="shrink-0 whitespace-nowrap text-right text-xs tabular-nums text-slate-500">
                      {fmtWhen(event.on)}
                    </span>
                    <span className="w-4 shrink-0">
                      {event.link && (
                        <ChevronRight
                          size={16}
                          aria-hidden
                          className="text-slate-300 transition-colors group-hover:text-slate-500"
                        />
                      )}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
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

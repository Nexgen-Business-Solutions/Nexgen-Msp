import React, { useEffect, useState } from 'react';
import { Inbox, Search } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import Select from './Select';
import TablePagination from './TablePagination';
import { useDebouncedValue } from '@/shared/hooks/useDebouncedValue';

export type DataTableProps = {
  title: string;
  columns: string[];
  rowCount: number;
  isLoading?: boolean;
  error?: unknown;
  emptyLabel?: string;
  searchPlaceholder?: string;
  statuses?: string[];
  showToolbar?: boolean;
  showPagination?: boolean;
  start?: number;
  pageLength?: number;
  total?: number;
  onPrevious?: () => void;
  onNext?: () => void;
  onPageLengthChange?: (pageLength: number) => void;
  search?: string;
  onSearchChange?: (search: string) => void;
  status?: string;
  onStatusChange?: (status: string) => void;
  action?: { label: string; icon?: LucideIcon; onClick: () => void };
  children: React.ReactNode;
};

const DataTable: React.FC<DataTableProps> = ({
  title,
  columns,
  rowCount,
  isLoading = false,
  error,
  emptyLabel = 'No records found.',
  searchPlaceholder = 'Search…',
  statuses = [],
  showToolbar = true,
  showPagination = true,
  start = 0,
  pageLength = 20,
  total = 0,
  onPrevious,
  onNext,
  onPageLengthChange,
  search = '',
  onSearchChange,
  status = '',
  onStatusChange,
  action,
  children,
}) => {
  const [searchInput, setSearchInput] = useState(search);
  const debouncedSearch = useDebouncedValue(searchInput);

  useEffect(() => {
    setSearchInput(search);
  }, [search]);

  useEffect(() => {
    if (!onSearchChange) return;
    if (debouncedSearch === search) return;
    onSearchChange(debouncedSearch);
  }, [debouncedSearch, onSearchChange, search]);

  return (
  <div className="overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
    <div className="flex flex-col gap-4 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
      <h2 className="text-base font-semibold text-ink">{title}</h2>
      {action && !showToolbar && (
        <button
          type="button"
          onClick={action.onClick}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-control bg-blue-500 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600"
        >
          {action.icon && <action.icon size={14} />}
          {action.label}
        </button>
      )}
      {showToolbar && (
        <div className="flex items-center gap-3">
          <div className="relative">
            <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder={searchPlaceholder}
              className="h-10 w-64 rounded-control border-0 bg-zinc-100/80 pl-10 pr-4 text-sm outline-none transition placeholder:text-zinc-400 focus:bg-white focus:ring-1 focus:ring-blue-500"
            />
          </div>
          <Select
            value={status}
            onChange={(value) => onStatusChange?.(value)}
            className="w-48"
            options={[
              { value: '', label: 'All statuses' },
              ...statuses.map((status) => ({ value: status, label: status })),
            ]}
          />
          {action && (
            <button
              type="button"
              onClick={action.onClick}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-control bg-blue-500 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-600"
            >
              {action.icon && <action.icon size={15} />}
              {action.label}
            </button>
          )}
        </div>
      )}
    </div>

    <div className="max-h-[62vh] overflow-auto px-5 pb-1">
      <table className="w-full">
        <thead className="[&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:border-b [&_th]:border-line [&_th]:bg-white">
          <tr>
            {columns.map((col, index) => (
              <th
                key={col}
                className={`whitespace-nowrap px-4 py-3 text-left text-[11px] font-semibold uppercase tracking-wider text-zinc-500 ${
                  index === 0 ? 'rounded-l-lg' : ''
                } ${index === columns.length - 1 ? 'rounded-r-lg' : ''}`}
              >
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {!!error && (
            <tr>
              <td colSpan={columns.length} className="px-4 py-12 text-center text-sm text-red-600">
                {(error as Error)?.message || 'Failed to load data.'}
              </td>
            </tr>
          )}

          {!error && isLoading && (
            <tr>
              <td colSpan={columns.length} className="px-4 py-12">
                <div className="flex items-center justify-center gap-3 text-sm text-slate-500">
                  <span className="size-5 animate-spin rounded-full border-2 border-blue-100 border-t-blue-500" />
                  Loading…
                </div>
              </td>
            </tr>
          )}

          {!error && !isLoading && rowCount === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-4 py-12">
                {/* the dashboard's calm empty state: an icon in a soft circle and the one line */}
                <div className="flex items-center justify-center gap-3 text-sm text-slate-500">
                  <span className="grid size-9 shrink-0 place-items-center rounded-full bg-slate-50 text-slate-400 ring-1 ring-slate-200">
                    <Inbox className="size-[18px]" strokeWidth={1.75} />
                  </span>
                  {emptyLabel}
                </div>
              </td>
            </tr>
          )}

          {!error && !isLoading && children}
        </tbody>
      </table>
    </div>

    {showPagination && (
      <TablePagination
        start={start}
        pageLength={pageLength}
        total={total}
        loading={isLoading}
        onPrevious={onPrevious}
        onNext={onNext}
        onPageLengthChange={onPageLengthChange}
      />
    )}
  </div>
  );
};

export default DataTable;

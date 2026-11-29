import { useState } from 'react';
import BusinessText from '@/shared/components/BusinessText';
import { useNavigate } from 'react-router-dom';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import ColumnsModal from '@/shared/components/ColumnsModal';
import { INTERNAL_SERVICES, loadChoice } from '@/shared/exportColumns';
import { INTERNAL_SERVICE_LIST } from '@/shared/listColumns';
import type { CatalogueRow as ServiceRow } from '@/lib/api/internal';
import * as internal from '@/lib/api/internal';
import { Ban, ChevronRight, CircleCheck, Package, PackageOpen, Plus } from 'lucide-react';
import RowActionsMenu, { type RowAction } from '@/shared/components/RowActionsMenu';
import ServiceModal from '../components/ServiceModal';
import type { CatalogueRow } from '@/lib/api/internal';
import { useServiceCatalogue } from '../hooks/useCatalogue';
import RemoveFromMspModal from '../components/RemoveFromMspModal';

// what MSP says, and what ERPNext says: two axes, never collapsed into one badge
const MSP_TONE: Record<string, string> = {
  Available: 'bg-emerald-50 text-emerald-700 ring-emerald-100',
  'Not available': 'bg-slate-100 text-slate-600 ring-slate-200',
  'Needs configuration': 'bg-amber-50 text-amber-700 ring-amber-200',
};

const SCOPE_LABEL: Record<string, string> = {
  User: 'User',
  Device: 'Device',
  Both: 'Both',
  Customer: 'Customer',
};

const EMPTY: FilterState = { scope: '', status: '', focus: '' };

type View = {
  id: string;
  label: string;
  status: string;
  focus: string;
  /** a count above zero here is something to clear up, not just a number */
  alert?: boolean;
};

// the handful of cuts people reach for, one click each, instead of cards and a filter sheet
const VIEWS: View[] = [
  { id: 'all', label: 'All services', status: '', focus: '' },
  { id: 'offered', label: 'Offered', status: 'active', focus: '' },
  { id: 'in_use', label: 'In use', status: '', focus: 'in_use' },
  { id: 'priced', label: 'Priced somewhere', status: 'active', focus: 'priced' },
  { id: 'unpriced', label: 'Never priced', status: 'active', focus: 'unpriced', alert: true },
];

export default function ServicesList() {
  const [picking, setPicking] = useState(false);
  const [choosingColumns, setChoosingColumns] = useState(false);
  // what this person chose to see, kept in their browser
  const [visible, setVisible] = useState(() => loadChoice(INTERNAL_SERVICE_LIST).columns);
  const navigate = useNavigate();
  const [filters, setFilters] = useState<FilterState>(EMPTY);
  const [search, setSearch] = useState('');

  const query = {
    search: search || undefined,
    scope: (filters.scope as string) || undefined,
    status: (filters.status as string) || undefined,
  };

  const { data, isLoading, error } = useServiceCatalogue(query);
  // the cards describe the whole catalogue; a filter narrows the list below, never them
  const everything = useServiceCatalogue({});

  const [modalOpen, setModalOpen] = useState(false);
  // a service already on file that is being offered again: the row says which one
  const [reoffering, setReoffering] = useState<string | null>(null);
  const [removing, setRemoving] = useState<CatalogueRow | null>(null);

  const rows = data ?? [];
  const all = everything.data ?? [];
  const live = all.filter((row) => !row.disabled);
  // what a card puts in front of you, applied on top of the server's own filters
  const focus = (filters.focus as string) || '';
  const shown = rows.filter((row) =>
    focus === 'in_use'
      ? row.open_assignments > 0
      : focus === 'priced'
        ? row.priced_contracts > 0
        : focus === 'unpriced'
          ? row.priced_contracts === 0
          : true
  );
  const labels = Object.fromEntries(INTERNAL_SERVICE_LIST.columns.map((column) => [column.key, column.label]));
  const span = visible.length + 1;
  const open = (row: ServiceRow) => navigate(`/msp/services/detail?item=${encodeURIComponent(row.name)}`);
  const clear = () => {
    setFilters(EMPTY);
    setSearch('');
  };

  const cell = (key: string, row: ServiceRow) => {
    switch (key) {
      case 'service':
        return (
          <td key={key} className="px-4 py-3">
            <div className="flex items-center gap-3">
              <span
                aria-hidden
                className="grid size-9 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600 ring-1 ring-blue-100"
              >
                <Package size={16} strokeWidth={1.75} />
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-900">
                  <BusinessText>{row.service_name}</BusinessText>
                </p>
                <p className="mt-0.5 text-xs text-slate-500">{row.name}</p>
              </div>
            </div>
          </td>
        );
      case 'scope':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm text-slate-600">
            {SCOPE_LABEL[row.scope ?? ''] ?? <span className="text-slate-400">N/A</span>}
          </td>
        );
      case 'open_assignments':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span className="inline-flex min-w-[2rem] justify-center rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700 tabular-nums ring-1 ring-slate-200">
              {row.open_assignments}
            </span>
          </td>
        );
      case 'customers':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm text-slate-600 tabular-nums">
            {row.customers}
          </td>
        );
      case 'priced_contracts':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span
              className={`inline-flex min-w-[2rem] justify-center rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ring-1 ${
                row.priced_contracts
                  ? 'bg-emerald-50 text-emerald-700 ring-emerald-100'
                  : 'bg-amber-50 text-amber-700 ring-amber-200'
              }`}
            >
              {row.priced_contracts}
            </span>
          </td>
        );
      case 'msp_availability':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span
              className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${
                MSP_TONE[row.msp_availability] ?? 'bg-slate-100 text-slate-600 ring-slate-200'
              }`}
            >
              {row.msp_availability}
            </span>
          </td>
        );
      default: {
        const value = row[key as 'stock_uom' | 'invoice_label' | 'description'];

        return (
          <td key={key} className="max-w-[18rem] px-4 py-3 text-sm text-slate-600">
            {value ? <span className="line-clamp-2" title={value}>{value}</span> : <span className="text-slate-400">N/A</span>}
          </td>
        );
      }
    }
  };
  const assignments = all.reduce((sum, row) => sum + row.open_assignments, 0);
  const unpriced = live.filter((row) => row.priced_contracts === 0).length;
  // the counts beside each quick view, always over the whole catalogue
  const counts: Record<string, number | undefined> = everything.data
    ? {
        offered: live.length,
        in_use: all.filter((row) => row.open_assignments > 0).length,
        priced: live.filter((row) => row.priced_contracts > 0).length,
        unpriced,
      }
    : {};

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
          {VIEWS.map((view) => {
            const selected = (filters.status || '') === view.status && focus === view.focus;
            const value = counts[view.id];

            return (
              <button
                key={view.id}
                type="button"
                aria-pressed={selected}
                onClick={() => setFilters((current) => ({ ...current, status: view.status, focus: view.focus }))}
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
          onClick={() => {
            setReoffering(null);
            setModalOpen(true);
          }}
          className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600"
        >
          <Plus size={15} />
          Add service
        </button>
      </div>

      <FilterBar
        values={filters}
        search={search}
        searchPlaceholder="Search by service name or code"
        subtitle="Narrow the list further."
        inline={['status', 'scope']}
        onSearch={setSearch}
        onApply={setFilters}
        onClear={clear}
        onExport={() => setPicking(true)}
        onColumns={() => setChoosingColumns(true)}
        fields={[
          {
            key: 'scope',
            label: 'Billed per',
            kind: 'select',
            allLabel: 'Any',
            options: Object.entries(SCOPE_LABEL).map(([value, label]) => ({ value, label })),
          },
          {
            key: 'status',
            label: 'Status',
            kind: 'select',
            allLabel: 'Any status',
            options: [
              { value: 'Ready', label: 'Ready' },
              { value: 'Needs Configuration', label: 'Needs setting up' },
              { value: 'ERPNext Disabled', label: 'Turned off in ERPNext' },
              { value: 'Stock Item', label: 'Stock item, not a service' },
              { value: 'Historical Only', label: 'Past records only' },
            ],
          },
          {
            key: 'focus',
            label: 'Use',
            kind: 'select',
            allLabel: 'Any use',
            options: [
              { value: 'in_use', label: 'In use', description: 'At least one open assignment' },
              { value: 'priced', label: 'Priced somewhere', description: 'A contract carries a rate' },
              { value: 'unpriced', label: 'Never priced', description: 'No contract carries a rate' },
            ],
          },
        ]}
      />

      <div className="overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70">
        <div className="flex items-start justify-between gap-3 px-5 pb-1 pt-5">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">Service catalogue</h2>
            <p className="mt-0.5 text-sm text-slate-500">
              What Nexgen sells, and how widely each one is in use.
              {everything.data && (
                <>
                  {' '}
                  {assignments} open {assignments === 1 ? 'assignment' : 'assignments'} across every customer ·{' '}
                  {all.length - live.length} retired.
                </>
              )}
            </p>
          </div>
          {!isLoading && !error && (
            <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-600 ring-1 ring-slate-200">
              {shown.length}
            </span>
          )}
        </div>

        <div className="max-h-[62vh] overflow-auto px-2 pb-1 sm:px-3">
          <table className="w-full">
            <thead className="[&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:bg-white">
              <tr>
                {[...visible, ''].map((key) => (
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
              {!!error && (
                <tr>
                  <td colSpan={span} className="px-4 py-12 text-center text-sm text-red-600">
                    {(error as Error)?.message || 'Failed to load the catalogue.'}
                  </td>
                </tr>
              )}

              {!error && isLoading && (
                <tr>
                  <td colSpan={span} className="px-4 py-12">
                    <div className="flex items-center justify-center gap-3 text-sm text-slate-500">
                      <span className="size-5 animate-spin rounded-full border-2 border-blue-100 border-t-blue-500" />
                      Loading…
                    </div>
                  </td>
                </tr>
              )}

              {!error && !isLoading && shown.length === 0 && (
                <tr>
                  <td colSpan={span} className="px-4 py-12">
                    <div className="flex items-center justify-center gap-3 text-sm text-slate-500">
                      <span className="grid size-9 shrink-0 place-items-center rounded-full bg-slate-50 text-slate-400 ring-1 ring-slate-200">
                        <PackageOpen className="size-[18px]" strokeWidth={1.75} />
                      </span>
                      No service matches.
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

              {!error &&
                !isLoading &&
                shown.map((row) => (
                  <tr
                    key={row.name}
                    tabIndex={0}
                    onClick={() => open(row)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' && event.target === event.currentTarget) open(row);
                    }}
                    className="group cursor-pointer transition-colors hover:bg-slate-50/80 focus:bg-slate-50 focus:outline-none"
                  >
                    {visible.map((key) => cell(key, row))}
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="flex items-center justify-end gap-2">
                        <RowActionsMenu
                          actions={
                            [
                              {
                                label: 'Remove from MSP',
                                icon: Ban,
                                onClick: () => setRemoving(row),
                                danger: true,
                                disabled: !row.msp_enabled,
                              },
                              {
                                label: 'Make available in MSP',
                                icon: CircleCheck,
                                onClick: () => {
                                  setReoffering(row.name);
                                  setModalOpen(true);
                                },
                                disabled: Boolean(row.msp_enabled),
                              },
                            ] as RowAction[]
                          }
                        />
                        <ChevronRight
                          size={16}
                          aria-hidden
                          className="text-slate-300 transition-colors group-hover:text-slate-500"
                        />
                      </div>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>

      <ServiceModal
        open={modalOpen}
        item={reoffering}
        onClose={() => {
          setModalOpen(false);
          setReoffering(null);
        }}
      />

      <RemoveFromMspModal service={removing} onClose={() => setRemoving(null)} />

      <ColumnsModal
        open={choosingColumns}
        mode="listing"
        catalogue={INTERNAL_SERVICE_LIST}
        onClose={() => setChoosingColumns(false)}
        onConfirm={(choice) => setVisible(choice.columns)}
      />

      <ColumnsModal
        open={picking}
        catalogue={INTERNAL_SERVICES}
        onClose={() => setPicking(false)}
        onConfirm={(picks) => internal.exportServices(query, picks)}
      />
    </div>
  );
}

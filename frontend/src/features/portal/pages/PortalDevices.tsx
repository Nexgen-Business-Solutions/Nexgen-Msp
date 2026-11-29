import { useScopedWorkspace } from '@/shared/layout/useScopedWorkspace';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ChevronRight, FilePlus2 } from 'lucide-react';
import DataTable from '@/shared/components/DataTable';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import ColumnsModal from '@/shared/components/ColumnsModal';
import { PORTAL_DEVICES, loadChoice } from '@/shared/exportColumns';
import { PORTAL_DEVICE_LIST } from '@/shared/listColumns';
import StatusBadge from '@/shared/components/StatusBadge';
import type { ManagedDevice } from '@/lib/api/portal';
import RowActionsMenu from '@/shared/components/RowActionsMenu';
import { formatDate } from '@/shared/lib/formatDate';
import * as portal from '@/lib/api/portal';
import { useDevicePage, usePortalFilterOptions, usePortalSummary, useSubscribedServices } from '../hooks/usePortal';
import { useMyApprovalRights } from '../hooks/usePortal';
import { usePortalFilters } from '../store/usePortalFilters';

const INTERFACE_LABEL: Record<string, string> = {
  'Wi-Fi': 'MAC WIFI',
  LAN: 'MAC LAN',
  Extra: 'EXTRA MAC',
  Other: 'OTHER MAC',
};

const INTERFACE_ORDER = ['Wi-Fi', 'LAN', 'Extra', 'Other'];

const EMPTY: FilterState = { status: '', service: '', coverage: '' };

type View = {
  id: string;
  label: string;
  status: string;
  coverage: string;
  count?: 'devices' | 'active_devices' | 'retired_devices';
};

// the handful of cuts people reach for, one click each, instead of cards and a filter sheet
const VIEWS: View[] = [
  { id: 'all', label: 'All machines', status: '', coverage: '', count: 'devices' },
  { id: 'active', label: 'In service', status: 'Active', coverage: '', count: 'active_devices' },
  { id: 'retired', label: 'Retired', status: 'Retired', coverage: '', count: 'retired_devices' },
  { id: 'no_service', label: 'No service on it', status: '', coverage: 'no_service' },
];

export default function PortalDevices() {
  const scoped = useScopedWorkspace();
  const [picking, setPicking] = useState(false);
  const [choosingColumns, setChoosingColumns] = useState(false);
  // what this person chose to see, kept in their browser
  const [shown, setShown] = useState(() => loadChoice(PORTAL_DEVICE_LIST).columns);
  const rights = useMyApprovalRights();
  const canSubmit = !scoped && rights.data?.can_submit !== false;
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [filters, setFilters] = useState<FilterState>({
    ...EMPTY,
    // links from elsewhere (the dashboard, a service) land already narrowed
    status: params.get('status') ?? '',
    service: params.get('service') ?? '',
  });
  const [search, setSearch] = useState('');
  const [start, setStart] = useState(0);
  const [pageLength, setPageLength] = useState(20);

  const summary = usePortalSummary();
  const services = useSubscribedServices();
  // staff read a customer's fleet through the portal: the sheet is that customer's too
  const customer = usePortalFilters((state) => state.customer);
  const filterOptions = usePortalFilterOptions();
  const list = useDevicePage({
    search: search || undefined,
    status: (filters.status as string) || undefined,
    service: (filters.service as string) || undefined,
    coverage: (filters.coverage as string) || undefined,
    start,
    page_length: pageLength,
  });

  const rows = list.data?.rows ?? [];
  const labels = Object.fromEntries(PORTAL_DEVICE_LIST.columns.map((column) => [column.key, column.label]));
  const open = (row: ManagedDevice) => navigate(`/msp/devices/${row.name}`);

  const cell = (key: string, row: ManagedDevice) => {
    switch (key) {
      case 'device':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <p className="text-sm font-semibold text-slate-900">{row.hostname}</p>
            {row.serial_number ? (
              <p className="mt-0.5 font-mono text-xs text-slate-500">{row.serial_number}</p>
            ) : (
              <p className="mt-0.5 text-xs text-slate-300">No serial</p>
            )}
          </td>
        );
      case 'held_by':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            {row.assigned_client_user ? (
              <button
                type="button"
                onClick={(event) => {
                  // the holder's own page, not the machine's
                  event.stopPropagation();
                  navigate(`/msp/users/${row.assigned_client_user}`);
                }}
                className="text-sm font-medium text-blue-600 transition-colors hover:text-blue-700 hover:underline"
              >
                {row.assigned_user_name || row.assigned_client_user}
              </button>
            ) : (
              <span className="text-sm text-slate-400">Unassigned</span>
            )}
          </td>
        );
      case 'status':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <StatusBadge value={row.status} />
          </td>
        );
      case 'interfaces':
        return (
          <td key={key} className="px-4 py-3">
            {row.interfaces?.length ? (
              <div className="space-y-1">
                {[...row.interfaces]
                  .sort(
                    (a, b) =>
                      INTERFACE_ORDER.indexOf(a.interface_type) -
                      INTERFACE_ORDER.indexOf(b.interface_type)
                  )
                  .map((item) => (
                    <div
                      key={`${item.interface_type}-${item.mac_address}`}
                      className="flex items-baseline gap-3"
                    >
                      <span className="w-[5.5rem] shrink-0 text-[10px] font-semibold uppercase tracking-[0.08em] text-slate-400">
                        {INTERFACE_LABEL[item.interface_type] ?? item.interface_type}
                      </span>
                      <span className="font-mono text-xs tracking-tight text-slate-800">
                        {item.mac_address}
                      </span>
                    </div>
                  ))}
              </div>
            ) : (
              <span className="text-sm text-slate-400">N/A</span>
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
      case 'inactive_services':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <span
              className={`inline-flex min-w-[2rem] justify-center rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${
                row.inactive_services ? 'bg-slate-100 text-slate-600 ring-1 ring-slate-200' : 'bg-transparent text-slate-300'
              }`}
            >
              {row.inactive_services}
            </span>
          </td>
        );
      case 'assigned_date':
      case 'retired_date':
      case 'last_billed_on':
      case 'covered_until':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3 text-sm tabular-nums text-slate-600">
            {formatDate(row[key])}
          </td>
        );
      default: {
        const value = row[key as 'device_type' | 'user_department' | 'manufacturer' | 'model' | 'operating_system' | 'services'];

        return (
          <td key={key} className="px-4 py-3 text-sm text-slate-600">
            {value || <span className="text-slate-400">N/A</span>}
          </td>
        );
      }
    }
  };

  const apply = (values: FilterState) => {
    setFilters(values);
    setStart(0);
  };

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
        {VIEWS.map((view) => {
          const selected =
            (filters.status || '') === view.status && (filters.coverage || '') === view.coverage;
          const value = view.count ? summary.data?.[view.count] : undefined;

          return (
            <button
              key={view.id}
              type="button"
              aria-pressed={selected}
              onClick={() => apply({ ...filters, status: view.status, coverage: view.coverage })}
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
        searchPlaceholder="Search by device name, serial number or holder"
        subtitle="Every machine we look after for you."
        inline={['service']}
        onSearch={(value) => {
          setSearch(value);
          setStart(0);
        }}
        onApply={apply}
        onClear={() => apply(EMPTY)}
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
            allLabel: 'Any status',
            options: (filterOptions.data?.device_statuses ?? []).map((value) => ({
              value,
              label: value,
            })),
          },
          {
            key: 'coverage',
            label: 'Services on it',
            kind: 'select',
            allLabel: 'Any',
            options: [{ value: 'no_service', label: 'No service on it' }],
          },
        ]}
      />

      <DataTable
        title="Machines"
        columns={[...shown.map((key) => labels[key]), '']}
        rowCount={rows.length}
        isLoading={list.isLoading}
        error={list.error}
        emptyLabel="No machine matches."
        showToolbar={false}
        start={start}
        pageLength={pageLength}
        total={list.data?.total ?? 0}
        onPrevious={() => setStart(Math.max(start - pageLength, 0))}
        onNext={() => setStart(start + pageLength)}
        onPageLengthChange={(size) => {
          setPageLength(size);
          setStart(0);
        }}
      >
        {rows.map((row) => (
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
            <td className="whitespace-nowrap px-4 py-3">
              <div className="flex items-center justify-end gap-2">
                <RowActionsMenu
                  actions={[
                    // a request is about a person, so it is offered for whoever holds it
                    ...(canSubmit && row.assigned_client_user
                      ? [
                          {
                            label: `Raise a request for ${row.assigned_user_name || 'them'}`,
                            icon: FilePlus2,
                            onClick: () =>
                              navigate(
                                `/msp/requests/new?client_user=${encodeURIComponent(row.assigned_client_user as string)}`
                              ),
                          },
                        ]
                      : []),
                  ]}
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
      </DataTable>

      <ColumnsModal
        open={choosingColumns}
        mode="listing"
        catalogue={PORTAL_DEVICE_LIST}
        onClose={() => setChoosingColumns(false)}
        onConfirm={(choice) => setShown(choice.columns)}
      />

      <ColumnsModal
        open={picking}
        catalogue={PORTAL_DEVICES}
        onClose={() => setPicking(false)}
        onConfirm={(picks) =>
          portal.exportMyMachines(
            {
              customer: customer || undefined,
              search: search || undefined,
              status: (filters.status as string) || undefined,
              service: (filters.service as string) || undefined,
              coverage: (filters.coverage as string) || undefined,
            },
            picks
          )
        }
      />
    </div>
  );
}

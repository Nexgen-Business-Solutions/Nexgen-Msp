import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import * as internal from '@/lib/api/internal';
import { ChevronRight, Pencil, Plus, PowerOff, RotateCcw, SearchX } from 'lucide-react';
import { deviceIcon } from '../utils/deviceIcon';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import ColumnsModal from '@/shared/components/ColumnsModal';
import { INTERNAL_DEVICES, loadChoice } from '@/shared/exportColumns';
import { INTERNAL_DEVICE_LIST } from '@/shared/listColumns';
import StatusBadge from '@/shared/components/StatusBadge';
import { formatDate } from '@/shared/lib/formatDate';
import TablePagination from '@/shared/components/TablePagination';
import RowActionsMenu, { type RowAction } from '@/shared/components/RowActionsMenu';
import DeviceServiceModal from '../components/DeviceServiceModal';
import EditDeviceModal from '../components/EditDeviceModal';
import RetireDeviceModal from '../components/RetireDeviceModal';
import ReinstateDeviceModal from '../components/ReinstateDeviceModal';
import AddDeviceModal from '../components/AddDeviceModal';
import type { DeviceRow } from '@/lib/api/internal';
import {
  useDeviceFilterOptions,
  useDeviceFilters,
  useDeviceList,
  useDeviceStats,
} from '../hooks/useDevices';
import { canReinstate, canRetire } from '../utils/deviceStatus';

const INTERFACE_LABEL: Record<string, string> = {
  'Wi-Fi': 'MAC WIFI',
  LAN: 'MAC LAN',
  Extra: 'EXTRA MAC',
  Other: 'OTHER MAC',
};

const INTERFACE_ORDER = ['Wi-Fi', 'LAN', 'Extra', 'Other'];

const COVERAGE_OPTIONS = [
  {
    value: 'no_service',
    label: 'No service on it',
    description: 'In use, but no service runs on the machine',
  },
  { value: 'stock', label: 'In stock', description: 'Available, nobody holds it' },
  { value: 'no_mac', label: 'No MAC address', description: 'No network address recorded yet' },
];

type View = {
  id: string;
  label: string;
  status: string;
  coverage: string;
  count?: keyof internal.DeviceStats;
  /** a count above zero here is something to clear up, not just a number */
  alert?: boolean;
};

// the handful of cuts people reach for, one click each, instead of cards and a filter sheet
const VIEWS: View[] = [
  { id: 'all', label: 'All devices', status: '', coverage: '' },
  { id: 'active', label: 'Active', status: 'Active', coverage: '', count: 'active_devices' },
  { id: 'stock', label: 'In stock', status: '', coverage: 'stock', count: 'devices_in_stock' },
  {
    id: 'no_service',
    label: 'No service on it',
    status: '',
    coverage: 'no_service',
    count: 'devices_without_services',
    alert: true,
  },
  {
    id: 'no_mac',
    label: 'No MAC address',
    status: '',
    coverage: 'no_mac',
    count: 'devices_without_mac',
    alert: true,
  },
];

const fmtDate = (value?: string | null) => formatDate(value);

/** The kind of machine, drawn rather than written: the type has its own column. */
const DeviceTypeIcon = ({ type }: { type?: string | null }) => {
  const Icon = deviceIcon(type);
  return <Icon size={16} strokeWidth={1.75} />;
};

export default function DevicesList() {
  const [picking, setPicking] = useState(false);
  const [choosingColumns, setChoosingColumns] = useState(false);
  // what this person chose to see, kept in their browser
  const [shown, setShown] = useState(() => loadChoice(INTERNAL_DEVICE_LIST).columns);
  const navigate = useNavigate();
  const { filters, patch, clear } = useDeviceFilters();
  const options = useDeviceFilterOptions();
  // the cards describe the whole population; a filter narrows the list below, never them
  const stats = useDeviceStats();
  // what the list (and its export) is narrowed to
  const listParams = {
    search: filters.search || undefined,
    customer: filters.customer || undefined,
    status: filters.status || undefined,
    device_type: filters.device_type || undefined,
    coverage: filters.coverage || undefined,
  };
  const list = useDeviceList(filters);

  const [serviceDevice, setServiceDevice] = useState<string | null>(null);
  const [editDevice, setEditDevice] = useState<DeviceRow | null>(null);
  const [newDeviceOpen, setNewDeviceOpen] = useState(false);
  const [statusTarget, setStatusTarget] = useState<{
    row: DeviceRow;
    action: 'Retire' | 'Reinstate';
  } | null>(null);

  const rows = list.data?.rows ?? [];
  const labels = Object.fromEntries(INTERNAL_DEVICE_LIST.columns.map((column) => [column.key, column.label]));
  const span = shown.length + 1;
  const open = (row: DeviceRow) => navigate(`/msp/devices/${row.name}`);

  const cell = (key: string, row: DeviceRow) => {
    switch (key) {
      case 'device':
        return (
          <td key={key} className="whitespace-nowrap px-4 py-3">
            <div className="flex items-center gap-3">
              <span
                aria-hidden
                className="grid size-9 shrink-0 place-items-center rounded-lg bg-violet-50 text-violet-600 ring-1 ring-violet-100"
              >
                <DeviceTypeIcon type={row.device_type} />
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-900">{row.hostname}</p>
                {row.serial_number ? (
                  <p className="mt-0.5 font-mono text-xs text-slate-500">{row.serial_number}</p>
                ) : (
                  <p className="mt-0.5 text-xs text-slate-300">No serial</p>
                )}
              </div>
            </div>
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
                onKeyDown={(event) => event.stopPropagation()}
                className="text-sm font-medium text-slate-800 transition-colors hover:text-blue-700"
              >
                {row.user_name}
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
            {fmtDate(row[key])}
          </td>
        );
      default: {
        const value = row[key as 'customer' | 'device_type' | 'user_department' | 'manufacturer' | 'model' | 'operating_system' | 'services'];

        return (
          <td key={key} className="px-4 py-3 text-sm text-slate-600">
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
          onClick={() => setNewDeviceOpen(true)}
          className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600"
        >
          <Plus size={15} />
          New device
        </button>
      </div>

      <FilterBar
        values={filters as unknown as FilterState}
        search={filters.search}
        searchPlaceholder="Search by device name, holder, serial number or MAC address"
        subtitle="Narrow the list further."
        inline={['customer', 'status']}
        onSearch={(value) => patch({ search: value })}
        onApply={(values) =>
          patch({
            customer: (values.customer as string) ?? '',
            status: (values.status as string) ?? '',
            device_type: (values.device_type as string) ?? '',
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
            key: 'device_type',
            label: 'Type',
            kind: 'select',
            allLabel: 'All types',
            options: (options.data?.device_types ?? []).map((value) => ({ value, label: value })),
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
                    {(list.error as Error)?.message || 'Failed to load devices.'}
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
                      No device matches.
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
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="flex items-center justify-end gap-2">
                        <RowActionsMenu
                          actions={
                            [
                              {
                                label: 'Add service',
                                icon: Plus,
                                onClick: () => setServiceDevice(row.name),
                                disabled: row.status !== 'Active',
                              },
                              { label: 'Edit device', icon: Pencil, onClick: () => setEditDevice(row) },
                              {
                                label: 'Put back in service',
                                icon: RotateCcw,
                                onClick: () => setStatusTarget({ row, action: 'Reinstate' }),
                                disabled: !canReinstate(row.status),
                              },
                              {
                                label: 'Retire device',
                                icon: PowerOff,
                                onClick: () => setStatusTarget({ row, action: 'Retire' }),
                                danger: true,
                                disabled: !canRetire(row.status),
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

      <DeviceServiceModal device={serviceDevice} onClose={() => setServiceDevice(null)} />

      <EditDeviceModal device={editDevice} onClose={() => setEditDevice(null)} />

      {/* the same form as on a person and on a request, with the customer picked first */}
      <AddDeviceModal
        open={newDeviceOpen}
        deviceTypes={options.data?.device_types ?? []}
        interfaceTypes={options.data?.interface_types ?? []}
        requests={[]}
        onClose={() => setNewDeviceOpen(false)}
      />

      {/* the same act asks the same questions here as on the machine's own page */}
      <RetireDeviceModal
        open={statusTarget?.action === 'Retire'}
        device={statusTarget?.row.name ?? ''}
        hostname={statusTarget?.row.hostname ?? ''}
        serialNumber={statusTarget?.row.serial_number}
        currentHolder={statusTarget?.row.assigned_client_user}
        currentHolderName={statusTarget?.row.user_name}
        openServiceCount={statusTarget?.row.active_services ?? 0}
        onClose={() => setStatusTarget(null)}
      />

      <ReinstateDeviceModal
        open={statusTarget?.action === 'Reinstate'}
        device={statusTarget?.row.name ?? ''}
        hostname={statusTarget?.row.hostname ?? ''}
        serialNumber={statusTarget?.row.serial_number}
        customer={statusTarget?.row.customer ?? ''}
        onClose={() => setStatusTarget(null)}
      />

      <ColumnsModal
        open={choosingColumns}
        mode="listing"
        catalogue={INTERNAL_DEVICE_LIST}
        onClose={() => setChoosingColumns(false)}
        onConfirm={(choice) => setShown(choice.columns)}
      />

      <ColumnsModal
        open={picking}
        catalogue={INTERNAL_DEVICES}
        onClose={() => setPicking(false)}
        onConfirm={(picks) => internal.exportDevices(listParams, picks)}
      />
    </div>
  );
}

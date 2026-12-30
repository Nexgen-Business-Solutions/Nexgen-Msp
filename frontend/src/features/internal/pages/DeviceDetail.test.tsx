import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import type { DeviceDetail as DeviceDetailData } from '@/lib/api/internal';
import DeviceDetail from './DeviceDetail';
import { buildServiceAssignmentRowActions, type EntityRowAction } from '../actions';

vi.mock('@/lib/api/internal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/internal')>();
  return {
    ...actual,
    getDevice: vi.fn(),
    deleteDevice: vi.fn(),
    getDeviceFilterOptions: vi.fn(),
    listCustomerUsers: vi.fn(),
  };
});

const buildDetail = (
  status: string,
  overrides: Partial<DeviceDetailData['device']> = {}
): DeviceDetailData => ({
  device: {
    name: 'DEV-001',
    hostname: 'LAPTOP-01',
    device_type: 'Laptop',
    status,
    customer: 'CUST-001',
    assigned_client_user: null,
    user_name: null,
    user_department: null,
    assigned_date: '2024-01-01',
    retired_date: null,
    serial_number: 'SN-123',
    asset_tag: null,
    manufacturer: 'Dell',
    model: 'XPS',
    operating_system: 'Windows 11',
    remarks: null,
    remark_log: [],
    last_billed_on: null,
    covered_until: null,
    can_delete: false,
    delete_blockers: [],
    ...overrides,
  },
  holder_log: [],
  interfaces: [],
  services: [],
  requests: [],
  pending_operation: null,
  customer_operations: [],
  catalogue: [],
  customer_requests: [],
  device_types: [],
  interface_types: [],
});

const Address = () => { const location = useLocation(); return <output data-testid="address">{location.pathname + location.search}</output>; };

const renderDetail = async (detail: DeviceDetailData, query = '') => {
  vi.mocked(internal.getDevice).mockResolvedValue(detail);
  vi.mocked(internal.getDeviceFilterOptions).mockResolvedValue({
    device_types: [],
    interface_types: [],
  } as unknown as Awaited<ReturnType<typeof internal.getDeviceFilterOptions>>);
  vi.mocked(internal.listCustomerUsers).mockResolvedValue([]);

  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });

  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/msp/devices/${detail.device.name}${query}`]}>
        <Address />
        <Routes>
          <Route path="/msp/devices/:name" element={<DeviceDetail />} />
          <Route path="/msp/devices" element={<div>Returned to list</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );

  await screen.findByText(detail.device.hostname);
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('which lifecycle actions a device offers', () => {
  it('offers Assign and Retire to a device sitting in stock', async () => {
    await renderDetail(buildDetail('Stock'));

    expect(screen.getByRole('button', { name: /assign to user/i })).toBeInTheDocument();
    // a machine can be retired straight off the shelf, as it can from the listing
    expect(screen.getByRole('button', { name: /^retire$/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^transfer$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^return to stock$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^reinstate$/i })).not.toBeInTheDocument();
  });

  it('does not offer Retire or Reinstate as primary actions on a pending device', async () => {
    await renderDetail(buildDetail('Pending'));

    expect(screen.getByRole('button', { name: /assign to user/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^retire$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^reinstate$/i })).not.toBeInTheDocument();
  });

  it('offers Transfer, Return to stock and Retire to a deployed device, and neither Assign nor Reinstate', async () => {
    await renderDetail(
      buildDetail('Active', { assigned_client_user: 'USR-002', user_name: 'Jane Doe' })
    );

    expect(screen.getByRole('button', { name: /^transfer$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^return to stock$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^retire$/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /assign to user/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^reinstate$/i })).not.toBeInTheDocument();
  });

  it('offers Reinstate but not Retire for a retired device', async () => {
    await renderDetail(buildDetail('Retired'));

    expect(screen.getByRole('button', { name: /^reinstate$/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^retire$/i })).not.toBeInTheDocument();
  });

  it('offers both Reinstate and Retire for a damaged device', async () => {
    await renderDetail(buildDetail('Damaged'));

    expect(screen.getByRole('button', { name: /^reinstate$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^retire$/i })).toBeInTheDocument();
  });

  it('offers both Reinstate and Retire for a lost device', async () => {
    await renderDetail(buildDetail('Lost'));

    expect(screen.getByRole('button', { name: /^reinstate$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^retire$/i })).toBeInTheDocument();
  });
});

describe('a pending operation with restricted request details', () => {
  it('shows a pending marker without a request link and preserves staff lifecycle actions', async () => {
    await renderDetail({
      ...buildDetail('Active'),
      pending_operation: {
        request: null,
        status: null,
        operation_code: null,
        label: 'A change is pending for this device.',
        current_holder: null,
        current_holder_name: null,
        requested_holder: null,
        requested_holder_name: null,
      },
    });

    expect(screen.getByText('A change is pending for this device.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'View request' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^transfer$/i })).toBeInTheDocument();
  });

  it('keeps the holder details and request link when the request is visible', async () => {
    await renderDetail({
      ...buildDetail('Active'),
      pending_operation: {
        request: 'REQ-visible',
        status: 'Submitted',
        operation_code: 'device.transfer',
        label: 'Change holder',
        current_holder: 'person-current',
        current_holder_name: 'Current Person',
        requested_holder: 'person-next',
        requested_holder_name: 'Next Person',
      },
    });

    expect(screen.getByText('Holder change requested: Current Person → Next Person')).toBeInTheDocument();
    expect(screen.getByText('Request REQ-visible · Submitted')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'View request' })).toBeInTheDocument();
  });
});

describe('who has held it', () => {
  it('shows the latest holder first', async () => {
    await renderDetail({
      ...buildDetail('Active', { assigned_client_user: 'USR-002' }),
      holder_log: [
        {
          client_user: 'USR-001',
          full_name: 'Alice First',
          from_date: '2025-01-01',
          to_date: '2025-06-01',
          note: null,
          is_current: 0,
          idx: 1,
          lifecycle_status: 'Active',
          disabled_date: null,
        },
        {
          client_user: 'USR-002',
          full_name: 'Bob Latest',
          from_date: '2025-06-01',
          to_date: null,
          note: null,
          is_current: 1,
          idx: 2,
          lifecycle_status: 'Active',
          disabled_date: null,
        },
      ],
    });

    const table = screen.getByText('Held by').closest('table') as HTMLElement;
    const holders = within(table)
      .getAllByRole('button')
      .map((button) => button.textContent);

    expect(holders).toEqual(['Bob Latest', 'Alice First']);
  });
});


describe('the service row menu is the shared builder, item for item', () => {
  const noop = () => undefined;

  const serviceRow = (operational_status: string): DeviceDetailData['services'][number] => ({
    name: `SA-${operational_status}`,
    service_item: 'M365',
    service_name: `Microsoft 365 ${operational_status}`,
    assignment_scope: 'Device',
    managed_device: 'DEV-001',
    hostname: 'LAPTOP-01',
    operational_status,
    billing_status: 'Billable',
    effective_start_date: '2026-01-10',
    effective_end_date: null,
    source_request: null,
    last_billed_on: null,
    internal_notes: null,
  });

  const withServices = (...statuses: string[]): DeviceDetailData => ({
    ...buildDetail('Active', { assigned_client_user: 'USR-002', user_name: 'Jane Doe' }),
    services: statuses.map(serviceRow),
  });

  const expectedShape = (actions: EntityRowAction[]) =>
    actions
      .filter((action) => !action.disabled)
      .flatMap((action, index) => (action.danger && index > 0 ? ['—', action.label] : [action.label]));

  const builder = (status: string) =>
    buildServiceAssignmentRowActions({
      status,
      canWrite: true,
      onSuspend: noop,
      onResume: noop,
      onChange: noop,
      onEnd: noop,
    });

  it.each(['Active', 'Suspended'])('renders the service builder for a %s service', async (status) => {
    await renderDetail(withServices(status));

    const row = screen.getByText(`Microsoft 365 ${status}`).closest('tr') as HTMLElement;
    fireEvent.click(within(row).getByTitle('More options'));
    const menu = await screen.findByRole('menu');
    const shape = Array.from(menu.children).map((element) =>
      element.getAttribute('role') === 'none' ? '—' : element.textContent
    );

    expect(shape).toEqual(expectedShape(builder(status)));
  });

  it('shows a future resume while suppressing a duplicate operation', async () => {
    const data = withServices('Suspended');
    Object.assign(data.services[0], {
      billing_status: 'On Hold',
      recorded_operational_status: 'Active',
      dated_change: true,
      scheduled_changes: [{ action: 'resume', effective_date: '2099-12-01', status: 'Active' }],
    });
    await renderDetail(data);
    const row = screen.getByText('Microsoft 365 Suspended').closest('tr') as HTMLElement;
    expect(within(row).getByText('SUSPENDED')).toBeInTheDocument();
    expect(within(row).getByText('Resumes on 2099-12-01')).toBeInTheDocument();
    expect(within(row).getByRole('button', { name: 'More options' })).toBeDisabled();
  });

  it.each(['Ended', 'Pending Setup'])(
    'renders no menu for a %s service, whose builder items are all disabled',
    async (status) => {
      await renderDetail(withServices(status));

      const row = screen.getByText(`Microsoft 365 ${status}`).closest('tr') as HTMLElement;

      expect(expectedShape(builder(status))).toEqual([]);
      expect(within(row).queryByTitle('More options')).not.toBeInTheDocument();
    }
  );
});

it('returns to the originating customer, search and page context', async () => {
  const origin = '/msp/devices?customer=ACME&q=laptop&start=40&rows=20';
  await renderDetail(buildDetail('Stock'), `?returnTo=${encodeURIComponent(origin)}`);
  fireEvent.click(screen.getByRole('button', { name: 'Back to devices' }));
  expect(screen.getByTestId('address')).toHaveTextContent(origin);
});

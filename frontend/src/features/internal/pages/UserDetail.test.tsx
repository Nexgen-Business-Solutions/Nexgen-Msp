import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import * as portalApi from '@/lib/api/portal';
import type {
  HeldDevice,
  UserDetail as UserDetailData,
  UserPortfolioEntry,
  UserServiceEntry,
} from '@/lib/api/internal';
import UserDetail from './UserDetail';
import {
  buildDeviceRowActions,
  buildServiceAssignmentRowActions,
  type EntityRowAction,
} from '../actions';

vi.mock('@/lib/api/internal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/internal')>();
  return {
    ...actual,
    getUser: vi.fn(),
    getUserHistory: vi.fn(),
    listCustomerRequests: vi.fn(),
    getDeviceFilterOptions: vi.fn(),
    getSession: vi.fn(),
    disableClientUser: vi.fn(),
    reactivateClientUser: vi.fn(),
  };
});

vi.mock('@/lib/api/portal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/portal')>();
  return {
    ...actual,
    getUserFile: vi.fn(),
    getMyApprovalRights: vi.fn(),
  };
});

// ------------------------------------------------------------------ fixtures

const service = (overrides: Partial<UserServiceEntry> = {}): UserServiceEntry => ({
  name: 'SA-001',
  service_item: 'M365',
  service_name: 'Microsoft 365',
  operational_status: 'Active',
  billing_status: 'Billable',
  quantity: 1,
  effective_start_date: '2026-01-10',
  effective_end_date: null,
  source_request: null,
  allowed_actions: ['Change', 'Suspend', 'Remove'],
  pending_request: null,
  ...overrides,
});

const portfolio = (overrides: Partial<UserPortfolioEntry> = {}): UserPortfolioEntry => ({
  ...service(),
  assignment: 'SA-001',
  assignment_scope: 'User',
  managed_device: null,
  hostname: null,
  device_serial_number: null,
  holding_period: null,
  current_holding: true,
  association_from: '2026-01-10',
  association_until: null,
  target: 'Person',
  ...overrides,
});

const held = (overrides: Partial<HeldDevice> = {}): HeldDevice => ({
  device: {
    name: 'DEV-001',
    hostname: 'LAPTOP-JDOE',
    device_type: 'Laptop',
    status: 'Active',
    serial_number: 'DELL-93821',
    in_service_since: '2025-01-05',
  },
  holder_since: '2026-09-11',
  interfaces: [{ interface_type: 'Wi-Fi', mac_address: '00:11:22:33:44:55' }],
  services: {
    current: [service({ name: 'SA-DEV', service_name: 'Sophos Endpoint' })],
    available: [{ service_item: 'RMM', item_name: 'RMM', service_scope: 'Device' }],
  },
  ...overrides,
});

const detail = (overrides: Partial<UserDetailData> = {}): UserDetailData => ({
  user: {
    name: 'CU-001',
    full_name: 'John Doe',
    department: 'Accounting',
    customer: 'ACME',
    email: 'john@acme.com',
    username: 'jdoe',
    lifecycle_status: 'Active',
    start_date: '2025-01-10',
    disabled_date: null,
  },
  summary: {
    current_devices: 1,
    active_personal_services: 1,
    active_device_services: 1,
    open_requests: 0,
    attention_count: 0,
  },
  services: [
    portfolio(),
    portfolio({
      name: 'SA-DEV',
      assignment: 'SA-DEV',
      service_name: 'Sophos Endpoint',
      assignment_scope: 'Device',
      managed_device: 'DEV-001',
      hostname: 'LAPTOP-JDOE',
      holding_period: 'HOLD-1',
      target: 'LAPTOP-JDOE',
    }),
  ],
  service_counts: { Active: 2 },
  device_history: [
    {
      period: 'HOLD-1',
      device: 'DEV-001',
      hostname: 'LAPTOP-JDOE',
      device_type: 'Laptop',
      serial_number: 'DELL-93821',
      device_status: 'Active',
      from_date: '2026-09-11',
      to_date: null,
      is_current: true,
    },
  ],
  personal_services: {
    current: [service()],
    available: [{ service_item: 'VPN', item_name: 'VPN', service_scope: 'User' }],
    blocked: [],
    target_reason: null,
  },
  devices: [held()],
  open_requests: [],
  attention: [],
  recent_activity: [
    { on: '2026-09-11', kind: 'device', entity: 'DEV-001', what: 'LAPTOP-JDOE handed over' },
  ],
  can_delete: false,
  delete_blockers: ['1 open service'],
  billing: { covered_until: '2026-08-31', last_billed_on: '2026-09-01' },
  notes: { latest: null, count: 0, log: [] },
  ...overrides,
});

const Address = () => { const location = useLocation(); return <output data-testid="address">{location.pathname + location.search}</output>; };

const renderPage = async (data: UserDetailData, query = '') => {
  vi.mocked(internal.getUser).mockResolvedValue(data);
  vi.mocked(internal.listCustomerRequests).mockResolvedValue([]);
  vi.mocked(internal.getDeviceFilterOptions).mockResolvedValue({
    customers: [],
    device_types: ['Laptop'],
    statuses: [],
    coverage: [],
    interface_types: ['Wi-Fi', 'LAN'],
  });
  vi.mocked(internal.getUserHistory).mockResolvedValue({
    past_devices: [
      {
        period: 'H1',
        name: 'DEV-OLD',
        hostname: 'LAPTOP-17',
        device_type: 'Laptop',
        serial_number: 'OLD-1',
        status: 'Stock',
        held_from: '2025-01-12',
        held_until: '2025-06-04',
      },
    ],
    past_personal_services: [],
    past_requests: [],
    activity: [],
  });

  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });

  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/msp/users/CU-001${query}`]}>
        <Address />
        <Routes>
          <Route path="/msp/users/:name" element={<UserDetail />} />
          <Route path="/msp/users" element={<div>Returned to list</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );

  await screen.findByText('John Doe');
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

// ------------------------------------------------------------------ the reading

describe('the page says who this is before anything else', () => {
  it('leads with the name, the department and the state', async () => {
    await renderPage(detail());

    expect(screen.getByText('John Doe')).toBeInTheDocument();
    expect(screen.getByText('Accounting')).toBeInTheDocument();
    expect(screen.getByText(/jdoe/)).toBeInTheDocument();
  });

  it('counts what is theirs and what their machines carry separately', async () => {
    await renderPage(detail());

    const header = screen.getByText('John Doe').closest('section') as HTMLElement;

    expect(within(header).getByText(/personal services/i)).toBeInTheDocument();
    expect(within(header).getByText(/device services/i)).toBeInTheDocument();
  });

  it('keeps the money out of the identity card', async () => {
    await renderPage(detail());

    const header = screen.getByText('John Doe').closest('section') as HTMLElement;

    expect(within(header).queryByText(/billed/i)).not.toBeInTheDocument();
    expect(screen.getByText(/billing & coverage/i)).toBeInTheDocument();
  });

  it('says nothing about signing in: a person here is not an account', async () => {
    await renderPage(detail());

    expect(screen.queryByText(/portal access/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/portal account/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /grant access|invite/i })).not.toBeInTheDocument();
  });
});

describe('what is theirs and what the machine carries', () => {
  it('reads a personal service in its own section', async () => {
    await renderPage(detail());

    expect(screen.getByText('Microsoft 365')).toBeInTheDocument();
  });

  it('lists a device service in the same table, with the machine that runs it', async () => {
    await renderPage(detail());

    const row = screen.getByText('Sophos Endpoint').closest('tr') as HTMLElement;

    expect(within(row).getByText('LAPTOP-JDOE')).toBeInTheDocument();
  });

  it('lists the machines they hold as a table, with serial and holding date', async () => {
    await renderPage(detail());

    const row = screen.getAllByText('LAPTOP-JDOE').map((cell) => cell.closest('tr') as HTMLElement).find((tr) => within(tr).queryByText(/DELL-93821/));

    expect(row).toBeTruthy();
    expect(within(row as HTMLElement).getByText('2026-09-11')).toBeInTheDocument();
  });

  it('says plainly when they hold nothing, and offers no request', async () => {
    await renderPage(
      detail({ devices: [], summary: { ...detail().summary, current_devices: 0 } })
    );

    expect(screen.getByText(/currently holds no device/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /request a device/i })).not.toBeInTheDocument();
  });

  it('shows how far each service is billed rather than its quantity', async () => {
    await renderPage(detail());

    expect(screen.getByRole('columnheader', { name: 'Billed up to' })).toBeInTheDocument();
    expect(screen.queryByText('Quantity')).not.toBeInTheDocument();
  });

  it('falls back to the person\'s own coverage, and says that is what it is', async () => {
    // most companies came in through the import, which records coverage against the person
    // and never as billing run lines. Those services read "Never" while the person above
    // them read a real date, which is the same screen contradicting itself
    await renderPage(
      detail({
        services: [portfolio({ last_billed_on: null })],
        billing: { covered_until: '2026-09-30', last_billed_on: null },
      })
    );

    const table = screen.getByRole('columnheader', { name: 'Billed up to' }).closest('table');

    expect(within(table as HTMLElement).getByText('2026-09-30')).toBeInTheDocument();
    expect(within(table as HTMLElement).getByText('User coverage')).toBeInTheDocument();
    expect(within(table as HTMLElement).queryByText('Never')).not.toBeInTheDocument();
  });

  it('prefers what a posted run actually covered, with no provenance note', async () => {
    await renderPage(
      detail({
        services: [portfolio({ last_billed_on: '2026-06-30' })],
        billing: { covered_until: '2026-09-30', last_billed_on: null },
      })
    );

    const table = screen.getByRole('columnheader', { name: 'Billed up to' }).closest('table');

    expect(within(table as HTMLElement).getByText('2026-06-30')).toBeInTheDocument();
    expect(within(table as HTMLElement).queryByText('User coverage')).not.toBeInTheDocument();
  });

  it('still says Never when nothing anywhere has a date', async () => {
    await renderPage(
      detail({
        services: [portfolio({ last_billed_on: null })],
        billing: { covered_until: null, last_billed_on: null },
      })
    );

    const table = screen.getByRole('columnheader', { name: 'Billed up to' }).closest('table');

    expect(within(table as HTMLElement).getByText('Never')).toBeInTheDocument();
  });
});

describe('Nexgen acts directly from here', () => {
  it('adds a service directly', async () => {
    await renderPage(detail());

    expect(screen.getAllByRole('button', { name: /add service/i }).length).toBeGreaterThan(0);
  });

  it('assigns a device directly', async () => {
    await renderPage(detail());

    expect(screen.getByRole('button', { name: /assign a device/i })).toBeInTheDocument();
  });

  it('offers suspend, change and stop in the row menu of a running service', async () => {
    await renderPage(detail());

    const row = screen.getByText('Microsoft 365').closest('tr') as HTMLElement;
    fireEvent.click(within(row).getByTitle('More options'));

    expect(await screen.findByRole('menuitem', { name: 'Suspend' })).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: 'Change service' })).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: 'Stop service' })).toBeInTheDocument();
  });

  it('offers transfer and return to stock in the row menu of a machine', async () => {
    await renderPage(detail());

    const row = screen.getAllByText('LAPTOP-JDOE').map((cell) => cell.closest('tr') as HTMLElement).find((tr) => within(tr).queryByText(/DELL-93821/)) as HTMLElement;
    fireEvent.click(within(row).getByTitle('More options'));

    expect(await screen.findByRole('menuitem', { name: /transfer to someone else/i })).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: /return to stock/i })).toBeInTheDocument();
  });

  it('opens no request from Nexgen\'s side', async () => {
    await renderPage(detail());

    expect(screen.queryByRole('button', { name: /new request/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/request a (change|suspension|closure)/i)).not.toBeInTheDocument();
  });

  it('still acts on a service a request is about, and says which request', async () => {
    await renderPage(
      detail({
        services: [portfolio({ allowed_actions: [], pending_request: 'SR-0125' })],
        personal_services: {
          current: [service({ allowed_actions: [], pending_request: 'SR-0125' })],
          available: [],
          blocked: [],
          target_reason: null,
        },
      })
    );

    const row = screen.getByText(/in request SR-0125/i).closest('tr') as HTMLElement;
    fireEvent.click(within(row).getByTitle('More options'));

    expect(await screen.findByRole('menuitem', { name: 'Suspend' })).toBeInTheDocument();
  });
});

describe('what needs looking at, and what is being done', () => {
  it('shows the backend’s own words and nothing invented here', async () => {
    await renderPage(
      detail({
        attention: [
          {
            code: 'DEVICE_SERIAL_MISSING',
            severity: 'warning',
            entity_type: 'Device',
            entity: 'DEV-001',
            message: 'LAPTOP-JDOE has no serial number.',
          },
        ],
      })
    );

    expect(screen.getByText('LAPTOP-JDOE has no serial number.')).toBeInTheDocument();
  });

  it('says nothing at all when there is nothing wrong', async () => {
    await renderPage(detail());

    expect(screen.queryByText(/^attention$/i)).not.toBeInTheDocument();
  });

  it('puts open requests above the past', async () => {
    await renderPage(
      detail({
        open_requests: [
          {
            name: 'SR-0125',
            status: 'In Progress',
            priority: 'High',
            request_type: 'Add',
            creation: '2026-09-01',
            modified: '2026-09-02',
            lines: [
              { idx: 1, action: 'Add', service_name: 'Microsoft 365', line_status: 'Approved', hostname: null },
            ],
            work_total: 5,
            work_done: 3,
          },
        ],
      })
    );

    const requests = screen.getByText('Open requests');
    const history = screen.getByText('Recent activity');

    expect(requests.compareDocumentPosition(history)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(screen.getByText(/3 of 5 work items done/i)).toBeInTheDocument();
  });
});

describe('the past is asked for, not carried', () => {
  it('does not fetch the history until somebody opens it', async () => {
    await renderPage(detail());

    expect(internal.getUserHistory).not.toHaveBeenCalled();
  });

  it('loads the older activity on demand, without repeating the tables above', async () => {
    await renderPage(detail());

    fireEvent.click(screen.getByRole('button', { name: /load older activity/i }));

    expect(await screen.findByText(/closed requests/i)).toBeInTheDocument();
    // the machines they gave back and the services that ended are in the page's own tables
    expect(screen.queryByText(/past devices/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/past personal services/i)).not.toBeInTheDocument();
  });
});

describe('somebody leaving, and coming back', () => {
  it('disables them while keeping service closure an explicit choice', async () => {
    const data = detail();
    await renderPage(data);
    vi.mocked(internal.disableClientUser).mockResolvedValue(data);

    fireEvent.click(screen.getByRole('button', { name: /^disable$/i }));

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/also end their open services/i)).toBeInTheDocument();
    expect(within(dialog).getByText(/services will stay open/i)).toBeInTheDocument();

    fireEvent.change(within(dialog).getByDisplayValue(/^\d{4}-\d{2}-\d{2}$/), {
      target: { value: '2026-09-01' },
    });
    fireEvent.click(within(dialog).getByRole('button', { name: /disable user/i }));

    await waitFor(() =>
      expect(internal.disableClientUser).toHaveBeenCalledWith({
        name: data.user.name,
        effective_date: '2026-09-01',
        reason: 'Departure',
        end_services: 0,
      })
    );
  });

  it('offers to reactivate somebody who has left, instead of disabling them again', async () => {
    const data = detail();
    const gone = {
      ...data,
      user: { ...data.user, lifecycle_status: 'Disabled', disabled_date: '2026-09-01', disabled_reason: 'Departure' },
    };
    await renderPage(gone);
    vi.mocked(internal.reactivateClientUser).mockResolvedValue(data);

    expect(screen.queryByRole('button', { name: /^disable$/i })).not.toBeInTheDocument();
    expect(screen.getByText(/\(Departure\)/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /^reactivate$/i }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: /^reactivate$/i }));

    await waitFor(() => expect(internal.reactivateClientUser).toHaveBeenCalledWith(data.user.name));
  });

  it('shows every machine that has been in their hands, open spell and closed', async () => {
    const data = detail();

    await renderPage({
      ...data,
      device_history: [
        ...data.device_history,
        {
          period: 'HOLD-0',
          device: 'DEV-002',
          hostname: 'LAPTOP-OLD',
          device_type: 'Laptop',
          serial_number: 'DELL-11111',
          device_status: 'Retired',
          from_date: '2026-01-05',
          to_date: '2026-09-10',
          is_current: false,
        },
      ],
    });

    expect(await screen.findByText('Device history · 2')).toBeInTheDocument();

    // the one they still hold says so; the one they gave back says when
    expect(screen.getByText('Still held')).toBeInTheDocument();
    expect(screen.getByText('LAPTOP-OLD')).toBeInTheDocument();
    expect(screen.getByText('DELL-11111')).toBeInTheDocument();
  });
});

describe('the row menus are the shared builders, item for item', () => {
  const noop = () => undefined;

  const serviceMenu = (status: string, currentHolding = true, canWrite = true) =>
    buildServiceAssignmentRowActions({
      status,
      canWrite,
      currentHolding,
      onSuspend: noop,
      onResume: noop,
      onChange: noop,
      onEnd: noop,
    });

  const deviceMenu = (canWrite: boolean) =>
    buildDeviceRowActions({
      canWrite,
      onAddService: noop,
      onTransfer: noop,
      onReturnToStock: noop,
      onOpen: noop,
    });

  const expectedShape = (actions: EntityRowAction[]) =>
    actions
      .filter((action) => !action.disabled)
      .flatMap((action, index) => (action.danger && index > 0 ? ['—', action.label] : [action.label]));

  const openedShape = async (row: HTMLElement) => {
    fireEvent.click(within(row).getByTitle('More options'));
    const menu = await screen.findByRole('menu');

    return Array.from(menu.children).map((element) =>
      element.getAttribute('role') === 'none' ? '—' : element.textContent
    );
  };

  const machineRow = () =>
    screen
      .getAllByText('LAPTOP-JDOE')
      .map((cell) => cell.closest('tr') as HTMLElement)
      .find((tr) => within(tr).queryByText(/DELL-93821/)) as HTMLElement;

  it.each(['Active', 'Suspended'])('renders the service builder for a %s service', async (status) => {
    await renderPage(detail({ services: [portfolio({ operational_status: status })] }));

    const row = screen.getByText('Microsoft 365').closest('tr') as HTMLElement;

    expect(await openedShape(row)).toEqual(expectedShape(serviceMenu(status)));
  });

  it('shows a future resume while suppressing a duplicate operation', async () => {
    await renderPage(detail({ services: [portfolio({
      operational_status: 'Suspended',
      billing_status: 'On Hold',
      recorded_operational_status: 'Active',
      dated_change: true,
      scheduled_changes: [{ action: 'resume', effective_date: '2099-12-01', status: 'Active' }],
    })] }));
    const row = screen.getByText('Microsoft 365').closest('tr') as HTMLElement;
    expect(within(row).getByText('SUSPENDED')).toBeInTheDocument();
    expect(within(row).getByText('Resumes on 2099-12-01')).toBeInTheDocument();
    expect(within(row).getByRole('button', { name: 'More options' })).toBeDisabled();
  });

  it('renders no menu for a service on a machine they gave back, as the builder says', async () => {
    await renderPage(
      detail({
        services: [
          portfolio({
            name: 'SA-OLD',
            service_name: 'Sophos Endpoint',
            assignment_scope: 'Device',
            managed_device: 'DEV-OLD',
            target: 'LAPTOP-OLD',
            current_holding: false,
          }),
        ],
      })
    );

    // it is no longer one of their current services: the file keeps it under All services
    fireEvent.click(screen.getByTitle('Current'));
    fireEvent.click(screen.getByText('All services'));

    const row = screen.getByText('Sophos Endpoint').closest('tr') as HTMLElement;

    expect(serviceMenu('Active', false)).toEqual([]);
    expect(within(row).queryByTitle('More options')).not.toBeInTheDocument();
    expect(within(row).getByText(/Previously held/)).toBeInTheDocument();
  });

  it('renders the device builder for a machine they hold', async () => {
    await renderPage(detail());

    expect(await openedShape(machineRow())).toEqual(expectedShape(deviceMenu(true)));
  });

  it('gives the read-only portal viewer what the builders give without write permission', async () => {
    vi.mocked(portalApi.getUserFile).mockResolvedValue(detail());
    vi.mocked(portalApi.getMyApprovalRights).mockResolvedValue({
      customer: 'ACME',
      has_authority: false,
      can_submit: false,
      can_approve: false,
      department: null,
      awaiting: 0,
    } as Awaited<ReturnType<typeof portalApi.getMyApprovalRights>>);

    const client = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/portal/users/CU-001']}>
          <Routes>
            <Route path="/portal/users/:name" element={<UserDetail portal />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    await screen.findByText('John Doe');

    const serviceRow = screen.getByText('Microsoft 365').closest('tr') as HTMLElement;

    expect(serviceMenu('Active', true, false)).toEqual([]);
    expect(within(serviceRow).queryByTitle('More options')).not.toBeInTheDocument();
    expect(await openedShape(machineRow())).toEqual(expectedShape(deviceMenu(false)));
    expect(expectedShape(deviceMenu(false))).toEqual(['Open device']);
  });
});

it('returns to the originating customer, search and page context', async () => {
  const origin = '/msp/users?customer=ACME&q=laptop&start=40&rows=20';
  await renderPage(detail(), `?returnTo=${encodeURIComponent(origin)}`);
  fireEvent.click(screen.getByRole('button', { name: 'Back to users' }));
  expect(screen.getByTestId('address')).toHaveTextContent(origin);
});

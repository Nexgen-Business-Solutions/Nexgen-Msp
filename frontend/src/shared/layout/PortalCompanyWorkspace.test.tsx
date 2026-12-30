import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as portal from '@/lib/api/portal';
import { usePortalFilters } from '@/features/portal/store/usePortalFilters';
import { useDepartments, useMyApprovalRights, usePortalSummary } from '@/features/portal/hooks/usePortal';
import AppLayout from './AppLayout';

const context = vi.hoisted(() => ({ roles: ['MSP Customer Manager'], customers: ['A', 'B'], user: 'manager@example.invalid' }));
vi.mock('@/shared/hooks/useSession', () => ({ useSession: () => ({ data: context }) }));
vi.mock('./AppHeader', () => ({ default: () => <div>Header</div> }));
vi.mock('./AppSidebar', () => ({ default: () => <div>Sidebar</div> }));
vi.mock('./Breadcrumb', () => ({ default: () => <div>Breadcrumb</div> }));
vi.mock('@/lib/api/portal', async (original) => ({
  ...await original<typeof import('@/lib/api/portal')>(),
  getSummary: vi.fn(), getMyApprovalRights: vi.fn(), listDepartments: vi.fn(),
}));

function Dashboard() {
  const summary = usePortalSummary();
  useMyApprovalRights();
  useDepartments();
  return <h2>Dashboard {summary.data?.customer}</h2>;
}
function show(entry = '/msp') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter([
    { path: '/msp', element: <AppLayout />, children: [
      { index: true, element: <Dashboard /> },
      { path: 'requests/new', element: <h2>Requested page</h2> },
      { path: 'requests/:name', element: <h2>Requested page</h2> },
    ] },
  ], { initialEntries: [entry] });
  render(<QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}
beforeEach(() => {
  context.roles = ['MSP Customer Manager'];
  context.customers = ['A', 'B'];
  usePortalFilters.getState().setCustomer(null);
  vi.mocked(portal.getSummary).mockImplementation(async (customer) => ({ customer }) as portal.PortalSummary);
  vi.mocked(portal.getMyApprovalRights).mockResolvedValue({ can_submit: true } as portal.ApprovalRights);
  vi.mocked(portal.listDepartments).mockResolvedValue([]);
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });

it('requires an explicit company choice when more than one membership is valid', () => {
  show();
  expect(screen.getByRole('combobox', { name: 'Company workspace' })).toHaveValue('');
  expect(screen.getByText('Choose a company to open its workspace.')).toBeInTheDocument();
  expect(portal.getSummary).not.toHaveBeenCalled();
  expect(portal.getMyApprovalRights).not.toHaveBeenCalled();
  expect(portal.listDepartments).not.toHaveBeenCalled();
});

it('switches every dashboard query to the selected authorized company', async () => {
  show('/msp?company=A');
  await screen.findByRole('heading', { name: 'Dashboard A' });
  expect(portal.getMyApprovalRights).toHaveBeenCalledWith('A', expect.anything());
  expect(portal.listDepartments).toHaveBeenCalledWith('A', expect.anything());
  fireEvent.change(screen.getByRole('combobox', { name: 'Company workspace' }), { target: { value: 'B' } });
  await screen.findByRole('heading', { name: 'Dashboard B' });
  expect(usePortalFilters.getState().customer).toBe('B');
  await waitFor(() => expect(portal.getSummary).toHaveBeenCalledWith('B', expect.anything()));
  expect(portal.getMyApprovalRights).toHaveBeenCalledWith('B', expect.anything());
  expect(portal.listDepartments).toHaveBeenCalledWith('B', expect.anything());
  expect(vi.mocked(portal.getSummary).mock.calls.map(([customer]) => customer)).not.toContain(undefined);
});

it('does not load an unauthorized company supplied through the URL', () => {
  show('/msp?company=OUTSIDE');
  expect(screen.getByRole('combobox', { name: 'Company workspace' })).toHaveValue('');
  expect(screen.queryByRole('option', { name: 'OUTSIDE' })).not.toBeInTheDocument();
  expect(portal.getSummary).not.toHaveBeenCalled();
});

it.each(['/msp/requests/REQ-1?view=activity#notes', '/msp/requests/new?edit=REQ-1&service=VPN'])('preserves the initial requested URL while choosing a company: %s', async (entry) => {
  const router = show(entry);
  expect(screen.queryByRole('heading', { name: 'Requested page' })).not.toBeInTheDocument();
  fireEvent.change(screen.getByRole('combobox', { name: 'Company workspace' }), { target: { value: 'A' } });
  await screen.findByRole('heading', { name: 'Requested page' });
  const original = new URL(entry, 'https://example.invalid');
  expect(router.state.location.pathname).toBe(original.pathname);
  expect(router.state.location.hash).toBe(original.hash);
  const params = new URLSearchParams(router.state.location.search);
  original.searchParams.forEach((value, key) => expect(params.get(key)).toBe(value));
  expect(params.get('company')).toBe('A');
  expect(portal.getSummary).not.toHaveBeenCalled();
});

it('opens the sole allowed company without restricting mixed-role staff', async () => {
  context.customers = ['A'];
  show();
  await screen.findByRole('heading', { name: 'Dashboard A' });
  cleanup();
  context.roles = ['MSP Technician', 'MSP Customer Manager'];
  show();
  expect(screen.queryByRole('combobox', { name: 'Company workspace' })).not.toBeInTheDocument();
});

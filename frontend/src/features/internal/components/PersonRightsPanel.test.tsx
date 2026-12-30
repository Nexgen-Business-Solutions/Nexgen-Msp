import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import PersonRightsPanel from './PersonRightsPanel';

vi.mock('@/lib/api/internal', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/api/internal')>(),
  getAccountRights: vi.fn(), setAccountRights: vi.fn(), listDepartmentOptions: vi.fn(),
}));

const user = 'operator@example.invalid';
const row = (customer: string | null): internal.AccountRights => ({
  user, customer, customers: ['Company A', 'Company B'], is_customer_account: true,
  named: customer === 'Company B', department: null,
  can_submit: false, can_approve: customer === 'Company B',
  status: customer === 'Company B' ? 'Inactive' : null,
  effective_from: '2030-01-01', effective_to: '2030-12-31',
  deciding: false, authority_enabled: true,
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(internal.getAccountRights).mockImplementation(async (_user, _signal, customer) => row(customer ?? null));
  vi.mocked(internal.setAccountRights).mockImplementation(async (_user, _rights, customer) => row(customer ?? null));
  vi.mocked(internal.listDepartmentOptions).mockResolvedValue([]);
});
afterEach(cleanup);

const show = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const invalidations = vi.spyOn(client, 'invalidateQueries');
  render(<QueryClientProvider client={client}><PersonRightsPanel user={user} /></QueryClientProvider>);
  return invalidations;
};

describe('account decision rights across companies', () => {
  it('requires a company selection and shows its own rights and relationship state', async () => {
    show();
    const select = await screen.findByRole('combobox', { name: 'Customer for decision rights' });
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    fireEvent.change(select, { target: { value: 'Company B' } });
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /Approve their company/ })).toBeChecked());
    expect(screen.getByText(/This relationship is stood down/)).toBeInTheDocument();
    expect(internal.getAccountRights).toHaveBeenLastCalledWith(user, expect.any(AbortSignal), 'Company B');
  });

  it('saves only the selected company and refreshes account and customer views', async () => {
    const invalidations = show();
    fireEvent.change(await screen.findByRole('combobox', { name: 'Customer for decision rights' }), {
      target: { value: 'Company B' },
    });
    fireEvent.click(await screen.findByRole('checkbox', { name: /Raise requests/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(internal.setAccountRights).toHaveBeenCalledWith(
      user, { can_submit: true, can_approve: true, department: '' }, 'Company B'
    ));
    expect(invalidations).toHaveBeenCalledWith({ queryKey: ['internal', 'authority', 'Company B'] });
    expect(invalidations).toHaveBeenCalledWith({ queryKey: ['internal', 'team', 'detail', user] });
  });

  it('explains that an unnamed account has neither submission nor approval rights', async () => {
    show();
    fireEvent.change(await screen.findByRole('combobox', { name: 'Customer for decision rights' }), {
      target: { value: 'Company A' },
    });
    expect(await screen.findByText(/No request or approval rights have been granted for Company A/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  });
});

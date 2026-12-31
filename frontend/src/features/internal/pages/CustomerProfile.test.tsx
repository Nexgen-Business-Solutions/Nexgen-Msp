import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import CustomerProfile from './CustomerProfile';

vi.mock('@/lib/api/internal', async (original) => ({
  ...await original<typeof import('@/lib/api/internal')>(),
  getCustomerDetails: vi.fn(), getCustomerOptions: vi.fn(), saveCustomerDetails: vi.fn(),
}));
const profile = (edit = true, shared = false) => ({
  name: 'ACME', customer_name: 'Acme Ltd', website: 'https://old.example',
  can: { edit_profile: edit, edit_commercial: false, manage_contracts: false, manage_pricing: false },
  shared: { address: shared }, counts: { users: 2, devices: 3, contracts: 1 },
  address: { name: 'ADDR-1', address_line1: '12 High Street', address_line2: '', city: 'Paris', state: '', pincode: '', country: 'France', phone: '', email_id: '' },
  contact: { name: 'CONTACT-1', first_name: 'Alice', last_name: 'Martin', email_id: 'alice@example.test', phone: '', shared },
}) as internal.CustomerDetails;

const show = async (edit = true, shared = false) => {
  vi.mocked(internal.getCustomerDetails).mockResolvedValue(profile(edit, shared));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
    <MemoryRouter initialEntries={['/msp/customer-profiles/ACME']}><Routes><Route path="/msp/customer-profiles/:customer" element={<CustomerProfile />} /></Routes></MemoryRouter>
  </QueryClientProvider>);
  await screen.findByRole('heading', { name: 'Acme Ltd' });
};
beforeEach(() => { vi.mocked(internal.getCustomerOptions).mockResolvedValue({ countries: ['France'] } as never); });
afterEach(() => { cleanup(); vi.clearAllMocks(); });

it('uses server capabilities to give technicians a read-only profile without commercial controls', async () => {
  await show(false);
  expect(screen.getByText(/read-only for your account/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Edit company profile' })).not.toBeInTheDocument();
  expect(screen.queryByText('Billing preferences')).not.toBeInTheDocument();
});

it('saves only profile fields and immediately displays the updated profile', async () => {
  await show();
  vi.mocked(internal.saveCustomerDetails).mockResolvedValue({ ...profile(), website: 'https://new.example' });
  fireEvent.click(screen.getByRole('button', { name: 'Edit company profile' }));
  expect(screen.queryByLabelText('Currency')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Name')).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Website'), { target: { value: 'https://new.example' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save profile' }));
  await waitFor(() => expect(internal.saveCustomerDetails).toHaveBeenCalledWith({ customer: 'ACME', details: { website: 'https://new.example' } }));
  expect(await screen.findByText('https://new.example')).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
});

it('keeps shared contact and address records read-only but allows an independent website correction', async () => {
  await show(true, true);
  fireEvent.click(screen.getByRole('button', { name: 'Edit company profile' }));
  expect(screen.getByLabelText('Address line 1')).toBeDisabled();
  expect(screen.getByLabelText('Contact email')).toBeDisabled();
  expect(screen.getByLabelText('Website')).toBeEnabled();
});

it('preserves values and offers a retry after the server refuses a profile save', async () => {
  await show();
  vi.mocked(internal.saveCustomerDetails).mockRejectedValue(new Error('Profile could not be saved.'));
  fireEvent.click(screen.getByRole('button', { name: 'Edit company profile' }));
  fireEvent.change(screen.getByLabelText('Website'), { target: { value: 'https://retry.example' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save profile' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Profile could not be saved');
  expect(screen.getByLabelText('Website')).toHaveValue('https://retry.example');
  expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled();
});

it('locks every mutable profile field during a pending save and restores editing on failure', async () => {
  let fail: (error: Error) => void = () => undefined;
  vi.mocked(internal.saveCustomerDetails).mockImplementation(() => new Promise((_resolve, reject) => { fail = reject; }));
  await show();
  fireEvent.click(screen.getByRole('button', { name: 'Edit company profile' }));
  fireEvent.change(screen.getByLabelText('Website'), { target: { value: 'https://pending.example' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save profile' }));
  await waitFor(() => expect(internal.saveCustomerDetails).toHaveBeenCalledOnce());
  for (const label of ['Website', 'Address line 1', 'First name', 'Contact email']) expect(screen.getByLabelText(label)).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Country: France' })).toBeDisabled();
  await act(async () => fail(new Error('Retry this save')));
  expect(await screen.findByRole('alert')).toHaveTextContent('Retry this save');
  expect(screen.getByLabelText('Website')).toBeEnabled();
  expect(screen.getByLabelText('Website')).toHaveValue('https://pending.example');
});

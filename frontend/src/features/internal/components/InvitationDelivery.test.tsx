import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import AccountDetail from '../pages/AccountDetail';
import InviteTeamModal from './InviteTeamModal';

vi.mock('@/lib/api/internal', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/api/internal')>(),
  getTeamMember: vi.fn(), getTeamOptions: vi.fn(),
  resendTeamInvitation: vi.fn(), createAccount: vi.fn(),
}));
vi.mock('@/shared/hooks/useSession', () => ({ useSession: () => ({ data: { user: 'admin@example.test' } }) }));
vi.mock('./AccessReferencesPanel', () => ({ default: () => null }));
vi.mock('./PersonRightsPanel', () => ({ default: () => null }));

const address = 'colleague@example.test';
const account = (name = address): internal.TeamMemberDetail => ({
  name, full_name: 'Colleague', first_name: 'Colleague', last_name: null,
  enabled: 1, user_type: 'Website User', creation: '2026-01-01', last_active: null,
  last_login: null, last_password_reset_date: null, kind: 'Technician',
  role_label: 'Technician', role: 'MSP Technician', roles: ['MSP Technician'],
  desk_access: false, customers: [], sign_ins: [], two_factor: false,
  is_self: false, can_invite: true,
  access: {
    status: 'NOT_CUSTOMER_ACCOUNT', message: null, customer_roles: [],
    internal_roles: ['MSP Technician'], contact_customers: [], permission_customers: [],
    added_contact_links: [], added_permissions: [], removed_permissions: [],
  },
  abilities: { role: 'MSP Technician', role_label: 'Technician', family: 'internal', scope: 'All customers', groups: [] },
});

const receipt = (state: 'Queued' | 'Failed' | 'Unknown') => ({ sent_to: address, state, error: null });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(internal.getTeamMember).mockImplementation(async (name) => account(name));
  vi.mocked(internal.getTeamOptions).mockResolvedValue({
    internal_roles: [{ value: 'MSP Technician', label: 'Technician' }],
    customer_roles: [{ value: 'MSP Customer Operator', label: 'Customer Operator' }],
    roles: ['MSP Technician'], labels: { 'MSP Technician': 'Technician' }, kinds: [],
    customers: ['Company One'],
  });
});
afterEach(cleanup);

const Provider = ({ children }: { children: React.ReactNode }) => {
  // An app-level retry setting must never cause a second invitation automatically.
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: 3, retryDelay: 0 } },
    logger: { log: console.log, warn: console.warn, error: vi.fn() },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

const OtherAccount = () => {
  const navigate = useNavigate();
  return <button onClick={() => navigate('/msp/accounts/other@example.test')}>View other account</button>;
};

const showAccount = async () => {
  render(<Provider><MemoryRouter initialEntries={[`/msp/accounts/${address}`]}>
    <OtherAccount />
    <Routes><Route path="/msp/accounts/:email" element={<AccountDetail />} /></Routes>
  </MemoryRouter></Provider>);
  await screen.findByText(address);
  await screen.findByRole('button', { name: 'Send a password link' });
};

const fillCreation = async (onClose = vi.fn()) => {
  render(<Provider><MemoryRouter><InviteTeamModal open onClose={onClose} /></MemoryRouter></Provider>);
  await waitFor(() => expect(internal.getTeamOptions).toHaveBeenCalled());
  fireEvent.change(screen.getByPlaceholderText('Marie'), { target: { value: 'Colleague' } });
  fireEvent.change(screen.getByPlaceholderText('marie.dupont@company.com'), { target: { value: address } });
  fireEvent.click(screen.getByRole('button', { name: 'Customer account' }));
  fireEvent.click(await screen.findByRole('option', { name: /Nexgen account/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Choose a role' }));
  fireEvent.click(await screen.findByRole('option', { name: /Technician/ }));
  return onClose;
};

describe('account invitation delivery feedback', () => {
  it('reports a queued invitation without claiming it was delivered', async () => {
    vi.mocked(internal.resendTeamInvitation).mockResolvedValue(receipt('Queued'));
    await showAccount();
    fireEvent.click(screen.getByRole('button', { name: 'Send a password link' }));
    const feedback = await screen.findByRole('status');
    expect(feedback).toHaveTextContent('Invitation queued');
    expect(feedback).toHaveTextContent('Delivery has not been confirmed');
    expect(screen.queryByText('Invitation sent')).not.toBeInTheDocument();
    expect(internal.resendTeamInvitation).toHaveBeenCalledTimes(1);
  });

  it('makes a confirmed failure visible and permits a deliberate new attempt', async () => {
    vi.mocked(internal.resendTeamInvitation)
      .mockResolvedValueOnce(receipt('Failed')).mockResolvedValueOnce(receipt('Queued'));
    await showAccount();
    fireEvent.click(screen.getByRole('button', { name: 'Send a password link' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invitation not queued');
    const retry = screen.getByRole('button', { name: 'Try invitation again' });
    expect(retry).toBeEnabled();
    expect(internal.resendTeamInvitation).toHaveBeenCalledTimes(1);
    fireEvent.click(retry);
    expect(await screen.findByRole('status')).toHaveTextContent('Invitation queued');
    expect(internal.resendTeamInvitation).toHaveBeenCalledTimes(2);
  });

  it('requires review for Unknown and offers no automatic or immediate resend', async () => {
    vi.mocked(internal.resendTeamInvitation).mockResolvedValue(receipt('Unknown'));
    await showAccount();
    fireEvent.click(screen.getByRole('button', { name: 'Send a password link' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invitation delivery unconfirmed');
    expect(screen.getByRole('alert')).toHaveTextContent('before deciding whether to resend');
    expect(screen.getByRole('link', { name: 'Review notifications' })).toHaveAttribute('href', '/msp/notifications');
    expect(screen.getByRole('button', { name: 'Review delivery before resending' })).toBeDisabled();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(internal.resendTeamInvitation).toHaveBeenCalledTimes(1);
  });

  it('treats an interrupted response as unconfirmed and overrides automatic mutation retries', async () => {
    vi.mocked(internal.resendTeamInvitation).mockRejectedValue(new Error('Response interrupted'));
    await showAccount();
    fireEvent.click(screen.getByRole('button', { name: 'Send a password link' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invitation delivery unconfirmed');
    expect(screen.getByRole('button', { name: 'Review delivery before resending' })).toBeDisabled();
    expect(internal.resendTeamInvitation).toHaveBeenCalledTimes(1);
  });

  it('does not carry another account’s outcome onto the next account', async () => {
    vi.mocked(internal.resendTeamInvitation).mockResolvedValue(receipt('Unknown'));
    await showAccount();
    fireEvent.click(screen.getByRole('button', { name: 'Send a password link' }));
    await screen.findByRole('alert');
    fireEvent.click(screen.getByRole('button', { name: 'View other account' }));
    await screen.findByText('other@example.test');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Send a password link' })).toBeEnabled();
  });
});

describe('account creation with independent invitation delivery', () => {
  it.each([
    ['Queued', 'Invitation queued'], ['Failed', 'Invitation not queued'],
    ['Unknown', 'Invitation delivery unconfirmed'],
  ] as const)('keeps the created account visible when the invitation is %s', async (state, title) => {
    vi.mocked(internal.createAccount).mockResolvedValue({ ...account(), invitation: receipt(state) });
    const onClose = await fillCreation();
    fireEvent.click(screen.getByRole('button', { name: 'Create the account' }));
    const dialog = await screen.findByRole('dialog', { name: 'Account created' });
    expect(within(dialog).getByText(/The account for/)).toHaveTextContent(`The account for ${address} has been created.`);
    expect(within(dialog).getByText(title)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Create the account' })).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    expect(internal.createAccount).toHaveBeenCalledTimes(1);
    if (state === 'Unknown') {
      expect(within(dialog).getByRole('alert')).toHaveTextContent('before deciding whether to resend');
      expect(within(dialog).queryByRole('status')).not.toBeInTheDocument();
    }
    fireEvent.click(within(dialog).getByRole('button', { name: 'Done' }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('distinguishes a deliberately skipped invitation from a delivery failure', async () => {
    vi.mocked(internal.createAccount).mockResolvedValue({ ...account(), invitation: null });
    await fillCreation();
    fireEvent.click(screen.getByRole('checkbox', { name: 'Email them the invitation now' }));
    fireEvent.click(screen.getByRole('button', { name: 'Create the account' }));
    expect(await screen.findByRole('dialog', { name: 'Account created' })).toHaveTextContent('No invitation was requested');
    expect(internal.createAccount).toHaveBeenCalledWith(expect.objectContaining({ send_email: 0 }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keeps the pending creation on screen and prevents edits or duplicate submissions', async () => {
    let resolve!: (result: Awaited<ReturnType<typeof internal.createAccount>>) => void;
    vi.mocked(internal.createAccount).mockReturnValue(new Promise((done) => { resolve = done; }));
    const onClose = await fillCreation();
    fireEvent.click(screen.getByRole('button', { name: 'Create the account' }));
    await waitFor(() => expect(screen.getByPlaceholderText('Marie')).toBeDisabled());
    expect(screen.getByPlaceholderText('marie.dupont@company.com')).toBeDisabled();
    expect(screen.getByRole('checkbox', { name: 'Email them the invitation now' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(onClose).not.toHaveBeenCalled();
    resolve({ ...account(), invitation: receipt('Unknown') });
    await screen.findByRole('dialog', { name: 'Account created' });
    expect(internal.createAccount).toHaveBeenCalledTimes(1);
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import NotifyRecipientsModal from './NotifyRecipientsModal';

vi.mock('@/lib/api/internal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/internal')>();
  return { ...actual, getInvoiceRecipients: vi.fn(), getInvoiceEmailRecipients: vi.fn(), downloadInvoiceEmailPdf: vi.fn() };
});
const recipients = (overrides: Record<string, unknown> = {}) => ({
  customer: 'Customer A',
  billing_contact: { contact: 'Accounts', full_name: 'Accounts Payable', email: 'accounts@example.test', refusal: null },
  portal_users: [{ user: 'portal@example.test', email: 'portal@example.test', full_name: 'Portal User' }],
  ...overrides,
});
const invoice = (overrides: Record<string, unknown> = {}) => ({
  ...recipients(), invoice: 'INV-1', customer_name: 'Customer A', posting_date: '2026-09-30',
  period: 'September 2026', currency: 'USD', grand_total: 167, is_return: false, status: 'Unpaid',
  pdf: { filename: 'Invoice-INV-1.pdf', print_format: 'Nexgen MSP Invoice' }, attempts: [],
  subject: 'Invoice INV-1', message: 'Your invoice is ready.\nTotal: USD 167.00', ...overrides,
});
const confirm = vi.fn();
const show = (manual = false, props: Record<string, unknown> = {}) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <NotifyRecipientsModal open {...(manual ? { invoice: 'INV-1', requireRecipient: true } : { run: 'RUN-1' })}
      confirmLabel={manual ? 'Send invoice' : 'Submit invoice'} onCancel={() => {}} onConfirm={confirm} {...props} />
  </QueryClientProvider>
);
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(internal.getInvoiceRecipients).mockResolvedValue(recipients() as never);
  vi.mocked(internal.getInvoiceEmailRecipients).mockResolvedValue(invoice() as never);
});
afterEach(cleanup);

describe('automatic posting notice', () => {
  it('offers only the accounting contact even when portal accounts exist', async () => {
    show();
    expect(await screen.findByText('Accounts Payable')).toBeInTheDocument();
    expect(screen.getAllByRole('checkbox')).toHaveLength(1);
    expect(screen.getByRole('checkbox')).toBeChecked();
    expect(screen.queryByText('Portal User')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Submit invoice' }));
    expect(confirm).toHaveBeenCalledWith(['accounts@example.test']);
  });
  it('allows posting with an explicit skipped notice', async () => {
    show();
    fireEvent.click(await screen.findByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: 'Submit invoice without telling anyone' }));
    expect(confirm).toHaveBeenCalledWith([]);
  });
  it('has no portal fallback when the accounting contact is missing', async () => {
    vi.mocked(internal.getInvoiceRecipients).mockResolvedValue(recipients({ billing_contact: { email: null, refusal: 'No accounting contact.' } }) as never);
    show();
    expect(await screen.findByText(/Posting will skip the notice/)).toBeInTheDocument();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(screen.queryByText('Portal User')).not.toBeInTheDocument();
  });
  it('keeps submission disabled when recipients fail to load', async () => {
    vi.mocked(internal.getInvoiceRecipients).mockRejectedValue(new Error('Recipients unavailable'));
    show();
    expect(await screen.findByRole('alert')).toHaveTextContent('Recipients unavailable');
    expect(screen.getByRole('button', { name: /Submit invoice/ })).toBeDisabled();
    expect(confirm).not.toHaveBeenCalled();
  });
});

describe('manual invoice composer', () => {
  it('requires review before any send and carries typed To/CC and edited content', async () => {
    show(true);
    const to = await screen.findByLabelText('To');
    fireEvent.change(to, { target: { value: 'new@example.test, NEW@example.test' } });
    fireEvent.change(screen.getByLabelText('CC'), { target: { value: 'new@example.test; copy@example.test; COPY@example.test' } });
    fireEvent.change(screen.getByLabelText('Subject'), { target: { value: 'Reviewed September invoice' } });
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Hello accounts,\nPlease see the attached invoice.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Review email' }));
    expect(confirm).not.toHaveBeenCalled();
    const review = screen.getByRole('region', { name: 'Email review' });
    expect(within(review).getByText('new@example.test')).toBeInTheDocument();
    expect(within(review).getByText('copy@example.test')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Send invoice' }));
    expect(confirm).toHaveBeenCalledWith(['new@example.test'], {
      to: ['new@example.test'], cc: ['copy@example.test'], subject: 'Reviewed September invoice',
      message: 'Hello accounts,\nPlease see the attached invoice.',
    });
  });
  it('allows an explicit recipient without a saved accountant or portal account', async () => {
    vi.mocked(internal.getInvoiceEmailRecipients).mockResolvedValue(invoice({ billing_contact: { email: null }, portal_users: [] }) as never);
    show(true);
    fireEvent.change(await screen.findByLabelText('To'), { target: { value: 'external@example.test' } });
    fireEvent.click(screen.getByRole('button', { name: 'Review email' }));
    expect(screen.getByRole('button', { name: 'Send invoice' })).toBeEnabled();
  });
  it.each(['not-an-address', 'a@example.test\rBcc: leak@example.test'])('refuses invalid address %s', async (address) => {
    show(true);
    fireEvent.change(await screen.findByLabelText('To'), { target: { value: address } });
    expect(screen.getByRole('button', { name: 'Review email' })).toBeDisabled();
    expect(confirm).not.toHaveBeenCalled();
  });
  it('refuses an empty To even with CC', async () => {
    show(true);
    fireEvent.change(await screen.findByLabelText('To'), { target: { value: '' } });
    fireEvent.change(screen.getByLabelText('CC'), { target: { value: 'copy@example.test' } });
    expect(screen.getByRole('button', { name: 'Review email' })).toBeDisabled();
  });
  it('requires another review after editing the reviewed message', async () => {
    show(true);
    await screen.findByLabelText('To');
    fireEvent.click(screen.getByRole('button', { name: 'Review email' }));
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Changed content' } });
    expect(screen.queryByRole('button', { name: 'Send invoice' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review email' })).toBeEnabled();
  });
  it('offers the actual invoice PDF separately for review', async () => {
    show(true);
    fireEvent.click(await screen.findByRole('button', { name: /Review attached PDF/ }));
    expect(internal.downloadInvoiceEmailPdf).toHaveBeenCalledWith('INV-1');
  });
  it('shows an actionable PDF failure without clearing recipient edits', async () => {
    vi.mocked(internal.downloadInvoiceEmailPdf).mockRejectedValue(new Error('PDF renderer unavailable'));
    show(true);
    fireEvent.change(await screen.findByLabelText('To'), { target: { value: 'new@example.test' } });
    fireEvent.click(screen.getByRole('button', { name: /Review attached PDF/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('PDF renderer unavailable');
    expect(screen.getByLabelText('To')).toHaveValue('new@example.test');
  });
  it('shows exact previous channels and failures', async () => {
    vi.mocked(internal.getInvoiceEmailRecipients).mockResolvedValue(invoice({ attempts: [{ invoice: 'INV-1', request_id: 'attempt-1', state: 'Failed', to: ['new@example.test'], cc: ['copy@example.test'], on: '2026-09-30', by: 'Admin', error: 'Mail unavailable' }] }) as never);
    show(true);
    const history = await screen.findByRole('region', { name: 'Previous sends' });
    expect(within(history).getByText('Failed')).toBeInTheDocument();
    expect(within(history).getByText('copy@example.test')).toBeInTheDocument();
    expect(within(history).getByText('Mail unavailable')).toBeInTheDocument();
  });
  it('explains an Unknown previous send even when no error text was stored', async () => {
    vi.mocked(internal.getInvoiceEmailRecipients).mockResolvedValue(invoice({ attempts: [{
      invoice: 'INV-1', request_id: 'uncertain-1', state: 'Unknown', to: ['accounts@example.test'], cc: [],
    }] }) as never);
    show(true);
    const history = await screen.findByRole('region', { name: 'Previous sends' });
    expect(within(history).getByText('Unknown')).toBeInTheDocument();
    expect(within(history).getByText(/Review notification history and the email queue before deciding whether to resend/)).toBeInTheDocument();
  });
  it('keeps the send disabled during an in-flight request', async () => {
    show(true, { busy: true });
    expect(await screen.findByRole('button', { name: 'Sending…' })).toBeDisabled();
  });
  it('protects invoice identity and customer names from translation', async () => {
    show(true);
    expect((await screen.findByText('INV-1')).closest('[translate="no"]')).toBeTruthy();
    expect(screen.getByText('Customer A').closest('[translate="no"]')).toBeTruthy();
    await waitFor(() => expect(internal.getInvoiceEmailRecipients).toHaveBeenCalled());
  });
});

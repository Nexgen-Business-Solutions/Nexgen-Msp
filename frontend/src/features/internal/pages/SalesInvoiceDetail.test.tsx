import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import * as internal from '@/lib/api/internal';
import SalesInvoiceDetail from './SalesInvoiceDetail';

vi.mock('@/lib/api/internal', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/lib/api/internal')>(),
  getSalesInvoiceDetail: vi.fn(), listMspContracts: vi.fn(),
  getInvoiceEmailRecipients: vi.fn(), sendInvoiceEmail: vi.fn(),
}));

const outcome = (state: string) => ({ invoice: 'INV-1', state, to: ['accounts@example.test'], cc: [] });
const draw = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
    <MemoryRouter initialEntries={['/msp/billing/invoices/INV-1']}>
      <Routes>
        <Route path="/msp/billing/invoices/:name" element={<SalesInvoiceDetail />} />
        <Route path="/msp/notifications" element={<h1>Notification review</h1>} />
      </Routes>
    </MemoryRouter>
  </QueryClientProvider>
);

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(internal.getSalesInvoiceDetail).mockResolvedValue({
    name: 'INV-1', customer: 'Customer A', customer_name: 'Customer A', company: 'MSP',
    docstatus: 1, status: 'Unpaid', currency: 'USD', items: [], payment_schedule: [], returns: [],
    signed_total: 100, signed_net_total: 100, signed_outstanding: 100, total_taxes_and_charges: 0,
    billing_run: 'RUN-1', posting_date: '2026-09-30', due_date: '2026-10-30',
  } as never);
  vi.mocked(internal.listMspContracts).mockResolvedValue([]);
  vi.mocked(internal.getInvoiceEmailRecipients).mockResolvedValue({
    invoice: 'INV-1', customer: 'Customer A', customer_name: 'Customer A', currency: 'USD',
    posting_date: '2026-09-30', grand_total: 100, period: 'September 2026',
    billing_contact: { email: 'accounts@example.test' }, portal_users: [],
    subject: 'Invoice INV-1', message: 'Your invoice is attached.', attempts: [],
    pdf: { filename: 'Invoice-INV-1.pdf' },
  } as never);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

async function sendFirst() {
  fireEvent.click(await screen.findByRole('button', { name: 'Send by email' }));
  await screen.findByLabelText('To');
  fireEvent.click(screen.getByRole('button', { name: 'Review email' }));
  fireEvent.click(screen.getByRole('button', { name: 'Send invoice' }));
}

describe('manual invoice delivery receipts', () => {
  it('preserves an Unknown attempt as a warning and routes to review instead of resend', async () => {
    const ids = vi.spyOn(crypto, 'randomUUID');
    vi.mocked(internal.sendInvoiceEmail).mockResolvedValue(outcome('Unknown') as never);
    draw();
    await sendFirst();
    expect(await screen.findByRole('alert')).toHaveTextContent(/Review notification history and the email queue before deciding whether to resend/);
    expect(screen.getByRole('button', { name: 'Send invoice' })).toBeDisabled();
    expect(screen.queryByText(/Unknown for accounts/)).not.toBeInTheDocument();
    expect(internal.sendInvoiceEmail).toHaveBeenCalledTimes(1);
    expect(ids).toHaveBeenCalledTimes(1);
    fireEvent.click(within(screen.getByRole('dialog')).getAllByRole('button', { name: 'Close' })[0]);
    fireEvent.click(screen.getByRole('button', { name: 'Send by email' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/before deciding whether to resend/);
    expect(ids).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Review notifications' }));
    expect(await screen.findByRole('heading', { name: 'Notification review' })).toBeInTheDocument();
    expect(internal.sendInvoiceEmail).toHaveBeenCalledTimes(1);
  });

  it('uses a new attempt only after a definitively failed send', async () => {
    vi.mocked(internal.sendInvoiceEmail)
      .mockResolvedValueOnce(outcome('Failed') as never)
      .mockResolvedValueOnce(outcome('Queued') as never);
    draw();
    await sendFirst();
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not be queued/);
    const firstId = vi.mocked(internal.sendInvoiceEmail).mock.calls[0][0].request_id;
    fireEvent.click(screen.getByRole('button', { name: 'Send invoice' }));
    await waitFor(() => expect(internal.sendInvoiceEmail).toHaveBeenCalledTimes(2));
    expect(vi.mocked(internal.sendInvoiceEmail).mock.calls[1][0].request_id).not.toBe(firstId);
    expect(await screen.findByText(/Queued for accounts@example.test/)).toBeInTheDocument();
  });

  it('keeps an interrupted response uncertain across close and reopen without creating a new ID', async () => {
    const ids = vi.spyOn(crypto, 'randomUUID');
    vi.mocked(internal.sendInvoiceEmail).mockRejectedValueOnce(new Error('Response interrupted'));
    draw();
    await sendFirst();
    expect(await screen.findByRole('alert')).toHaveTextContent(/Review notification history and the email queue before deciding whether to resend/);
    fireEvent.click(within(screen.getByRole('dialog')).getAllByRole('button', { name: 'Close' })[0]);
    fireEvent.click(screen.getByRole('button', { name: 'Send by email' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/before deciding whether to resend/);
    expect(screen.getByRole('button', { name: 'Review email' })).toBeDisabled();
    expect(ids).toHaveBeenCalledTimes(1);
    expect(internal.sendInvoiceEmail).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(vi.mocked(internal.getInvoiceEmailRecipients).mock.calls.length).toBeGreaterThan(1));
  });
});

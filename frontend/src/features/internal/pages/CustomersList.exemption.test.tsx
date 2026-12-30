import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import * as internal from '@/lib/api/internal';
import CustomersList from './CustomersList';
vi.mock('@/lib/api/internal', async (original) => ({ ...await original<typeof import('@/lib/api/internal')>(), listContracts: vi.fn(), getCustomerOptions: vi.fn() }));
afterEach(cleanup);
it('excludes free-of-charge customers from missing-rate indicators while retaining active contracts', async () => {
  vi.mocked(internal.listContracts).mockResolvedValue([
    { customer: 'Exempt company', msp_free_of_charge: 1, contract: 'CONTRACT-1', contract_status: 'Active', services_used: 3, services_priced: 0, active_services: 3, billable_assignments: 0 },
    { customer: 'Chargeable company', msp_free_of_charge: 0, contract: 'CONTRACT-2', contract_status: 'Active', services_used: 2, services_priced: 1, active_services: 2, billable_assignments: 2 },
  ] as never);
  vi.mocked(internal.getCustomerOptions).mockResolvedValue({} as never);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><CustomersList /></MemoryRouter></QueryClientProvider>);
  const exempt = (await screen.findByText('Exempt company')).closest('tr')!;
  expect(within(exempt).getByText('CONTRACT-1')).toBeInTheDocument();
  expect(within(exempt).getByText('Exempt')).toBeInTheDocument();
  expect(within(exempt).getByText('BILLING EXEMPT')).toBeInTheDocument();
  const label = screen.getByText('Missing rates');
  expect(label.parentElement).toHaveTextContent('1');
  fireEvent.click(screen.getByRole('button', { name: 'Filters' }));
  fireEvent.click(screen.getByRole('button', { name: /Pricing Any pricing state/ }));
  fireEvent.click(screen.getByRole('option', { name: /Rates missing/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
  expect(screen.queryByText('Exempt company')).not.toBeInTheDocument();
  expect(screen.getByText('Chargeable company')).toBeInTheDocument();
});

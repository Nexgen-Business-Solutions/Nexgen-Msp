import { afterEach, expect, it, vi } from 'vitest';
import { act, cleanup, renderHook } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createCustomer } from '@/lib/api/internal';
import { useCreateCustomer } from './useCustomerDetails';
import { contractKeys } from './useContracts';

vi.mock('@/lib/api/internal', async (original) => ({ ...await original<typeof import('@/lib/api/internal')>(), createCustomer: vi.fn() }));
afterEach(cleanup);

it('invalidates the visible contract register immediately after customer creation', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(contractKeys.list(), [{ customer: 'Existing customer' }]);
  vi.mocked(createCustomer).mockResolvedValue({ name: 'New company' } as never);
  const { result } = renderHook(() => useCreateCustomer(), {
    wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>,
  });
  await act(async () => result.current.mutateAsync({ customer_name: 'New company' }));
  expect(client.getQueryState(contractKeys.list())?.isInvalidated).toBe(true);
});

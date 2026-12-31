import { afterEach, beforeEach, expect, it } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { usePortalFilters } from '../store/usePortalFilters';
import { usePortalListContext } from './usePortalListContext';
const EMPTY = { status: '', service: '' };
function Register() {
  const state = usePortalListContext(EMPTY);
  const location = useLocation();
  return <><input aria-label="Search users" value={state.search} onChange={(event) => state.setSearch(event.target.value)} />
    <output data-testid="context">{JSON.stringify({ search: state.search, filters: state.filters, start: state.start, pageLength: state.pageLength })}</output>
    <output data-testid="address">{location.pathname + location.search}</output>
    <button onClick={() => state.setStart(state.start + state.pageLength)}>Next page</button></>;
}
beforeEach(() => usePortalFilters.getState().setCustomer('ACME'));
afterEach(cleanup);
it('restores URL search/filter/page context and saves subsequent edits back to the URL', () => {
  render(<MemoryRouter initialEntries={['/msp/users?q=Alice&status=Active&service=VPN&start=40&rows=20&scope=ACME']}><Register /></MemoryRouter>);
  expect(screen.getByLabelText('Search users')).toHaveValue('Alice');
  expect(JSON.parse(screen.getByTestId('context').textContent!)).toEqual({ search: 'Alice', filters: { status: 'Active', service: 'VPN' }, start: 40, pageLength: 20 });
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
  expect(screen.getByTestId('address')).toHaveTextContent('start=60');
  fireEvent.change(screen.getByLabelText('Search users'), { target: { value: 'Brice' } });
  const context = JSON.parse(screen.getByTestId('context').textContent!);
  expect(context.search).toBe('Brice');
  expect(context.start).toBe(0);
  expect(screen.getByTestId('address')).toHaveTextContent('q=Brice');
});
it('clears incompatible list state immediately when the company changes', () => {
  render(<MemoryRouter initialEntries={['/msp/users?q=Alice&service=VPN&start=40&scope=ACME']}><Register /></MemoryRouter>);
  act(() => usePortalFilters.getState().setCustomer('OTHER'));
  expect(screen.getByLabelText('Search users')).toHaveValue('');
  expect(JSON.parse(screen.getByTestId('context').textContent!).filters.service).toBe('');
  expect(screen.getByTestId('address')).not.toHaveTextContent('ACME');
});

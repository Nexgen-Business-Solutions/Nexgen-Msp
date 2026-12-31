import { useState } from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AppSidebar from './AppSidebar';
vi.mock('@/shared/hooks/useSession', () => ({ useSession: () => ({ data: { roles: ['MSP Technician'] } }) }));
afterEach(cleanup);
it('moves focus into the mobile drawer, closes on Escape and restores the menu trigger', () => {
  function Harness() {
    const [open, setOpen] = useState(false);
    return <><button onClick={() => setOpen(true)}>Open menu</button><AppSidebar open={open} onClose={() => setOpen(false)} /></>;
  }
  render(<MemoryRouter><Harness /></MemoryRouter>);
  const trigger = screen.getByRole('button', { name: 'Open menu' });
  trigger.focus();
  fireEvent.click(trigger);
  expect(screen.getByRole('dialog', { name: 'Navigation' })).toContainElement(document.activeElement as HTMLElement);
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
});

import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import Modal from './Modal';
import ConfirmModal from './ConfirmModal';
import Select from './Select';
import FilterBar from './FilterBar';
import DataTable from './DataTable';
import RowActionsMenu from './RowActionsMenu';
import KpiDetailPanel from './KpiDetailPanel';
import { Eye } from 'lucide-react';

afterEach(cleanup);

function EditingDialog({ searchable = false }: { searchable?: boolean }) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState('a');
  return <><button onClick={() => setOpen(true)}>Open customer</button>
    <Modal open={open} title="Customer details" onClose={() => setOpen(false)}>
      <input aria-label="Customer name" defaultValue="Unsaved customer" />
      <Select label="Type" value={value} onChange={setValue} searchable={searchable}
        options={[{ value: 'a', label: 'Alpha' }, { value: 'b', label: 'Blocked', disabled: true }, { value: 'c', label: 'Charlie' }]} />
      <button>Save customer</button>
    </Modal></>;
}

function openEditor(searchable = false) {
  render(<EditingDialog searchable={searchable} />);
  const opener = screen.getByRole('button', { name: 'Open customer' });
  opener.focus();
  fireEvent.click(opener);
  return opener;
}

describe('dialog and picker keyboard ownership', () => {
  it('names a dialog, moves focus inside, traps Tab and restores its opener', () => {
    const opener = openEditor();
    const dialog = screen.getByRole('dialog', { name: 'Customer details' });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    const last = within(dialog).getByRole('button', { name: 'Save customer' });
    last.focus();
    fireEvent.keyDown(last, { key: 'Tab' });
    const close = within(dialog).getByRole('button', { name: 'Close' });
    expect(close).toHaveFocus();
    fireEvent.keyDown(close, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it('excludes disabled, hidden and negative-tabindex controls from both focus boundaries', () => {
    render(<Modal open title="Focus boundaries" onClose={vi.fn()}>
      <input aria-label="Customer name" />
      <button>Save customer</button>
      <button disabled tabIndex={0}>Disabled action</button>
      <button tabIndex={-1}>Programmatic focus only</button>
      <div hidden><button>Hidden action</button></div>
      <div aria-hidden="true"><button>Hidden from assistive technology</button></div>
    </Modal>);
    const dialog = screen.getByRole('dialog', { name: 'Focus boundaries' });
    const close = within(dialog).getByRole('button', { name: 'Close' });
    const last = within(dialog).getByRole('button', { name: 'Save customer' });
    last.focus();
    fireEvent.keyDown(last, { key: 'Tab' });
    expect(close).toHaveFocus();
    fireEvent.keyDown(close, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();
  });

  for (const searchable of [false, true]) {
    it(`dismisses only the ${searchable ? 'searchable' : 'short'} picker on the first Escape`, () => {
      openEditor(searchable);
      const trigger = screen.getByRole('button', { name: /Type Alpha/ });
      trigger.focus();
      fireEvent.click(trigger);
      expect(screen.getByRole('listbox')).toBeInTheDocument();
      fireEvent.keyDown(document.activeElement ?? document, { key: 'Escape' });
      expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
      expect(screen.getByDisplayValue('Unsaved customer')).toBeInTheDocument();
      expect(trigger).toHaveFocus();
    });
  }

  it('uses arrows, Home, End and Enter while skipping disabled options', () => {
    openEditor();
    const trigger = screen.getByRole('button', { name: /Type Alpha/ });
    expect(trigger).toHaveAttribute('aria-haspopup', 'listbox');
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
    trigger.focus();
    fireEvent.keyDown(trigger, { key: 'ArrowDown' });
    expect(trigger).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('option', { name: 'Alpha' })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: 'ArrowDown' });
    expect(screen.getByRole('option', { name: 'Charlie' })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: 'Home' });
    expect(screen.getByRole('option', { name: 'Alpha' })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: 'End' });
    fireEvent.keyDown(document.activeElement!, { key: 'Enter' });
    expect(screen.getByRole('button', { name: /Type Charlie/ })).toHaveFocus();
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });

  it('focuses a confirmation and restores the opener', () => {
    function Harness() {
      const [open, setOpen] = useState(false);
      return <><button onClick={() => setOpen(true)}>Remove customer</button><ConfirmModal open={open}
        title="Remove this customer?" onCancel={() => setOpen(false)} onConfirm={vi.fn()} /></>;
    }
    render(<Harness />);
    const opener = screen.getByRole('button', { name: 'Remove customer' });
    opener.focus();
    fireEvent.click(opener);
    expect(screen.getByRole('dialog', { name: 'Remove this customer?' })).toContainElement(document.activeElement as HTMLElement);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(opener).toHaveFocus();
  });
});

it.each([
  { value: 'a', name: 'Type Alpha' },
  { value: '', name: 'Type Choose a type' },
  { value: 'a', ariaLabel: 'Device category', name: 'Device category: Alpha' },
])('names a Select as "$name" without relying on stylesheet spacing', ({ value, ariaLabel, name }) => {
  render(<Select label="Type" ariaLabel={ariaLabel} value={value} onChange={vi.fn()}
    placeholder="Choose a type" options={[{ value: 'a', label: 'Alpha' }]} />);
  expect(screen.getByRole('button', { name })).toHaveAccessibleName(name);
  expect(screen.getByText('Type')).toBeVisible();
});

it('names responsive toolbar actions and both date boundaries', () => {
  render(<FilterBar values={{}} search="" fields={[{ key: 'event', kind: 'daterange', label: 'Event date', fromKey: 'from', toKey: 'to' }]}
    onSearch={vi.fn()} onApply={vi.fn()} onClear={vi.fn()} onRefresh={vi.fn()} onColumns={vi.fn()} onExport={vi.fn()} />);
  for (const name of ['Filters', 'Refresh', 'Columns', 'Export']) {
    expect(screen.getByRole('button', { name })).toHaveAttribute('aria-label', name);
  }
  fireEvent.click(screen.getByRole('button', { name: 'Filters' }));
  expect(screen.getByLabelText('Event date from')).toHaveAttribute('type', 'date');
  expect(screen.getByLabelText('Event date to')).toHaveAttribute('type', 'date');
  fireEvent.change(screen.getByLabelText('Event date from'), { target: { value: '2026-12-01' } });
  expect(screen.getByLabelText('Event date to')).toHaveAttribute('min', '2026-12-01');
});

it('announces list loading, error and completed result counts without making the table live', () => {
  const props = { title: 'Users', columns: ['Name'], rowCount: 0, showToolbar: false };
  const { rerender } = render(<DataTable {...props} isLoading>{null}</DataTable>);
  expect(screen.getByRole('status')).toHaveTextContent('Loading');
  rerender(<DataTable {...props} error={new Error('Connection lost')}>{null}</DataTable>);
  expect(screen.getByRole('alert')).toHaveTextContent('Connection lost');
  rerender(<DataTable {...props} rowCount={2}>{null}</DataTable>);
  expect(screen.getByRole('status')).toHaveTextContent('2');
  expect(screen.getByRole('table')).not.toHaveAttribute('aria-live');
});

it('gives a portaled row action menu Escape ownership inside a dialog', () => {
  function Harness() {
    const [open, setOpen] = useState(true);
    return <Modal open={open} title="Editing service" onClose={() => setOpen(false)}><RowActionsMenu actions={[{ label: 'Inspect service', icon: Eye, onClick: vi.fn() }]} /></Modal>;
  }
  render(<Harness />);
  const trigger = screen.getByRole('button', { name: 'More options' });
  trigger.focus();
  fireEvent.click(trigger);
  expect(screen.getByRole('menu')).toBeInTheDocument();
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  expect(screen.getByRole('dialog', { name: 'Editing service' })).toBeInTheDocument();
  expect(trigger).toHaveFocus();
});

it('moves focus into a KPI detail drawer and restores it on dismissal', () => {
  function Harness() {
    const [open, setOpen] = useState(false);
    return <><button onClick={() => setOpen(true)}>View active devices</button><KpiDetailPanel open={open} title="Active devices" columns={[]} rows={[]} start={0} pageLength={20} total={0} onPrevious={vi.fn()} onNext={vi.fn()} onPageLengthChange={vi.fn()} onClose={() => setOpen(false)} /></>;
  }
  render(<Harness />);
  const trigger = screen.getByRole('button', { name: 'View active devices' });
  trigger.focus();
  fireEvent.click(trigger);
  expect(screen.getByRole('dialog', { name: 'Active devices' })).toContainElement(document.activeElement as HTMLElement);
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(trigger).toHaveFocus();
});

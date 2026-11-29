import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import DatePicker from '../DatePicker';
import DateTimePicker from '../DateTimePicker';
import Modal from '../Modal';
import { toIsoDate } from './dateUtils';

afterEach(cleanup);

/** A field that keeps its own value, the way every form does, and reports each change. */
function Harness({
  initial = '',
  onChange,
  clock = false,
  ...rest
}: {
  initial?: string;
  onChange?: (value: string) => void;
  clock?: boolean;
  min?: string;
  max?: string;
  clearable?: boolean;
}) {
  const [value, setValue] = useState(initial);
  const Field = clock ? DateTimePicker : DatePicker;

  return (
    <>
      <Field
        ariaLabel="Start date"
        value={value}
        onChange={(next) => {
          setValue(next);
          onChange?.(next);
        }}
        {...rest}
      />
      <output data-testid="value">{value}</output>
    </>
  );
}

const field = () => screen.getByRole('textbox', { name: 'Start date' });
const stored = () => screen.getByTestId('value').textContent;
const openCalendar = () => fireEvent.click(screen.getByRole('button', { name: 'Open calendar' }));
const calendar = () => screen.getByRole('dialog', { name: /Choose a date/ });
const day = (label: RegExp) => within(calendar()).getByRole('button', { name: label });

describe('DatePicker, typed into', () => {
  it('applies a whole date as soon as it is typed', () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    fireEvent.change(field(), { target: { value: '2026-11-2' } });
    expect(onChange).not.toHaveBeenCalled();

    fireEvent.change(field(), { target: { value: '2026-11-25' } });
    expect(onChange).toHaveBeenLastCalledWith('2026-11-25');
  });

  it('reads other ways of writing a date when the field is left, and shows the stored shape', () => {
    render(<Harness />);

    fireEvent.change(field(), { target: { value: '25 Nov 2026' } });
    fireEvent.blur(field());

    expect(stored()).toBe('2026-11-25');
    expect(field()).toHaveValue('2026-11-25');
  });

  it('says so when the text is not a date, and leaves no value a form could go ahead with', () => {
    render(<Harness initial="2026-01-10" />);

    fireEvent.change(field(), { target: { value: '31/02/2026' } });

    expect(screen.getByRole('alert')).toHaveTextContent('Enter a date like');
    expect(field()).toHaveAttribute('aria-invalid', 'true');
    expect(stored()).toBe('');
    // what was typed stays there to be corrected
    expect(field()).toHaveValue('31/02/2026');

    fireEvent.change(field(), { target: { value: '28/02/2026' } });
    expect(stored()).toBe('2026-02-28');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('empties the value as soon as a whole date outside the range is typed', () => {
    render(<Harness initial="2026-07-01" min="2026-06-01" />);

    fireEvent.change(field(), { target: { value: '2026-05-31' } });

    expect(screen.getByRole('alert')).toHaveTextContent('Choose 2026-06-01 or later.');
    expect(stored()).toBe('');
    expect(field()).toHaveValue('2026-05-31');
  });

  it('refuses a typed date outside the range and names the limit', () => {
    render(<Harness min="2026-06-01" />);

    fireEvent.change(field(), { target: { value: '2026-05-31' } });
    fireEvent.blur(field());

    expect(screen.getByRole('alert')).toHaveTextContent('Choose 2026-06-01 or later.');
    expect(stored()).toBe('');
  });

  it('empties the value when the text is deleted, and Escape undoes unfinished typing', () => {
    render(<Harness initial="2026-01-10" />);

    fireEvent.change(field(), { target: { value: '2026-0' } });
    fireEvent.keyDown(field(), { key: 'Escape' });
    expect(field()).toHaveValue('2026-01-10');

    fireEvent.change(field(), { target: { value: '' } });
    fireEvent.blur(field());
    expect(stored()).toBe('');
  });

  it('follows a value changed from outside', () => {
    const { rerender } = render(<DatePicker ariaLabel="Start date" value="2026-01-10" onChange={() => {}} />);
    rerender(<DatePicker ariaLabel="Start date" value="2026-03-04" onChange={() => {}} />);

    expect(field()).toHaveValue('2026-03-04');
  });
});

describe('DatePicker, picked from the calendar', () => {
  it('opens on the chosen month, picks a day and closes', () => {
    render(<Harness initial="2026-11-25" />);
    openCalendar();

    expect(within(calendar()).getByRole('grid', { name: 'November 2026' })).toBeInTheDocument();
    expect(day(/Wednesday 25 November 2026/)).toHaveAttribute('aria-pressed', 'true');

    fireEvent.click(day(/^Thursday 3 December 2026/));
    expect(stored()).toBe('2026-12-03');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('steps through months and years with the arrows', () => {
    render(<Harness initial="2026-11-25" />);
    openCalendar();

    fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
    expect(within(calendar()).getByRole('grid', { name: 'December 2026' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Next year' }));
    expect(within(calendar()).getByRole('grid', { name: 'December 2027' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Previous year' }));
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }));
    expect(within(calendar()).getByRole('grid', { name: 'November 2026' })).toBeInTheDocument();
  });

  it('jumps far through the year and month views', () => {
    render(<Harness initial="2026-11-25" />);
    openCalendar();

    fireEvent.click(screen.getByRole('button', { name: /Choose a year/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Previous years' }));
    // 2026 is on the page of 2016 to 2027; the one before runs 2004 to 2015
    expect(screen.getByText('2004 – 2015')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('option', { name: '2010' }));
    fireEvent.click(screen.getByRole('option', { name: 'March 2010' }));

    expect(within(calendar()).getByRole('grid', { name: 'March 2010' })).toBeInTheDocument();
    fireEvent.click(day(/^Monday 15 March 2010/));
    expect(stored()).toBe('2010-03-15');
  });

  it('moves through days with the keyboard and picks with Enter', () => {
    render(<Harness initial="2026-11-25" />);

    fireEvent.keyDown(field(), { key: 'ArrowDown' });
    expect(day(/Wednesday 25 November 2026/)).toHaveFocus();

    const grid = within(calendar()).getByRole('grid');
    fireEvent.keyDown(grid, { key: 'ArrowRight' });
    fireEvent.keyDown(grid, { key: 'ArrowDown' });
    expect(day(/^Thursday 3 December 2026/)).toHaveFocus();
    expect(within(calendar()).getByRole('grid', { name: 'December 2026' })).toBeInTheDocument();

    fireEvent.keyDown(grid, { key: 'PageUp', shiftKey: true });
    expect(day(/^Wednesday 3 December 2025/)).toHaveFocus();

    fireEvent.click(document.activeElement as HTMLElement);
    expect(stored()).toBe('2025-12-03');
    expect(field()).toHaveFocus();
  });

  it('offers Today and Clear', () => {
    render(<Harness initial="2020-01-01" />);

    openCalendar();
    fireEvent.click(screen.getByRole('button', { name: 'Today' }));
    expect(stored()).toBe(toIsoDate(new Date()));

    openCalendar();
    fireEvent.click(within(calendar()).getByRole('button', { name: 'Clear' }));
    expect(stored()).toBe('');
    expect(field()).toHaveValue('');
  });

  it('will not pick a day outside the range', () => {
    render(<Harness initial="2026-11-25" min="2026-11-10" max="2026-11-28" />);
    openCalendar();

    const early = day(/^Monday 9 November 2026/);
    expect(early).toHaveAttribute('aria-disabled', 'true');
    fireEvent.click(early);
    expect(stored()).toBe('2026-11-25');

    expect(screen.getByRole('button', { name: 'Previous month' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Next month' })).toBeDisabled();
  });

  it('offers no Clear when the field must keep a value', () => {
    render(<Harness initial="2026-11-25" clearable={false} />);
    openCalendar();

    expect(within(calendar()).queryByRole('button', { name: 'Clear' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Clear date' })).not.toBeInTheDocument();
  });

  it('closes on Escape without closing the dialog it sits in', () => {
    const onClose = vi.fn();
    render(
      <Modal open title="Dates" onClose={onClose}>
        <Harness initial="2026-11-25" />
      </Modal>
    );

    openCalendar();
    fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Escape' });

    expect(screen.queryByRole('dialog', { name: /Choose a date/ })).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('closes when the page is pressed outside it', () => {
    render(
      <>
        <Harness initial="2026-11-25" />
        <button type="button">Elsewhere</button>
      </>
    );
    openCalendar();

    fireEvent.mouseDown(screen.getByRole('button', { name: 'Elsewhere' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('DatePicker on a phone', () => {
  it('opens as a sheet with its own typing box, and locks the page behind it', () => {
    const matchMedia = vi.fn().mockReturnValue({
      matches: true,
      addEventListener: () => {},
      removeEventListener: () => {},
    });
    vi.stubGlobal('matchMedia', matchMedia);

    try {
      render(<Harness initial="2026-11-25" />);
      expect(field()).toHaveAttribute('readonly');

      fireEvent.click(field());
      const sheet = screen.getByRole('dialog', { name: 'Choose a date' });
      expect(sheet).toHaveAttribute('aria-modal', 'true');
      expect(document.body.style.overflow).toBe('hidden');
      expect(day(/Wednesday 25 November 2026/)).toHaveFocus();

      const typed = within(sheet).getByLabelText('Type it instead');
      fireEvent.change(typed, { target: { value: '01/12/2026' } });
      fireEvent.keyDown(typed, { key: 'Enter' });

      expect(stored()).toBe('2026-12-01');
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(document.body.style.overflow).toBe('');
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe('DateTimePicker', () => {
  it('stores a typed date and time the way the server keeps it, and shows it without seconds', () => {
    render(<Harness clock />);

    fireEvent.change(field(), { target: { value: '2026-11-25 14:30' } });
    expect(stored()).toBe('2026-11-25 14:30:00');

    fireEvent.change(field(), { target: { value: '26/11/2026 9:05 am' } });
    fireEvent.blur(field());
    expect(stored()).toBe('2026-11-26 09:05:00');
    expect(field()).toHaveValue('2026-11-26 09:05');
  });

  it('keeps the time when another day is picked, and stays open for the time', () => {
    render(<Harness clock initial="2026-11-25 14:30:00" />);
    openCalendar();

    fireEvent.click(day(/^Friday 27 November 2026/));
    expect(stored()).toBe('2026-11-27 14:30:00');
    expect(screen.getByRole('dialog', { name: 'Choose a date and time' })).toBeInTheDocument();
  });

  it('gives a first day the default time, then sets hours and minutes', () => {
    render(<Harness clock />);
    openCalendar();

    fireEvent.click(screen.getByRole('button', { name: 'Choose a month, ' + new Date().toLocaleString('en-GB', { month: 'long' }) + ' shown' }));
    fireEvent.click(screen.getByRole('button', { name: 'Previous year' }));
    const year = new Date().getFullYear() - 1;
    fireEvent.click(screen.getByRole('option', { name: `June ${year}` }));
    fireEvent.click(day(new RegExp(` 10 June ${year}$`)));
    expect(stored()).toBe(`${year}-06-10 09:00:00`);

    const hours = screen.getByRole('textbox', { name: 'Hours' });
    fireEvent.change(hours, { target: { value: '17' } });
    expect(stored()).toBe(`${year}-06-10 17:00:00`);

    const minutes = screen.getByRole('textbox', { name: 'Minutes' });
    fireEvent.keyDown(minutes, { key: 'ArrowUp' });
    fireEvent.keyDown(minutes, { key: 'ArrowUp' });
    expect(stored()).toBe(`${year}-06-10 17:10:00`);

    fireEvent.keyDown(hours, { key: 'ArrowDown' });
    expect(stored()).toBe(`${year}-06-10 16:10:00`);

    fireEvent.click(screen.getByRole('button', { name: 'Done' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('fills both with Now', () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(2026, 10, 25, 15, 42, 30));

    try {
      render(<Harness clock />);
      openCalendar();
      act(() => {
        fireEvent.click(screen.getByRole('button', { name: 'Now' }));
      });
      expect(stored()).toBe('2026-11-25 15:42:00');
    } finally {
      vi.useRealTimers();
    }
  });

  it('pulls a time before the earliest allowed up to it', () => {
    render(<Harness clock initial="2026-11-25 10:00:00" min="2026-11-25 09:30:00" />);
    openCalendar();

    fireEvent.change(screen.getByRole('textbox', { name: 'Hours' }), { target: { value: '08' } });
    expect(stored()).toBe('2026-11-25 09:30:00');
  });
});

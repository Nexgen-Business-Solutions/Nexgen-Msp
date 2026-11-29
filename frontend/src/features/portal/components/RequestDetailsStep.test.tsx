import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { addDays, format } from 'date-fns';
import RequestDetailsStep from './RequestDetailsStep';
import type { useRequestBuilder } from '../hooks/useRequestBuilder';

type Builder = ReturnType<typeof useRequestBuilder>;

const builder = (requestedDate = '') =>
  ({
    requestedDate,
    setRequestedDate: vi.fn(),
    priority: 'Medium',
    setPriority: vi.fn(),
    details: '',
    setDetails: vi.fn(),
  }) as unknown as Builder;

describe('RequestDetailsStep', () => {
  afterEach(cleanup);

  it('does not take a requested date before today', () => {
    const shown = builder();
    render(<RequestDetailsStep builder={shown} />);
    const field = screen.getByLabelText('Requested date') as HTMLInputElement;
    const today = format(new Date(), 'yyyy-MM-dd');

    fireEvent.change(field, { target: { value: format(addDays(new Date(), -1), 'yyyy-MM-dd') } });
    fireEvent.blur(field);
    expect(shown.setRequestedDate).not.toHaveBeenCalled();
    expect(screen.getByText(`Choose ${today} or later.`)).toBeInTheDocument();

    fireEvent.change(field, { target: { value: today } });
    expect(shown.setRequestedDate).toHaveBeenCalledWith(today);
  });

  it('keeps the date a draft was saved with', () => {
    render(<RequestDetailsStep builder={builder('2027-02-01')} />);

    expect((screen.getByLabelText('Requested date') as HTMLInputElement).value).toBe('2027-02-01');
  });
});

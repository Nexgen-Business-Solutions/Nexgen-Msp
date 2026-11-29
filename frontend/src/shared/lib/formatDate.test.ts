import { describe, expect, it } from 'vitest';
import { formatDate, formatDateTime } from './formatDate';

describe('dates as people read them', () => {
  const day = (iso: string) =>
    new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }).format(
      new Date(`${iso}T12:00:00`)
    );

  it('shows a stored day with short day and month names, in the reader language', () => {
    expect(formatDate('2026-06-17')).toBe(day('2026-06-17'));
    expect(formatDate('2026-06-17')).toMatch(/Wed/);
    expect(formatDate('2026-06-17')).toMatch(/Jun/);
    expect(formatDate('2026-06-17')).not.toMatch(/Wednesday|June/);
  });

  it('reads the date part of a datetime as the same local day', () => {
    expect(formatDate('2026-06-17 23:59:59')).toBe(day('2026-06-17'));
  });

  it('says the fallback for nothing, and shows what it cannot read as it is', () => {
    expect(formatDate(null)).toBe('N/A');
    expect(formatDate('', 'Never')).toBe('Never');
    expect(formatDate('soon')).toBe('soon');
  });

  it('adds the time when asked', () => {
    expect(formatDateTime('2026-06-17 14:30:00')).toMatch(/^.+, (14:30|0?2:30\s?PM)$/i);
  });
});

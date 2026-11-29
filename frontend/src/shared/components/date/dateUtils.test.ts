import { describe, expect, it } from 'vitest';
import {
  boundsOf,
  fromDateTime,
  fromIsoDate,
  looksComplete,
  parseTypedDate,
  parseTypedDateTime,
  parseTypedTime,
  toDateTime,
  toIsoDate,
} from './dateUtils';

const TODAY = new Date(2026, 10, 25, 15, 42); // 25 November 2026, 15:42
const iso = (date: Date | null) => (date ? toIsoDate(date) : null);

describe('reading a typed date', () => {
  it.each([
    ['2026-11-25', '2026-11-25'],
    ['2026/1/5', '2026-01-05'],
    ['25/11/2026', '2026-11-25'],
    ['5-1-2026', '2026-01-05'],
    ['25.11.2026', '2026-11-25'],
    ['20261125', '2026-11-25'],
    ['25112026', '2026-11-25'],
    ['25 Nov 2026', '2026-11-25'],
    ['25 november 2026', '2026-11-25'],
    ['1er févr. 2026', '2026-02-01'],
    ['15 août 2026', '2026-08-15'],
    ['Nov 25, 2026', '2026-11-25'],
    ['today', '2026-11-25'],
    ['Tomorrow', '2026-11-26'],
    ['yesterday', '2026-11-24'],
    ['+7', '2026-12-02'],
    ['-30', '2026-10-26'],
  ])('reads %s as %s', (typed, expected) => {
    expect(iso(parseTypedDate(typed, TODAY))).toBe(expected);
  });

  it.each(['', '2026-02-30', '31/04/2026', '2026-13-01', '0999-01-01', 'next week', '25 Smarch 2026', '12/2026'])(
    'refuses %s',
    (typed) => {
      expect(parseTypedDate(typed, TODAY)).toBeNull();
    }
  );

  it('knows a leap day from a day that does not exist', () => {
    expect(iso(parseTypedDate('29/02/2028', TODAY))).toBe('2028-02-29');
    expect(parseTypedDate('29/02/2027', TODAY)).toBeNull();
  });
});

describe('reading a typed time', () => {
  it.each([
    ['14:30', 14, 30],
    ['14h30', 14, 30],
    ['1430', 14, 30],
    ['930', 9, 30],
    ['9', 9, 0],
    ['2:30 pm', 14, 30],
    ['2pm', 14, 0],
    ['12 am', 0, 0],
    ['12pm', 12, 0],
  ])('reads %s', (typed, hours, minutes) => {
    expect(parseTypedTime(typed)).toEqual({ hours, minutes });
  });

  it.each(['24:00', '12:60', '13pm', 'noonish'])('refuses %s', (typed) => {
    expect(parseTypedTime(typed)).toBeNull();
  });
});

describe('reading a typed date and time', () => {
  const nine = { hours: 9, minutes: 0 };
  const stored = (typed: string) => {
    const parsed = parseTypedDateTime(typed, nine, TODAY);
    return parsed ? toDateTime(parsed) : null;
  };

  it('reads a date and a time together', () => {
    expect(stored('2026-11-25 14:30')).toBe('2026-11-25 14:30:00');
    expect(stored('2026-11-25T08:05')).toBe('2026-11-25 08:05:00');
    expect(stored('25/11/2026 2:30 pm')).toBe('2026-11-25 14:30:00');
    expect(stored('25 Nov 2026, 17h15')).toBe('2026-11-25 17:15:00');
  });

  it('gives a bare date the fallback time, and reads now as now', () => {
    expect(stored('25/12/2026')).toBe('2026-12-25 09:00:00');
    expect(stored('now')).toBe('2026-11-25 15:42:00');
  });

  it('refuses a time that does not exist', () => {
    expect(stored('2026-11-25 25:00')).toBeNull();
  });
});

describe('stored values', () => {
  it('reads stored dates and datetimes, and refuses what is not one', () => {
    expect(iso(fromIsoDate('2026-11-25'))).toBe('2026-11-25');
    expect(fromIsoDate('2026-02-31')).toBeNull();
    expect(fromIsoDate('')).toBeNull();
    expect(toDateTime(fromDateTime('2026-11-25 14:30:12')!)).toBe('2026-11-25 14:30:12');
    expect(toDateTime(fromDateTime('2026-11-25T14:30')!)).toBe('2026-11-25 14:30:00');
    expect(toDateTime(fromDateTime('2026-11-25')!)).toBe('2026-11-25 00:00:00');
  });

  it('takes a bare date as the latest choice to mean the whole of that day', () => {
    const { max } = boundsOf(undefined, '2026-11-25');
    expect(toDateTime(max!)).toBe('2026-11-25 23:59:59');
  });

  it('applies typing only once it is a whole date', () => {
    expect(looksComplete('2026-11-2', false)).toBe(false);
    expect(looksComplete('2026-11-25', false)).toBe(true);
    expect(looksComplete('25/11/2026', false)).toBe(true);
    expect(looksComplete('2026-11-25 14:3', true)).toBe(false);
    expect(looksComplete('2026-11-25 14:30', true)).toBe(true);
  });
});

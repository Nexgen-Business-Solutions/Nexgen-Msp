import { describe, expect, it } from 'vitest';
import { day, moment, money } from './format';
import { formatDate, formatDateTime } from '@/shared/lib/formatDate';

describe('how Billing writes an amount', () => {
  it('prints a charge as it stands', () => {
    expect(money(100, 'USD')).toBe('100.00 USD');
  });

  it('prints the direction it was given, so a credit reads as a deduction', () => {
    expect(money(-23.48, 'USD')).toBe('−23.48 USD');
  });

  it('adds no sign of its own, so a credit never gets two', () => {
    expect(money(-23.48, 'USD').match(/−/g)).toHaveLength(1);
  });

  it('says nothing about an amount it was not given', () => {
    expect(money(null)).toBe('—');
    expect(money(undefined)).toBe('—');
  });

  it('writes zero without a sign', () => {
    expect(money(0, 'XAF')).toBe('0.00 XAF');
  });
});

describe('how Billing writes a date', () => {
  it('writes a day the way the shared formatter does, and a dash for nothing', () => {
    expect(day('2026-09-30')).toBe(formatDate('2026-09-30'));
    expect(day(null)).toBe('—');
  });

  it('keeps the time of a moment, and leaves a bare day a day', () => {
    expect(moment('2026-10-01 09:00:00')).toBe(formatDateTime('2026-10-01 09:00:00'));
    expect(moment('2026-10-01')).toBe(formatDate('2026-10-01'));
  });
});

import { expect, it } from 'vitest';
import { safeListReturn } from './useListReturn';
it('retains a local matching register and rejects external or unrelated destinations', () => {
  const from = '/msp/users?customer=ACME&q=Alice&start=40';
  expect(safeListReturn(`returnTo=${encodeURIComponent(from)}`, '/msp/users')).toBe(from);
  for (const unsafe of ['https://example.test/msp/users', '//example.test/msp/users', 'javascript:alert(1)', '/msp/devices?q=Alice']) {
    expect(safeListReturn(`returnTo=${encodeURIComponent(unsafe)}`, '/msp/users')).toBe('/msp/users');
  }
});

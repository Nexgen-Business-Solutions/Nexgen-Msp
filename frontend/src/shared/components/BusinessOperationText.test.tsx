import { afterEach, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import BusinessOperationText from './BusinessOperationText';
afterEach(cleanup);
it('protects the service identity while leaving the operation verb translatable', () => {
  const { container } = render(<BusinessOperationText code="service.add" label="Add Additional IPs" />);
  expect(screen.getByText('Additional IPs')).toHaveAttribute('translate', 'no');
  expect(container.firstChild?.textContent).toBe('Add');
  expect(container).not.toHaveAttribute('translate');
});
it('keeps plain device operation labels translatable', () => {
  const { container } = render(<BusinessOperationText code="device.transfer" label="Change holder" />);
  expect(container).toHaveTextContent('Change holder');
  expect(container.querySelector('[translate="no"]')).toBeNull();
});

import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import RequestClosureSummary from './RequestClosureSummary';

afterEach(cleanup);

describe('partially fulfilled request closure', () => {
  it('keeps performed work distinct from unfinished work and its owner', () => {
    render(<RequestClosureSummary summary={{
      performed_work: [{ name: 'DONE', label: 'Install service', status: 'Completed' }],
      prepared_entities: [],
      remaining_work: [{ name: 'WAIT', label: 'Suspend service', status: 'Blocked' }],
      remaining_work_disposition: 'Contact the vendor before retrying.',
      follow_up_owner_name: 'Example Technician',
      rolled_back: false,
      legacy: false,
    }} />);
    expect(screen.getByRole('heading', { name: 'Closed with work already performed' })).toBeInTheDocument();
    expect(screen.getByText(/did not undo completed changes/)).toBeInTheDocument();
    expect(screen.getByText('Suspend service')).toBeInTheDocument();
    expect(screen.getByText('Example Technician')).toBeInTheDocument();
    expect(screen.getByText(/Contact the vendor before retrying/)).toBeInTheDocument();
  });

  it('calls out a missing historical follow-up without inventing an owner', () => {
    render(<RequestClosureSummary summary={{
      performed_work: [], prepared_entities: [{ name: 'DEVICE', label: 'Laptop', status: 'Resolved' }],
      remaining_work: [], rolled_back: false, legacy: true,
    }} />);
    expect(screen.getByText(/follow-up disposition was not recorded/)).toBeInTheDocument();
    expect(screen.queryByText('Follow-up owner:')).not.toBeInTheDocument();
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import type { AccountAbilities, AccountAccess } from '@/lib/api/internal';
import AccessReferencesPanel from './AccessReferencesPanel';

vi.mock('@/lib/api/internal', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/internal')>();
  return { ...actual, resolveAccountAccess: vi.fn(), getTeamOptions: vi.fn() };
});

const access = (overrides: Partial<AccountAccess> = {}): AccountAccess => ({
  status: 'HEALTHY',
  message: null,
  customer_roles: ['MSP Customer Manager'],
  internal_roles: [],
  contact_customers: ['ACME'],
  permission_customers: ['ACME'],
  added_contact_links: [],
  added_permissions: [],
  removed_permissions: [],
  ...overrides,
});

const abilities = (overrides: Partial<AccountAbilities> = {}): AccountAbilities => ({
  role: 'MSP Customer Manager',
  role_label: 'Customer Manager',
  family: 'customer',
  scope: 'ACME',
  groups: [
    {
      title: 'Reach',
      items: [
        { label: 'Read across every customer', allowed: false, detail: null },
        {
          label: "Read this company's people, machines, services and requests",
          allowed: true,
          detail: null,
        },
      ],
    },
    {
      title: 'Requests',
      items: [
        {
          label: 'Raise requests from the portal',
          allowed: true,
          detail: 'Named on the authority matrix',
        },
        {
          label: "Approve this company's requests",
          allowed: true,
          detail: 'For the Finance Department only',
        },
      ],
    },
  ],
  ...overrides,
});

const show = (state: AccountAccess, rights: AccountAbilities = abilities()) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AccessReferencesPanel email="someone@acme.test" access={state} abilities={rights} />
    </QueryClientProvider>
  );

const expand = () => fireEvent.click(screen.getByRole('button', { name: 'Show access and rights' }));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(internal.resolveAccountAccess).mockResolvedValue({} as never);
  vi.mocked(internal.getTeamOptions).mockResolvedValue({
    internal_roles: [],
    customer_roles: [],
    customers: ['ACME', 'BETA', 'GAMMA'],
  } as never);
});

afterEach(cleanup);

describe('the access references of an account', () => {
  it('says so when both references agree', () => {
    show(access());

    expect(screen.getByText('Access and rights')).toBeInTheDocument();
    expect(screen.queryByText('Needs review')).not.toBeInTheDocument();
    expect(screen.queryByText('Customer access needs review')).not.toBeInTheDocument();
  });

  it('says so when a missing reference was written back', () => {
    show(access({ status: 'REPAIRED_CONTACT_LINK', added_contact_links: ['ACME'] }));

    expect(screen.getByText('References repaired')).toBeInTheDocument();
  });

  it('asks for a decision when the two disagree, and never picks one itself', async () => {
    show(
      access({
        status: 'CUSTOMER_REFERENCE_CONFLICT',
        message: 'Customer access references disagree. Review the Contact links and User Permissions before continuing.',
        contact_customers: ['ACME'],
        permission_customers: ['ACME', 'BETA'],
      })
    );

    expect(screen.getByText('Needs review')).toBeInTheDocument();
    expect(screen.getByText('Customer access needs review')).toBeInTheDocument();
    expect(
      screen.getByText(
        'Customer membership requires a matching Contact link and User Permission. Review any difference before granting access.'
      )
    ).toBeInTheDocument();
    expect(internal.resolveAccountAccess).not.toHaveBeenCalled();

    expand();
    expect(screen.getByText('ACME, BETA')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Use the Contact link' }));
    expect(screen.getByText('Reconcile Customer access?')).toBeInTheDocument();
    expect(
      screen.getByText(
        'Both membership references will match the selected companies. An empty selection revokes all customer access.'
      )
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Apply access references' }));

    await waitFor(() =>
      expect(vi.mocked(internal.resolveAccountAccess).mock.calls[0][0]).toEqual({
        email: 'someone@acme.test',
        source: 'contact',
      })
    );
  });

  it('explains staff precedence for an account that also represents a customer', () => {
    show(
      access({
        status: 'STAFF_WITH_CUSTOMER_ROLE',
        internal_roles: ['MSP Technician'],
        message: 'The MSP staff role grants access across customers.',
      })
    );

    expect(screen.queryByText('Needs review')).not.toBeInTheDocument();
    expect(
      screen.getByText(
        'The MSP staff role grants access across customers. Customer membership controls which companies this account represents.'
      )
    ).toBeInTheDocument();

    expand();
    expect(screen.getByRole('button', { name: 'Choose companies' })).toBeInTheDocument();
  });
});

describe('what the account may do', () => {
  it('stays folded away until it is asked for', () => {
    show(access());

    expect(screen.queryByText('Reach')).not.toBeInTheDocument();
    expect(screen.queryByText('Companies this account acts for')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Show access and rights' })).toHaveAttribute(
      'aria-expanded',
      'false'
    );
  });

  it('summarises the role and how many rights it holds without being opened', () => {
    show(access());

    expect(screen.getByText(/Customer Manager · acts for ACME · 3 of 4 rights/)).toBeInTheDocument();
  });

  it('lists every right once opened, kept apart and refused ones shown as refused', () => {
    show(access());
    expand();

    expect(screen.getByText('What a Customer Manager can do here')).toBeInTheDocument();
    expect(screen.getByText('Reach')).toBeInTheDocument();
    expect(screen.getByText('Requests')).toBeInTheDocument();
    expect(screen.getByText('For the Finance Department only')).toBeInTheDocument();

    const refused = screen.getByText('Read across every customer');
    expect(refused).toBeInTheDocument();
    expect(refused.className).toContain('text-slate-400');
    expect(screen.getByText('Raise requests from the portal').className).toContain('text-slate-800');
  });

  it('folds back when the heading is clicked again', () => {
    show(access());
    expand();

    fireEvent.click(screen.getByRole('button', { name: 'Hide access and rights' }));
    expect(screen.queryByText('Reach')).not.toBeInTheDocument();
  });

  it('allows a staff account to review its independent customer memberships', () => {
    show(
      access({ status: 'NOT_CUSTOMER_ACCOUNT', customer_roles: [], internal_roles: ['MSP Technician'] }),
      abilities({
        role: 'MSP Technician',
        role_label: 'Technician',
        family: 'internal',
        scope: 'Every customer we serve',
        groups: [
          {
            title: 'Requests',
            items: [{ label: 'Carry requests out', allowed: true, detail: null }],
          },
        ],
      })
    );

    expect(screen.getByText('Access and rights')).toBeInTheDocument();

    expand();
    expect(screen.getByText('What a Technician can do here')).toBeInTheDocument();
    expect(screen.getByText('Carry requests out')).toBeInTheDocument();
    expect(screen.getByText('Contact link')).toBeInTheDocument();
    expect(screen.getByText('User Permission')).toBeInTheDocument();
  });

  it('names the role with the article its own name asks for', () => {
    show(access(), abilities({ role: 'MSP System Admin', role_label: 'Administrator' }));
    expand();

    expect(screen.getByText('What an Administrator can do here')).toBeInTheDocument();
  });

  it('still names the panel for an account carrying no role at all', () => {
    show(access(), abilities({ role: null, role_label: null, family: null }));

    expect(screen.getByText(/No role · acts for ACME · 3 of 4 rights/)).toBeInTheDocument();
    expand();
    expect(screen.getByText('What this account can do here')).toBeInTheDocument();
  });
});

describe('reviewing customer memberships', () => {
  it('can select several companies and reviews both original references before saving', async () => {
    show(access({ status: 'CUSTOMER_REFERENCE_CONFLICT', contact_customers: ['ACME'], permission_customers: ['BETA'] }));
    expand();
    fireEvent.click(screen.getByRole('button', { name: 'Choose companies' }));
    const acme = await screen.findByRole('checkbox', { name: 'ACME' });
    expect(acme).not.toBeChecked();
    fireEvent.click(acme);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'BETA' }));
    expect(screen.getByText('Contact links before')).toBeInTheDocument();
    expect(screen.getByText('User Permissions before')).toBeInTheDocument();
    expect(screen.getByText('Both references after')).toBeInTheDocument();
    expect(screen.getByText('ACME, BETA')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Apply access references' }));
    await waitFor(() => expect(vi.mocked(internal.resolveAccountAccess).mock.calls[0][0]).toEqual({
      email: 'someone@acme.test', customers: ['ACME', 'BETA'],
    }));
  });

  it('revokes all memberships only after review, including on a healthy account', async () => {
    show(access());
    expand();
    fireEvent.click(screen.getByRole('button', { name: 'Revoke all customer membership' }));
    expect(internal.resolveAccountAccess).not.toHaveBeenCalled();
    expect(screen.getByText('None')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Apply access references' }));
    await waitFor(() => expect(vi.mocked(internal.resolveAccountAccess).mock.calls[0][0]).toEqual({
      email: 'someone@acme.test', customers: [],
    }));
  });

  it('explains that changing a mixed account membership preserves global staff reach', () => {
    show(access({ status: 'STAFF_WITH_CUSTOMER_ROLE', internal_roles: ['MSP Technician'] }));
    expand();
    fireEvent.click(screen.getByRole('button', { name: 'Revoke all customer membership' }));
    expect(screen.getByText('Review the customer memberships below. The staff role continues to grant access across customers.')).toBeInTheDocument();
  });
});

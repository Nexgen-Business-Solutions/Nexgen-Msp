import React, { useMemo, useState } from 'react';
import { Check, ChevronDown, Minus, ShieldCheck, Wrench } from 'lucide-react';
import ConfirmModal from '@/shared/components/ConfirmModal';
import SectionIcon from '@/shared/components/SectionIcon';
import FieldLabel from '@/shared/components/FieldLabel';
import type { AccountAbilities, AccountAccess } from '@/lib/api/internal';
import { useResolveAccountAccess, useTeamOptions } from '../hooks/useTeam';

type Props = { email: string; access: AccountAccess; abilities: AccountAbilities };

const NEEDS_REVIEW = ['MISSING_CUSTOMER_REFERENCE', 'CUSTOMER_REFERENCE_CONFLICT', 'ROLE_FAMILY_CONFLICT'];

const list = (customers: string[]) => (customers.length ? customers.join(', ') : 'None');

const article = (role: string) => ('AEIOU'.includes(role[0]?.toUpperCase() ?? '') ? 'an' : 'a');

/** One thing the account may or may not do, read off the rules rather than its role name. */
const Ability: React.FC<{ label: string; allowed: boolean; detail?: string | null }> = ({
  label,
  allowed,
  detail,
}) => (
  <li className="flex items-start gap-2.5 py-1.5">
    {allowed ? (
      <Check size={15} className="mt-0.5 shrink-0 text-blue-600" />
    ) : (
      <Minus size={15} className="mt-0.5 shrink-0 text-slate-300" />
    )}
    <span className="min-w-0">
      <span className={`block text-sm ${allowed ? 'font-medium text-slate-800' : 'text-slate-400'}`}>
        {label}
      </span>
      {detail && <span className="mt-0.5 block text-xs text-slate-500">{detail}</span>}
    </span>
  </li>
);

/**
 * What this account can do, and whether the Customer it answers for is recorded consistently.
 *
 * Folded away by default: the heading already says whether anything needs attention, and the
 * rights below are there for the question "what does this role actually reach?" — answered by
 * asking the rules about this very account, so nothing is promised that the code would refuse.
 */
const AccessReferencesPanel: React.FC<Props> = ({ email, access, abilities }) => {
  const resolve = useResolveAccountAccess(email);
  const options = useTeamOptions();
  const [open, setOpen] = useState(false);
  const [choice, setChoice] = useState<'contact' | 'permission' | 'manual' | 'revoke' | null>(null);
  const [manual, setManual] = useState<string[]>([]);
  const [search, setSearch] = useState('');

  const references = access.customer_roles.length > 0 || access.internal_roles.length > 0;
  const review = references && NEEDS_REVIEW.includes(access.status);
  const repaired = access.status.startsWith('REPAIRED_');
  const items = abilities.groups.flatMap((group) => group.items);
  const granted = items.filter((item) => item.allowed).length;
  const wanted =
    choice === 'contact'
      ? access.contact_customers
      : choice === 'permission'
        ? access.permission_customers
        : choice === 'manual' ? manual : [];

  // a company recorded on this account stays selectable even when the catalogue no longer offers it
  const companies = useMemo(
    () =>
      [
        ...new Set([
          ...(options.data?.customers ?? []),
          ...access.contact_customers,
          ...access.permission_customers,
        ]),
      ].sort(),
    [options.data, access.contact_customers, access.permission_customers]
  );

  const apply = async () => {
    await resolve.mutateAsync(
      choice === 'manual' || choice === 'revoke'
        ? { email, customers: wanted }
        : { email, source: choice === 'contact' ? 'contact' : 'permission' }
    );
    setChoice(null);
  };

  return (
    <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <button
        type="button"
        onClick={() => setOpen((current) => !current)}
        aria-expanded={open}
        aria-label={open ? 'Hide access and rights' : 'Show access and rights'}
        className="flex w-full items-start gap-3 px-5 py-4 text-left transition-colors hover:bg-slate-50"
      >
        <SectionIcon icon={ShieldCheck} />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-base font-semibold text-slate-900">Access and rights</span>
            {review && (
              <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-700">
                Needs review
              </span>
            )}
            {repaired && (
              <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                References repaired
              </span>
            )}
          </span>
          <span className="mt-0.5 block truncate text-xs text-slate-500">
            {abilities.role_label ?? 'No role'} · acts for {abilities.scope} · {granted} of{' '}
            {items.length} rights
          </span>
        </span>
        <ChevronDown
          size={18}
          className={`shrink-0 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {access.internal_roles.length > 0 && (
        <p className="border-t border-slate-100 px-5 py-3 text-sm text-slate-700">The MSP staff role grants access across customers. Customer membership controls which companies this account represents.</p>
      )}

      {review && (
        <div className="border-t border-slate-100 bg-amber-50/60 px-5 py-3">
          <p className="text-sm font-semibold text-amber-900">Customer access needs review</p>
          <p className="mt-0.5 text-sm text-amber-900">
            Customer membership requires a matching Contact link and User Permission. Review any difference before granting access.
          </p>
          {access.message && <p className="mt-2 text-sm text-amber-900">{access.message}</p>}
        </div>
      )}

      {open && (
        <div className="space-y-6 border-t border-slate-100 p-5">
          <div>
            <p className="text-sm font-semibold text-slate-900">
              {abilities.role_label
                ? `What ${article(abilities.role_label)} ${abilities.role_label} can do here`
                : 'What this account can do here'}
            </p>
            <div className="mt-3 grid gap-x-10 gap-y-5 sm:grid-cols-2">
              {abilities.groups.map((group) => (
                <div key={group.title}>
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    {group.title}
                  </p>
                  <ul className="mt-1.5">
                    {group.items.map((item) => (
                      <Ability
                        key={item.label}
                        label={item.label}
                        allowed={item.allowed}
                        detail={item.detail}
                      />
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>

          {references && (
            <dl className="grid gap-4 border-t border-slate-100 pt-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Contact link
                </dt>
                <dd className="mt-0.5 text-slate-700">{list(access.contact_customers)}</dd>
              </div>
              <div>
                <dt className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  User Permission
                </dt>
                <dd className="mt-0.5 text-slate-700">{list(access.permission_customers)}</dd>
              </div>
            </dl>
          )}

          {references && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setChoice('contact')}
                disabled={access.contact_customers.length === 0}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                Use the Contact link
              </button>
              <button
                type="button"
                onClick={() => setChoice('permission')}
                disabled={access.permission_customers.length === 0}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                Use the User Permission
              </button>
              <button
                type="button"
                onClick={() => {
                  setManual(access.contact_customers.filter((name) => access.permission_customers.includes(name)));
                  setSearch('');
                  setChoice('manual');
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
              >
                <Wrench size={13} />
                Choose companies
              </button>
              <button
                type="button"
                onClick={() => setChoice('revoke')}
                disabled={access.contact_customers.length === 0 && access.permission_customers.length === 0}
                className="rounded-lg border border-red-200 px-3 py-2 text-xs font-semibold text-red-700 disabled:opacity-50"
              >
                Revoke all customer membership
              </button>
            </div>
          )}
        </div>
      )}

      {resolve.error instanceof Error && (
        <p className="mx-5 mb-5 rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-sm font-medium text-red-700">
          {resolve.error.message}
        </p>
      )}

      <ConfirmModal
        open={choice !== null}
        title="Reconcile Customer access?"
        description={access.internal_roles.length > 0
          ? 'Review the customer memberships below. The staff role continues to grant access across customers.'
          : 'Both membership references will match the selected companies. An empty selection revokes all customer access.'}
        confirmLabel="Apply access references"
        tone={wanted.length === 0 ? 'danger' : 'info'}
        loading={resolve.isLoading}
        onCancel={() => setChoice(null)}
        onConfirm={apply}
      >
        {choice === 'manual' ? (
          <div className="mt-3">
            <FieldLabel>Customer memberships</FieldLabel>
            <input aria-label="Find a company" placeholder="Find a company" value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="mb-2 w-full rounded-lg border border-slate-200 px-3 py-2" />
            <div className="max-h-48 space-y-2 overflow-auto rounded-lg border border-slate-200 p-3">
              {companies.filter((name) => name.toLowerCase().includes(search.toLowerCase())).map((name) => (
                <label key={name} className="flex items-center gap-2 text-sm text-slate-700">
                  <input type="checkbox" checked={manual.includes(name)} onChange={(event) => {
                    setManual((current) => event.target.checked ? [...current, name] : current.filter((value) => value !== name));
                  }} />{name}
                </label>
              ))}
            </div>
          </div>
        ) : null}
        <dl className="mt-3 space-y-1 text-sm text-slate-700">
          <div><dt className="font-medium">Contact links before</dt><dd>{list(access.contact_customers)}</dd></div>
          <div><dt className="font-medium">User Permissions before</dt><dd>{list(access.permission_customers)}</dd></div>
          <div><dt className="font-medium">Both references after</dt><dd>{list(wanted)}</dd></div>
        </dl>
      </ConfirmModal>
    </section>
  );
};

export default AccessReferencesPanel;

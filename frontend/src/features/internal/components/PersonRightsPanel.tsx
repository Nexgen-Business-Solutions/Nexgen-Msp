import React, { useEffect, useMemo, useState } from 'react';
import { AlertCircle, CircleCheck, ShieldCheck, Users } from 'lucide-react';
import Select from '@/shared/components/Select';
import SectionIcon from '@/shared/components/SectionIcon';
import { useAccountRights, useSetAccountRights } from '../hooks/useTeam';
import { useDepartmentOptions } from '../hooks/useSettings';

type Props = { user: string };

const RIGHTS: { key: 'can_submit' | 'can_approve'; label: string; hint: string }[] = [
  { key: 'can_submit', label: 'Raise requests', hint: 'They may open a request from the portal' },
  {
    key: 'can_approve',
    label: 'Approve their company’s requests',
    hint: 'They can approve company requests. Their own requests are approved when submitted.',
  },
];

/** What the saved rights mean, in one sentence, for the four ways they can be set. */
const meaning = (customer: string, canSubmit: boolean, canApprove: boolean) => {
  if (canSubmit && canApprove) {
    return `They can submit and approve requests for ${customer}. Their own requests reach us immediately.`;
  }
  if (canApprove) {
    return `They can approve requests for ${customer}, but cannot create requests.`;
  }
  if (canSubmit) {
    return `Their requests wait for someone at ${customer} who may approve.`;
  }
  return `No request or approval rights have been granted for ${customer}.`;
};

/** What one account decides for its company, edited where the account lives and saved as one. */
const PersonRightsPanel: React.FC<Props> = ({ user }) => {
  const [customer, setCustomer] = useState('');
  const rights = useAccountRights(user, customer || undefined);
  const save = useSetAccountRights(user, rights.data?.customer ?? undefined);
  const departmentOptions = useDepartmentOptions(rights.data?.customer ?? null);

  const data = rights.data;
  const [form, setForm] = useState({ can_submit: false, can_approve: false });
  const [department, setDepartment] = useState('');
  const [dirty, setDirty] = useState(false);
  const departmentChoices = useMemo(() => {
    const active = departmentOptions.data ?? [];
    if (!department || active.some((option) => option.value === department)) return active;
    return [
      { value: department, label: `${department} (unavailable)`, description: 'Kept for this existing approver' },
      ...active,
    ];
  }, [department, departmentOptions.data]);
  const cannotChooseDepartment =
    !department &&
    (departmentOptions.isLoading || Boolean(departmentOptions.error) || departmentChoices.length === 0);

  useEffect(() => {
    setCustomer('');
    setDirty(false);
  }, [user]);

  useEffect(() => {
    if (!data?.customer) return;
    setForm({ can_submit: Boolean(data.can_submit), can_approve: Boolean(data.can_approve) });
    setDepartment(data.department ?? '');
    setDirty(false);
  }, [data]);

  const submit = async () => {
    if (!data) return;
    try {
      await save.mutateAsync({ ...form, department });
      setDirty(false);
    } catch {
      // surfaced below
    }
  };

  if (rights.isLoading) return <p className="p-5 text-sm text-slate-500">Loading decision rights…</p>;
  if (rights.error instanceof Error) return <p role="alert" className="p-5 text-sm text-red-700">{rights.error.message}</p>;
  if (!data || !data.is_customer_account) return null;

  return (
    <div className="overflow-hidden rounded-xl border border-slate-100 bg-white shadow-sm">
      <div className="px-5 py-4">
        <div className="flex items-start gap-3">
          <SectionIcon icon={Users} />
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">
              Customer decision rights
            </h2>
            <p className="mt-0.5 text-sm text-slate-400">
              {data.customer ? `Given to this account by name, for ${data.customer}.` : 'Choose the company whose rights you want to review.'}
            </p>
          </div>
        </div>

        {(data.customers ?? []).length > 1 && (
          <label className="mt-4 block text-sm font-medium text-slate-700">
            Customer for decision rights
            <select
              value={data.customer ?? ''}
              disabled={dirty || save.isLoading}
              onChange={(event) => setCustomer(event.target.value)}
              className="mt-1 block w-full rounded-lg border border-slate-200 bg-white p-2.5"
            >
              <option value="">Select a company</option>
              {data.customers.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
        )}
        {!data.customer && (data.customers ?? []).length === 0 && (
          <p className="mt-4 text-sm text-amber-800">This account has no active customer membership. Review its access references first.</p>
        )}
        {data.customer && <>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {RIGHTS.map((right) => (
            <label
              key={right.key}
              className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-slate-200 p-3 transition-colors hover:bg-slate-50"
            >
              <input
                type="checkbox"
                checked={form[right.key]}
                disabled={save.isLoading}
                onChange={(event) => {
                  setForm((current) => ({ ...current, [right.key]: event.target.checked }));
                  setDirty(true);
                }}
                className="mt-0.5 h-4 w-4 rounded border-slate-300"
              />
              <span>
                <span className="block text-sm font-medium text-slate-800">{right.label}</span>
                <span className="mt-0.5 block text-xs text-slate-400">{right.hint}</span>
              </span>
            </label>
          ))}
        </div>

        <div className="mt-4 space-y-2.5 border-t border-slate-100 pt-4">
          <span className="block text-sm font-medium text-slate-800">Can approve for</span>
          <label className="flex cursor-pointer items-center gap-2.5">
            <input
              type="radio"
              checked={!department}
              disabled={save.isLoading}
              onChange={() => {
                setDepartment('');
                setDirty(true);
              }}
              className="h-4 w-4 border-slate-300"
            />
            <span className="text-sm text-slate-700">Whole company</span>
          </label>
          <label className="flex cursor-pointer items-center gap-2.5">
            <input
              type="radio"
              checked={Boolean(department)}
              disabled={save.isLoading || cannotChooseDepartment}
              onChange={() => {
                setDepartment((departmentOptions.data ?? [])[0]?.value ?? '');
                setDirty(true);
              }}
              className="h-4 w-4 border-slate-300"
            />
            <span className="text-sm text-slate-700">Department</span>
          </label>
          {department && (
            <Select
              className="ml-6 w-full max-w-xs"
              value={department}
              onChange={(value) => {
                setDepartment(value);
                setDirty(true);
              }}
              placeholder="Select department"
              options={departmentChoices}
            />
          )}
          {departmentOptions.isLoading && (
            <p className="ml-6 text-xs text-slate-500">Loading departments…</p>
          )}
          {departmentOptions.error instanceof Error && (
            <p className="ml-6 text-xs text-red-600">{departmentOptions.error.message}</p>
          )}
          {!departmentOptions.isLoading && !departmentOptions.error && departmentChoices.length === 0 && (
            <p className="ml-6 text-xs text-amber-700">
              No department is available. Add one in Settings first.
            </p>
          )}
        </div>

        {/* the rights can be written here, but whether they are in force is the customer
            screen's business: saying so is better than showing rights that decide nothing */}
        {data.named && !data.deciding && (
          <p className="mt-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
            <ShieldCheck size={16} className="mt-0.5 shrink-0 text-amber-600" />
            {data.authority_enabled === false
              ? `Decision rights are disabled for ${data.customer}. The saved relationship is preserved.`
              : data.status === 'Inactive'
              ? `This relationship is stood down, so they decide nothing for ${data.customer} at the moment. Put it back in force on the customer screen.`
              : data.effective_to
                ? `This relationship ended on ${String(data.effective_to).slice(0, 10)}, so they decide nothing for ${data.customer} now.`
                : `This relationship starts on ${String(data.effective_from).slice(0, 10)}. Until then they decide nothing for ${data.customer}.`}
          </p>
        )}

        <p className="mt-4 flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
          <ShieldCheck size={16} className="mt-0.5 shrink-0 text-slate-500" />
          {meaning(data.customer ?? '', Boolean(data.can_submit), Boolean(data.can_approve))}
        </p>

        {save.error instanceof Error && (
          <div className="mt-3 flex items-start gap-2.5 rounded-lg border border-red-100 bg-red-50 p-3">
            <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-600" />
            <span className="text-sm font-medium text-red-700">{save.error.message}</span>
          </div>
        )}

        <div className="mt-4 flex items-center justify-end gap-3 border-t border-slate-100 pt-4">
          {dirty && (
            <button type="button" disabled={save.isLoading} className="text-sm text-slate-600" onClick={() => {
              setForm({ can_submit: Boolean(data.can_submit), can_approve: Boolean(data.can_approve) });
              setDepartment(data.department ?? '');
              setDirty(false);
            }}>Discard changes</button>
          )}
          {!dirty && save.isSuccess && (
            <span className="inline-flex items-center gap-1.5 text-sm text-emerald-600">
              <CircleCheck size={15} />
              Saved
            </span>
          )}
          <button
            type="button"
            onClick={submit}
            disabled={!dirty || save.isLoading}
            className="flex min-w-[7rem] items-center justify-center rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {save.isLoading ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            ) : (
              'Save'
            )}
          </button>
        </div>
        </>}
      </div>
    </div>
  );
};

export default PersonRightsPanel;

import { useState } from 'react';
import type { CustomerAddress, CustomerContact, CustomerDetails } from '@/lib/api/internal';
import Modal from '@/shared/components/Modal';
import ConfirmModal from '@/shared/components/ConfirmModal';
import Select from '@/shared/components/Select';
import { useCustomerOptions, useSaveCustomerDetails } from '../hooks/useCustomerDetails';

const ADDRESS = [
  ['address_line1', 'Address line 1'], ['address_line2', 'Address line 2'], ['city', 'City'],
  ['state', 'State'], ['pincode', 'Postcode'], ['country', 'Country'], ['phone', 'Address phone'], ['email_id', 'Address email'],
] as const;
const CONTACT = [['first_name', 'First name'], ['last_name', 'Last name'], ['email_id', 'Contact email'], ['phone', 'Contact phone']] as const;
const inputClass = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-4 focus:ring-blue-100 disabled:bg-slate-50';

/** Only the fields the server permits a company manager to maintain. */
export default function CustomerProfileModal({ details, onClose }: { details: CustomerDetails; onClose: () => void }) {
  const options = useCustomerOptions();
  const save = useSaveCustomerDetails();
  const [website, setWebsite] = useState(details.website ?? '');
  const [address, setAddress] = useState<Partial<CustomerAddress>>(() => Object.fromEntries(ADDRESS.map(([key]) => [key, details.address?.[key] ?? ''])));
  const [contact, setContact] = useState<Partial<CustomerContact>>(() => Object.fromEntries(CONTACT.map(([key]) => [key, details.contact?.[key] ?? ''])));
  const [original] = useState(() => JSON.stringify([website, address, contact]));
  const [discard, setDiscard] = useState(false);
  const dirty = JSON.stringify([website, address, contact]) !== original;
  const addressChanged = !details.shared.address && ADDRESS.some(([key]) => (address[key] ?? '') !== (details.address?.[key] ?? ''));
  const contactChanged = !details.contact?.shared && CONTACT.some(([key]) => (contact[key] ?? '') !== (details.contact?.[key] ?? ''));
  const invalid = (addressChanged && (!address.address_line1?.trim() || !address.country)) || (contactChanged && !contact.first_name?.trim());
  const close = () => { if (!save.isLoading) { if (dirty) setDiscard(true); else onClose(); } };

  const submit = async () => {
    if (!details.can.edit_profile || invalid) return;
    try {
      await save.mutateAsync({
        customer: details.name,
        details: { website: website.trim() },
        ...(addressChanged ? { address } : {}),
        ...(contactChanged ? { contact: { ...contact, ...(details.contact?.name ? { name: details.contact.name } : {}) } } : {}),
      });
      onClose();
    } catch { /* The mutation error remains visible with the entered values. */ }
  };

  return <>
    <Modal open title="Edit company profile" onClose={close} footer={<div className="flex justify-end gap-2">
      <button type="button" className="rounded-lg border px-4 py-2" disabled={save.isLoading} onClick={close}>Cancel</button>
      <button type="button" className="rounded-lg bg-blue-600 px-4 py-2 text-white disabled:opacity-50" disabled={!dirty || Boolean(invalid) || save.isLoading} onClick={submit}>{save.isLoading ? 'Saving…' : 'Save profile'}</button>
    </div>}>
      <fieldset disabled={save.isLoading} className="min-w-0 space-y-5 border-0 p-0">
        <label className="block text-sm">Website<input aria-label="Website" className={inputClass} value={website} onChange={(event) => setWebsite(event.target.value)} /></label>
        <fieldset disabled={details.shared.address} className="space-y-3">
          <legend className="text-sm font-semibold">Address</legend>
          {details.shared.address && <p className="text-sm text-slate-600">This address is shared with another company. Ask Nexgen to update it.</p>}
          <div className="grid gap-3 sm:grid-cols-2">{ADDRESS.map(([key, label]) => <label key={key} className="block text-sm">{label}
            {key === 'country' ? <Select ariaLabel={label} searchable className="w-full" value={address.country ?? ''} onChange={(value) => setAddress((current) => ({ ...current, country: value }))} options={(options.data?.countries ?? []).map((value) => ({ value, label: value }))} /> : <input aria-label={label} type={key === 'email_id' ? 'email' : 'text'} className={inputClass} value={address[key] ?? ''} onChange={(event) => setAddress((current) => ({ ...current, [key]: event.target.value }))} />}
          </label>)}</div>
        </fieldset>
        <fieldset disabled={details.contact?.shared} className="space-y-3">
          <legend className="text-sm font-semibold">Primary contact</legend>
          {details.contact?.shared && <p className="text-sm text-slate-600">This contact is shared with another company. Ask Nexgen to update it.</p>}
          <div className="grid gap-3 sm:grid-cols-2">{CONTACT.map(([key, label]) => <label key={key} className="block text-sm">{label}<input aria-label={label} type={key === 'email_id' ? 'email' : 'text'} className={inputClass} value={contact[key] ?? ''} onChange={(event) => setContact((current) => ({ ...current, [key]: event.target.value }))} /></label>)}</div>
        </fieldset>
        {invalid && <p role="alert" className="text-sm text-amber-800">An address needs its first line and country. A contact needs a first name.</p>}
        {save.error instanceof Error && <p role="alert" className="text-sm text-red-700">{save.error.message} Your changes are still here; correct the problem and save again.</p>}
      </fieldset>
    </Modal>
    <ConfirmModal open={discard} title="Discard unsaved changes?" confirmLabel="Discard changes" cancelLabel="Keep editing" onCancel={() => setDiscard(false)} onConfirm={onClose} />
  </>;
}

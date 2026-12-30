import { useState } from 'react';
import { usePortalFilters } from '@/features/portal/store/usePortalFilters';
import { useNavigate, useParams } from 'react-router-dom';
import BusinessText from '@/shared/components/BusinessText';
import { useCustomerDetails } from '../hooks/useCustomerDetails';
import CustomerProfileModal from '../components/CustomerProfileModal';

export default function CustomerProfile() {
  const { customer = '' } = useParams();
  const profile = useCustomerDetails(customer);
  const [editing, setEditing] = useState(false);
  const navigate = useNavigate();
  const setCustomer = usePortalFilters((state) => state.setCustomer);
  const details = profile.data;
  return <div className="space-y-5 px-6 pb-6 pt-4">
    <button className="text-sm font-medium text-slate-600 hover:text-blue-700" onClick={() => navigate('/msp/customer-profiles')}>Back to company profiles</button>
    {profile.isLoading && <p role="status">Loading company profile…</p>}
    {profile.error instanceof Error && <p role="alert" className="text-red-700">{profile.error.message}</p>}
    {details && <>
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="text-xl font-semibold"><BusinessText>{details.customer_name || details.name}</BusinessText></h1>
          {details.can.edit_profile && <button className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white" onClick={() => setEditing(true)}>Edit company profile</button>}
        </div>
        {!details.can.edit_profile && <p className="mt-2 text-sm text-slate-500">This company profile is read-only for your account.</p>}
        <dl className="mt-4 grid gap-4 sm:grid-cols-2">
          <div><dt className="text-xs text-slate-500">Website</dt><dd><BusinessText>{details.website || '—'}</BusinessText></dd></div>
          <div><dt className="text-xs text-slate-500">Company reference</dt><dd><BusinessText>{details.name}</BusinessText></dd></div>
          <div><dt className="text-xs text-slate-500">Address</dt><dd className="whitespace-pre-line"><BusinessText>{details.address ? [details.address.address_line1, details.address.address_line2, details.address.city, details.address.state, details.address.pincode, details.address.country].filter(Boolean).join('\n') : '—'}</BusinessText></dd></div>
          <div><dt className="text-xs text-slate-500">Primary contact</dt><dd><BusinessText>{details.contact ? [details.contact.first_name, details.contact.last_name].filter(Boolean).join(' ') : '—'}</BusinessText><br /><BusinessText>{details.contact?.email_id}</BusinessText><br /><BusinessText>{details.contact?.phone}</BusinessText></dd></div>
        </dl>
        <div className="mt-5 flex flex-wrap gap-4 text-sm">
          <button className="text-blue-700 hover:underline" onClick={() => { setCustomer(details.name); navigate(`/msp/users?customer=${encodeURIComponent(details.name)}`); }}>{details.counts.users} users</button>
          <button className="text-blue-700 hover:underline" onClick={() => { setCustomer(details.name); navigate(`/msp/devices?customer=${encodeURIComponent(details.name)}`); }}>{details.counts.devices} devices</button>
        </div>
      </section>
      {editing && details.can.edit_profile && <CustomerProfileModal key={customer} details={details} onClose={() => setEditing(false)} />}
    </>}
  </div>;
}

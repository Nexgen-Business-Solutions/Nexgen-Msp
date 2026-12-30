import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import BusinessText from '@/shared/components/BusinessText';
import DataTable from '@/shared/components/DataTable';
import FilterBar from '@/shared/components/FilterBar';
import { useCustomerDirectory } from '../hooks/useCustomerDetails';

/** Uses the server's customer intersection; no commercial contract API is needed. */
export default function CustomerProfiles() {
  const [search, setSearch] = useState('');
  const customers = useCustomerDirectory(search);
  const navigate = useNavigate();
  const rows = customers.data ?? [];
  return <div className="space-y-5 px-6 pb-6 pt-4">
    <h1 className="text-xl font-semibold">Company profiles</h1>
    <p className="text-sm text-slate-600">View company contact details. Profile changes are available when your account has permission.</p>
    <FilterBar values={{}} fields={[]} search={search} onSearch={setSearch} onApply={() => undefined} onClear={() => setSearch('')} onRefresh={() => customers.refetch()} searchPlaceholder="Search companies" />
    <DataTable title="Companies" columns={['Company', 'Users', 'Devices']} rowCount={rows.length} showToolbar={false} showPagination={false} isLoading={customers.isLoading} error={customers.error} filtered={Boolean(search)}>
      {rows.map((row) => <tr key={row.name}>
        <td className="px-4 py-3"><button className="font-semibold text-blue-700 hover:underline" onClick={() => navigate(`/msp/customer-profiles/${encodeURIComponent(row.name)}`)}><BusinessText>{row.customer_name || row.name}</BusinessText></button></td>
        <td className="px-4 py-3">{row.users}</td><td className="px-4 py-3">{row.devices}</td>
      </tr>)}
    </DataTable>
  </div>;
}

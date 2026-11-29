import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronRight, FileSpreadsheet, Printer } from 'lucide-react';
import DataTable from '@/shared/components/DataTable';
import StatusBadge from '@/shared/components/StatusBadge';
import RowActionsMenu from '@/shared/components/RowActionsMenu';
import { formatDate } from '@/shared/lib/formatDate';
import { downloadInvoice, downloadBreakdown } from '@/lib/api/portal';
import { usePortalBilling } from '../hooks/usePortal';

const COLUMNS = ['Period', 'Invoice', 'Services', 'Issued', 'Status', 'Total', '', ''];

const fmtDate = (value?: string | null) => formatDate(value);

const periodLabel = (start: string, end: string) => {
  const from = new Date(start);
  const to = new Date(end);

  if (from.getFullYear() === to.getFullYear() && to.getMonth() - from.getMonth() === 2) {
    return `Q${Math.floor(from.getMonth() / 3) + 1} ${from.getFullYear()}`;
  }

  return `${fmtDate(start)} → ${fmtDate(end)}`;
};

type Row = NonNullable<ReturnType<typeof usePortalBilling>['data']>[number];

type View = {
  id: string;
  label: string;
  keep: (row: Row) => boolean;
  /** a count above zero here is something to look at, not just a number */
  alert?: boolean;
};

// the cuts of their invoices a customer reaches for, one click each, counted from the list itself
const VIEWS: View[] = [
  { id: 'all', label: 'All invoices', keep: () => true },
  { id: 'disputed', label: 'Disputed', keep: (row) => Boolean(row.disputed), alert: true },
  { id: 'credit', label: 'Credit notes', keep: (row) => Boolean(row.is_credit_note) },
  { id: 'draft', label: 'Not posted yet', keep: (row) => row.invoice_docstatus !== 1 },
];

export default function PortalBilling() {
  const navigate = useNavigate();
  const billing = usePortalBilling();
  const [view, setView] = useState('all');

  const all = billing.data ?? [];
  const keep = (VIEWS.find((entry) => entry.id === view) ?? VIEWS[0]).keep;
  const rows = all.filter(keep);
  const total = all.reduce((sum, row) => sum + (row.signed_amount || 0), 0);
  const currency = all[0]?.currency ?? '';
  const lines = all.reduce((sum, row) => sum + (row.line_count || 0), 0);
  const open = (row: Row) => navigate(`/msp/invoices/${row.name}`);

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
          {VIEWS.map((entry) => {
            const selected = view === entry.id;
            const value = billing.isLoading ? undefined : all.filter(entry.keep).length;

            return (
              <button
                key={entry.id}
                type="button"
                aria-pressed={selected}
                onClick={() => setView(entry.id)}
                className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-control px-3.5 py-2 text-sm font-medium transition-colors ${
                  selected
                    ? 'bg-blue-500 text-white'
                    : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                {entry.label}
                {value !== undefined && (
                  <span
                    className={`rounded-full px-1.5 text-xs font-semibold tabular-nums ${
                      selected
                        ? 'bg-white/20 text-white'
                        : entry.alert && value > 0
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {value}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* the figures that are not a cut of the list, said in one line rather than in cards */}
        <p className="flex flex-wrap items-baseline gap-x-1.5 gap-y-1 text-sm text-slate-500 lg:justify-end">
          {billing.isLoading ? (
            <span>Reading your invoices…</span>
          ) : (
            <>
              <span>Invoiced to date:</span>
              <strong className="font-semibold tabular-nums text-slate-900">
                {Math.round(total).toLocaleString()} {currency}
              </strong>
              <span aria-hidden className="text-slate-300">·</span>
              <span>
                {all.length} period{all.length === 1 ? '' : 's'} billed
              </span>
              <span aria-hidden className="text-slate-300">·</span>
              <span title="People and machines across all periods">
                {lines} line{lines === 1 ? '' : 's'} billed
              </span>
            </>
          )}
        </p>
      </div>

      <DataTable
        title="Invoices"
        columns={COLUMNS}
        rowCount={rows.length}
        isLoading={billing.isLoading}
        error={billing.error}
        emptyLabel={all.length ? 'No invoice matches.' : 'No invoice yet.'}
        showToolbar={false}
        showPagination={false}
      >
        {rows.map((row) => (
          <tr
            key={row.name}
            tabIndex={0}
            onClick={() => open(row)}
            onKeyDown={(event) => {
              // Enter on the row's own menu is the menu's, not the row's
              if (event.key === 'Enter' && event.target === event.currentTarget) open(row);
            }}
            className="group cursor-pointer transition-colors hover:bg-slate-50/80 focus:bg-slate-50 focus:outline-none"
          >
            <td className="whitespace-nowrap px-4 py-3">
              <span className="text-sm font-semibold text-slate-900">
                {periodLabel(row.billing_period_start, row.billing_period_end)}
              </span>
            </td>
            <td className="whitespace-nowrap px-4 py-3 text-sm text-slate-700">
              {row.sales_invoice || 'N/A'}
            </td>
            <td className="whitespace-nowrap px-4 py-3 text-sm text-slate-600 tabular-nums">
              {row.line_count}
            </td>
            <td className="whitespace-nowrap px-4 py-3 text-sm tabular-nums text-slate-500">
              {fmtDate(row.posting_date)}
            </td>
            <td className="px-4 py-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <StatusBadge value={row.invoice_docstatus === 1 ? 'Posted' : 'Draft'} />
                {Boolean(row.disputed) && (
                  <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-700 ring-1 ring-amber-200">
                    Disputed
                  </span>
                )}
              </div>
            </td>
            <td className="whitespace-nowrap px-4 py-3 text-sm font-semibold text-slate-900 tabular-nums">
              {(row.signed_amount || 0).toLocaleString()} {row.currency ?? ''}
              {row.is_credit_note && (
                <span className="mt-0.5 block text-[11px] font-medium text-violet-600">Credit note</span>
              )}
            </td>
            <td className="whitespace-nowrap px-4 py-3">
              <div className="flex justify-end" onClick={(event) => event.stopPropagation()}>
                <RowActionsMenu
                  actions={[
                    {
                      label: 'Download invoice',
                      icon: Printer,
                      onClick: () => downloadInvoice(row.name),
                    },
                    {
                      label: 'Download breakdown',
                      icon: FileSpreadsheet,
                      onClick: () => downloadBreakdown(row.name),
                    },
                  ]}
                />
              </div>
            </td>
            <td className="w-8 px-2 py-3 text-right">
              <ChevronRight
                size={16}
                aria-hidden
                className="inline text-slate-300 transition-colors group-hover:text-slate-500"
              />
            </td>
          </tr>
        ))}
      </DataTable>

      {!billing.isLoading && !billing.error && all.length > 0 && rows.length === 0 && (
        <p className="-mt-3 text-center text-sm">
          <button
            type="button"
            onClick={() => setView('all')}
            className="font-medium text-blue-600 transition-colors hover:text-blue-700"
          >
            Show all invoices
          </button>
        </p>
      )}
    </div>
  );
}

import React, { useEffect, useMemo, useState } from 'react';
import { AlertCircle, Receipt } from 'lucide-react';
import Modal from '@/shared/components/Modal';
import FieldLabel from '@/shared/components/FieldLabel';
import Select from '@/shared/components/Select';
import type { BillingRunDetail } from '@/lib/api/internal';
import { useExchangePreview, useInvoiceDimensions } from '../hooks/useBilling';

type Props = {
  open: boolean;
  run: BillingRunDetail | null;
  loading?: boolean;
  error?: Error;
  onClose: () => void;
  onConfirm: (dimensions: Record<string, string>, exchangeRate?: string) => void;
};

const FREEZES = 'Freezing the run and drawing its invoice, in one step.';
const DRAWS = 'Drawing the invoice from the frozen run.';

const money = (value: number, currency?: string | null) =>
  `${currency ? `${currency} ` : ''}${value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const InvoiceAccountingModal: React.FC<Props> = ({
  open,
  run,
  loading,
  error,
  onClose,
  onConfirm,
}) => {
  const dimensions = useInvoiceDimensions(open);
  const exchange = useExchangePreview(run?.name, open);
  const [values, setValues] = useState<Record<string, string>>({});
  const [rate, setRate] = useState('');

  // the automatic answer fills the box; typing over it is what an operator does when the
  // provider is wrong or silent
  useEffect(() => {
    if (open && exchange.data?.rate) setRate(String(exchange.data.rate));
  }, [open, exchange.data?.rate]);

  const fields = useMemo(() => dimensions.data ?? [], [dimensions.data]);

  useEffect(() => {
    if (!open || !fields.length) return;
    setValues((current) => {
      const next = { ...current };
      fields.forEach((field) => {
        if (next[field.fieldname]) return;
        next[field.fieldname] =
          field.default ?? (field.options.length === 1 ? field.options[0] : '');
      });
      return next;
    });
  }, [open, fields]);

  const missing = fields.filter((field) => field.mandatory && !values[field.fieldname]);
  const needsRate = Boolean(exchange.data?.needed);
  const rateMissing = needsRate && !Number(rate);

  // what the run holds today; ERPNext recomputes the authoritative figures on creation
  const lines = (run?.lines ?? []).filter((line) => !line.exception_code);
  const preview = lines.reduce((sum, line) => sum + (line.amount ?? 0), 0);

  return (
    <Modal
      open={open}
      onClose={onClose}
      icon={Receipt}
      tone="emerald"
      title={run?.can_approve ? 'Approve and invoice' : 'Create the invoice'}
      subtitle={run ? `${run.customer} — ${run.period_label}` : undefined}
      widthClass="max-w-2xl"
      footer={
        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-control bg-white px-4 py-2.5 text-sm font-medium text-slate-700 ring-1 ring-slate-200 transition-colors hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => onConfirm(values, needsRate ? rate : undefined)}
            disabled={missing.length > 0 || rateMissing || loading || dimensions.isLoading}
            className="flex min-w-[9rem] items-center justify-center rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            ) : run?.can_approve ? (
              'Approve and invoice'
            ) : (
              'Create invoice'
            )}
          </button>
        </div>
      }
    >
      <div className="space-y-6">
        {needsRate && (
          <div className="rounded-2xl bg-blue-50/60 p-4 ring-1 ring-blue-100">
            <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">
              Recorded in your books
            </p>
            <p className="mt-2 text-sm text-slate-600">
              The customer is billed in{' '}
              <span className="font-semibold">{exchange.data?.currency}</span>, and that never
              changes. {exchange.data?.company} keeps its books in{' '}
              <span className="font-semibold">{exchange.data?.company_currency}</span>, so the
              same invoice is recorded there at this rate.
            </p>

            <div className="mt-3 flex flex-wrap items-end gap-3">
              <div>
                <FieldLabel required>
                  1 {exchange.data?.currency} = ? {exchange.data?.company_currency}
                </FieldLabel>
                <input
                  type="number"
                  step="0.0001"
                  min="0"
                  value={rate}
                  onChange={(event) => setRate(event.target.value)}
                  className="h-10 w-44 rounded-control border-0 bg-white px-3 text-sm tabular-nums text-slate-900 outline-none ring-1 ring-slate-200 transition-colors focus:ring-1 focus:ring-blue-500"
                />
              </div>
              <p className="pb-2 text-xs text-slate-400">
                {exchange.data?.rate
                  ? 'Fetched automatically — correct it if it is wrong.'
                  : 'No rate could be found automatically. Type the one to use.'}
              </p>
            </div>
          </div>
        )}

        <div>
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">
            Customer & contract
          </p>
          <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 sm:grid-cols-3">
            <div className="min-w-0 rounded-xl bg-slate-50/70 px-3.5 py-2.5 ring-1 ring-slate-200/60">
              <p className="text-xs text-slate-500">Customer</p>
              <p className="mt-0.5 truncate text-sm font-medium text-slate-800">{run?.customer}</p>
            </div>
            <div className="min-w-0 rounded-xl bg-slate-50/70 px-3.5 py-2.5 ring-1 ring-slate-200/60">
              <p className="text-xs text-slate-500">Contract</p>
              <p className="mt-0.5 truncate text-sm font-medium text-slate-800">
                {run?.contract_title || run?.contract || 'N/A'}
              </p>
            </div>
            <div className="min-w-0 rounded-xl bg-slate-50/70 px-3.5 py-2.5 ring-1 ring-slate-200/60">
              <p className="text-xs text-slate-500">Period</p>
              <p className="mt-0.5 truncate text-sm font-medium text-slate-800">{run?.period_label}</p>
            </div>
          </div>
        </div>

        <div>
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">
            Accounting
          </p>

          {dimensions.isLoading && <p className="text-sm text-slate-500">Loading…</p>}

          <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
            {fields.map((field) => (
              <div key={field.fieldname}>
                <FieldLabel required={field.mandatory}>{field.label}</FieldLabel>
                <Select
                  searchable
                  className="w-full"
                  value={values[field.fieldname] ?? ''}
                  onChange={(value) =>
                    setValues((current) => ({ ...current, [field.fieldname]: value }))
                  }
                  placeholder={field.mandatory ? 'Pick one' : 'None'}
                  options={[
                    ...(field.mandatory ? [] : [{ value: '', label: 'None' }]),
                    ...field.options.map((option) => ({ value: option, label: option })),
                  ]}
                />
              </div>
            ))}
          </div>

          <p className="mt-2 text-sm text-slate-500">
            These land on the invoice and on each of its lines. Defaults come from Settings.
          </p>
        </div>

        <div>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">
            What will be invoiced
          </p>
          <div className="rounded-2xl bg-slate-50/70 px-4 py-3.5 ring-1 ring-slate-200/60">
            <p className="text-sm text-slate-700">
              <span className="font-semibold tabular-nums">{lines.length}</span> line(s) ·{' '}
              <span className="text-base font-semibold tabular-nums text-slate-900">
                {money(preview, run?.currency)}
              </span>
            </p>
            <p className="mt-1 text-sm text-slate-500">
              {run?.can_approve ? FREEZES : DRAWS} Nothing reaches the ledger yet — the
              invoice is drafted, and posting it stays a separate decision. Taxes and the
              final total are computed by ERPNext.
            </p>
          </div>
        </div>

        {error && (
          <div className="flex items-start gap-2.5 rounded-2xl bg-red-50 px-4 py-3 ring-1 ring-red-200">
            <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-600" />
            <span className="text-sm font-medium text-red-700">{error.message}</span>
          </div>
        )}
      </div>
    </Modal>
  );
};

export default InvoiceAccountingModal;

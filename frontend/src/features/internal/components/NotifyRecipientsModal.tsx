import React, { useEffect, useState } from 'react';
import { AlertCircle, Check, Mail, Paperclip } from 'lucide-react';
import isEmail from 'validator/lib/isEmail';
import Modal from '@/shared/components/Modal';
import BusinessText from '@/shared/components/BusinessText';
import { downloadInvoiceEmailPdf } from '@/lib/api/internal';
import type { InvoiceEmailDraft } from '@/lib/api/internal';
import { Pill } from './billing/ui';
import { day, money } from './billing/format';
import { useInvoiceEmailRecipients, useInvoiceRecipients } from '../hooks/useBilling';

type Props = {
  open: boolean;
  run?: string;
  invoice?: string;
  confirmLabel: string;
  title?: string;
  subtitle?: string;
  requireRecipient?: boolean;
  busy?: boolean;
  result?: string | null;
  warning?: string | null;
  error?: string | null;
  onReviewDelivery?: () => void;
  onCancel: () => void;
  onConfirm: (recipients: string[], draft?: InvoiceEmailDraft) => void;
};

const addresses = (value: string) => {
  const seen = new Set<string>();
  return value.split(/[,;\n]+/).map((entry) => entry.trim()).filter((entry) => {
    if (!entry || seen.has(entry.toLowerCase())) return false;
    seen.add(entry.toLowerCase());
    return true;
  });
};

const fieldClass = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500';

/** Automatic posting names one accountant; a manual send reviews its exact channels and text. */
const NotifyRecipientsModal: React.FC<Props> = ({
  open, run, invoice, confirmLabel, title = 'Notify the accounting contact',
  subtitle = 'Posting sends its notice only to the designated accounting contact.',
  requireRecipient = false, busy, result, warning, error, onReviewDelivery, onCancel, onConfirm,
}) => {
  const ofRun = useInvoiceRecipients(open && !invoice ? run : undefined);
  const ofInvoice = useInvoiceEmailRecipients(open && invoice ? invoice : undefined);
  const query = invoice ? ofInvoice : ofRun;
  const document = invoice ? ofInvoice.data : undefined;
  const named = query.data?.billing_contact;
  const [chosen, setChosen] = useState<string[]>([]);
  const [to, setTo] = useState('');
  const [cc, setCc] = useState('');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [initialized, setInitialized] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) {
      setInitialized(null);
      setReviewing(false);
      setPdfError(null);
      return;
    }
    const identity = invoice || run || '';
    if (!query.data || initialized === identity) return;
    setChosen(named?.email ? [named.email] : []);
    setTo(named?.email || '');
    setCc('');
    setSubject(document?.subject || '');
    setMessage(document?.message || '');
    setInitialized(identity);
  }, [open, invoice, run, query.data, initialized, named?.email, document?.subject, document?.message]);

  const wanted = addresses(to);
  const copied = addresses(cc).filter((entry) => !wanted.some((address) => address.toLowerCase() === entry.toLowerCase()));
  const invalid = [...wanted, ...copied].find((address) => !isEmail(address));
  const validation = !wanted.length ? 'Enter at least one To address.'
    : invalid ? `Invalid email address: ${invalid}`
      : wanted.length > 50 || copied.length > 50 ? 'Use at most 50 addresses in each field.'
        : !subject.trim() || subject.length > 200 || /[\r\n]/.test(subject) ? 'Enter a subject of 1–200 characters on one line.'
          : !message.trim() || message.length > 20000 ? 'Enter a message of 1–20000 characters.' : null;
  const nobody = invoice ? !wanted.length : !chosen.length;
  const disabled = busy || query.isLoading || Boolean(query.error) || !query.data || Boolean(result) || Boolean(warning)
    || (invoice ? Boolean(validation) : requireRecipient && nobody);
  const change = (setter: (value: string) => void) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    setter(event.target.value);
    setReviewing(false);
  };

  return (
    <Modal open={open} onClose={onCancel} icon={Mail} tone="blue" title={title} subtitle={subtitle}
      widthClass="max-w-2xl"
      footer={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-500">{invoice ? `${wanted.length} addressed · ${copied.length} copied` : nobody ? 'No notice will be sent' : 'Accounting contact only'}</span>
          <div className="flex items-center gap-2">
            <button type="button" onClick={onCancel} className="rounded-lg border border-slate-200 px-4 py-2 text-sm">Close</button>
            <button type="button" disabled={disabled}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
              onClick={() => {
                if (invoice && !reviewing) return setReviewing(true);
                if (invoice) onConfirm(wanted, { to: wanted, cc: copied, subject: subject.trim(), message: message.trim() });
                else onConfirm(chosen);
              }}>
              {busy ? 'Sending…' : invoice && !reviewing ? 'Review email' : nobody && !requireRecipient && !invoice ? `${confirmLabel} without telling anyone` : confirmLabel}
            </button>
          </div>
        </div>
      }>
      {query.isLoading ? <p role="status">Reading invoice details…</p> : query.error instanceof Error ? (
        <p role="alert" className="text-sm text-red-700">{query.error.message}</p>
      ) : (
        <div className="space-y-4">
          {document && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="flex flex-wrap items-center gap-2">
                <BusinessText className="font-mono text-sm font-bold">{document.invoice}</BusinessText>
                {document.is_return && <Pill tone="purple">Credit / Return</Pill>}
                <span className="ml-auto font-bold">{money(document.grand_total, document.currency)}</span>
              </div>
              <p className="mt-1 text-xs text-slate-500"><BusinessText>{document.customer_name || document.customer}</BusinessText> · {document.period} · posted {day(document.posting_date)}</p>
              <button type="button" className="mt-2 flex items-center gap-2 text-xs font-semibold text-blue-700"
                onClick={async () => {
                  setPdfError(null);
                  try { await downloadInvoiceEmailPdf(document.invoice); }
                  catch (caught) { setPdfError(caught instanceof Error ? caught.message : 'The PDF could not be opened.'); }
                }}>
                <Paperclip size={14} />Review attached PDF: <BusinessText>{document.pdf.filename}</BusinessText>
              </button>
              {pdfError && <p role="alert" className="mt-2 text-xs text-red-700">{pdfError}</p>}
            </div>
          )}
          {invoice ? (
            <>
              {!named?.email && <p className="text-sm text-amber-800">{named?.refusal || 'No accounting contact is configured.'} Enter an explicit To address for this send.</p>}
              <p className="text-xs text-slate-500">Addresses apply to this email only. Separate addresses with commas, semicolons or new lines. Duplicate addresses receive one copy.</p>
              <label className="block space-y-1 text-sm font-semibold">To
                <textarea aria-label="To" className={fieldClass} rows={2} value={to} onChange={change(setTo)} disabled={busy} translate="no" />
              </label>
              <label className="block space-y-1 text-sm font-semibold">CC
                <textarea aria-label="CC" className={fieldClass} rows={2} value={cc} onChange={change(setCc)} disabled={busy} translate="no" />
              </label>
              <label className="block space-y-1 text-sm font-semibold">Subject
                <input aria-label="Subject" className={fieldClass} value={subject} onChange={change(setSubject)} maxLength={200} disabled={busy} translate="no" />
              </label>
              <label className="block space-y-1 text-sm font-semibold">Message
                <textarea aria-label="Message" className={fieldClass} rows={7} value={message} onChange={change(setMessage)} maxLength={20000} disabled={busy} translate="no" />
              </label>
              {validation && <p role="status" className="text-xs text-amber-800">{validation}</p>}
              {reviewing && !validation && (
                <section aria-label="Email review" className="space-y-2 rounded-xl border border-blue-200 bg-blue-50 p-4">
                  <h3 className="font-semibold">Review this email before sending</h3>
                  <p className="break-words text-sm">To: <BusinessText>{wanted.join(', ')}</BusinessText></p>
                  <p className="break-words text-sm">CC: <BusinessText>{copied.join(', ') || 'None'}</BusinessText></p>
                  <p className="break-words text-sm">Subject: <BusinessText>{subject.trim()}</BusinessText></p>
                  <div className="whitespace-pre-wrap break-words text-sm" translate="no">{message.trim()}</div>
                  <p className="text-xs">The PDF shown above is attached. Sending changes no invoice amounts, dates or accounting status.</p>
                </section>
              )}
            </>
          ) : named?.email ? (
            <label className="flex items-start gap-3 rounded-xl border border-slate-200 p-3">
              <input type="checkbox" checked={chosen.includes(named.email)} onChange={(event) => setChosen(event.target.checked ? [named.email as string] : [])} />
              <span><BusinessText className="block font-semibold">{named.full_name || named.email}</BusinessText><BusinessText className="block text-sm text-slate-600">{named.email}</BusinessText></span>
            </label>
          ) : <p className="text-sm text-amber-800">{named?.refusal || 'No billing contact is named for this company.'} Posting will skip the notice. You can send the posted invoice manually after reviewing a recipient.</p>}
          {!invoice && nobody && <p className="text-xs text-slate-500">Nobody is ticked, so no notice goes out. The invoice is posted all the same.</p>}
          {error && <p role="alert" className="flex gap-2 text-sm text-red-700"><AlertCircle size={16} />{error}</p>}
          {warning && <div role="alert" className="space-y-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            <p className="flex gap-2"><AlertCircle size={16} className="shrink-0" />{warning}</p>
            {onReviewDelivery && <button type="button" onClick={onReviewDelivery} className="font-semibold underline">Review notifications</button>}
          </div>}
          {result && <p role="status" className="flex gap-2 text-sm text-emerald-800"><Check size={16} />{result}</p>}
          {!!document?.attempts.length && (
            <section aria-label="Previous sends"><h3 className="mb-2 text-xs font-semibold uppercase text-slate-500">Previous sends</h3>
              <div className="space-y-2">{document.attempts.map((attempt, index) => (
                <div key={attempt.request_id || attempt.attempt || index} className="space-y-1 rounded-lg border border-slate-200 p-3 text-xs">
                  <Pill tone={attempt.state === 'Sent' ? 'green' : attempt.state === 'Failed' ? 'red' : 'amber'}>{attempt.state}</Pill>
                  <p className="break-words">To: <BusinessText>{attempt.to.join(', ')}</BusinessText></p>
                  {!!attempt.cc.length && <p className="break-words">CC: <BusinessText>{attempt.cc.join(', ')}</BusinessText></p>}
                  {attempt.subject && <p><BusinessText>{attempt.subject}</BusinessText></p>}
                  <p className="text-slate-500"><BusinessText>{attempt.by}</BusinessText> · {String(attempt.on || '').slice(0, 16)}</p>
                  {attempt.state === 'Unknown'
                    ? <p className="text-amber-900">{attempt.error || 'Review notification history and the email queue before deciding whether to resend.'}</p>
                    : attempt.error && <p className="text-red-700">{attempt.error}</p>}
                </div>
              ))}</div>
            </section>
          )}
        </div>
      )}
    </Modal>
  );
};
export default NotifyRecipientsModal;

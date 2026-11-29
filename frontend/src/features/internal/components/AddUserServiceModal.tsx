import React, { useEffect, useState } from 'react';
import { AlertCircle, Layers } from 'lucide-react';
import Modal from '@/shared/components/Modal';
import DatePicker from '@/shared/components/DatePicker';
import FieldLabel from '@/shared/components/FieldLabel';
import Select from '@/shared/components/Select';
import type { CustomerRequestRef, UserDetail } from '@/lib/api/internal';
import { today } from '@/shared/lib/today';
import RequestReferenceField from './RequestReferenceField';
import { useAssignService, useUserServiceAvailability } from '../hooks/useUsers';

type Props = {
  open: boolean;
  user: UserDetail['user'];
  requests: CustomerRequestRef[];
  defaultRequest?: string;
  onClose: () => void;
};

const inputClass =
  'h-10 w-full rounded-control border-0 bg-slate-100/80 px-3.5 text-sm text-slate-900 outline-none transition focus:bg-white focus:ring-1 focus:ring-blue-500';

const AddUserServiceModal: React.FC<Props> = ({
  open,
  user,
  requests,
  defaultRequest,
  onClose,
}) => {
  const availability = useUserServiceAvailability(open ? user.name : undefined);
  const assign = useAssignService(user.name);

  const [service, setService] = useState('');
  const [effectiveDate, setEffectiveDate] = useState(today());
  const [notes, setNotes] = useState('');
  const [sourceRequest, setSourceRequest] = useState('');
  const [username, setUsername] = useState('');

  useEffect(() => {
    if (!open) return;
    setService('');
    setEffectiveDate(today());
    setNotes('');
    setSourceRequest(defaultRequest ?? '');
    setUsername('');
    assign.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const data = availability.data;
  const refusal = data?.target_reason ?? null;
  const available = data?.available ?? [];
  const selectedOffer = available.find((item) => item.service_item === service);
  const nothingLeft = Boolean(data) && !refusal && available.length === 0;
  // a personal service is issued against the username the person uses on it
  const usernameMissing = !(user.username ?? '').trim();

  const submit = async () => {
    try {
      await assign.mutateAsync({
        client_user: user.name,
        service_item: service,
        effective_date: effectiveDate || undefined,
        notes: notes.trim() || undefined,
        source_request: sourceRequest || undefined,
        username: usernameMissing ? username.trim() : undefined,
      });
      onClose();
    } catch {
      // surfaced by the error banner below
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      icon={Layers}
      tone="blue"
      title="Add service"
      subtitle="Record the personal service now. A missing rate can be configured later; only services their contract covers are offered here."
      widthClass="max-w-lg"
      footer={
        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-control px-4 py-2.5 text-sm font-medium text-slate-700 ring-1 ring-slate-200 transition-colors hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={submit}
            disabled={!service || assign.isLoading || (usernameMissing && !username.trim())}
            className="flex min-w-[7rem] items-center justify-center rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {assign.isLoading ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            ) : (
              'Activate service'
            )}
          </button>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="rounded-xl bg-slate-50/70 ring-1 ring-slate-200/60 p-3">
          <p className="text-sm font-semibold text-slate-900">{user.full_name}</p>
          <p className="mt-0.5 text-xs text-slate-500">
            {[user.department, user.email].filter(Boolean).join(' · ') || user.customer}
          </p>
        </div>

        {availability.isLoading && (
          <p className="py-6 text-center text-sm text-slate-500">Loading…</p>
        )}

        {!!availability.error && (
          <p className="py-6 text-center text-sm text-red-600">
            {(availability.error as Error)?.message || 'Failed to read what can be added.'}
          </p>
        )}

        {refusal && (
          <div className="flex items-start gap-2.5 rounded-xl bg-amber-50 ring-1 ring-amber-200 p-3">
            <AlertCircle size={16} className="mt-0.5 shrink-0 text-amber-600" />
            <span className="text-sm font-medium text-amber-900">{refusal}</span>
          </div>
        )}

        {nothingLeft && (
          <p className="rounded-xl border border-dashed border-slate-300 px-3 py-6 text-center text-sm text-slate-500">
            {user.full_name} already has every service currently available.
          </p>
        )}

        {data && !refusal && available.length > 0 && (
          <>
            <div>
              <FieldLabel required>Service</FieldLabel>
              <Select
                protect
                searchable
                className="w-full"
                value={service}
                onChange={setService}
                placeholder="Select a service"
                options={available.map((item) => ({
                  value: item.service_item,
                  label: item.item_name,
                  description:
                    item.warning ??
                    (item.service_scope === 'Both' ? 'User or device' : 'Billed per user'),
                }))}
              />
            </div>

            {selectedOffer?.warning && (
              <div className="flex items-start gap-2.5 rounded-xl bg-amber-50 ring-1 ring-amber-200 p-3">
                <AlertCircle size={16} className="mt-0.5 shrink-0 text-amber-600" />
                <div className="text-sm text-amber-900">
                  <p className="font-semibold">No customer service rate yet</p>
                  <p className="mt-0.5">{selectedOffer.warning} The service will still be added.</p>
                </div>
              </div>
            )}

            {usernameMissing && (
              <div>
                <FieldLabel required>Username</FieldLabel>
                <input
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  placeholder="The username they use on this service"
                  aria-label="Username"
                  className={inputClass}
                />
              </div>
            )}

            <div>
              <FieldLabel>Effective date</FieldLabel>
              <DatePicker
                ariaLabel="Effective date"
                value={effectiveDate}
                onChange={setEffectiveDate}
              />
            </div>

            <RequestReferenceField
              requests={requests}
              value={sourceRequest}
              onChange={setSourceRequest}
            />

            <div>
              <FieldLabel>Internal note</FieldLabel>
              <textarea
                rows={3}
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                placeholder="What you did and why — kept for Nexgen, not shown to the customer."
                className="w-full resize-y py-3 leading-relaxed placeholder:text-slate-400 rounded-xl border-0 bg-slate-100/80 px-3.5 text-sm text-slate-900 outline-none transition focus:bg-white focus:ring-1 focus:ring-blue-500"
              />
            </div>
          </>
        )}

        {assign.error instanceof Error && (
          <div className="flex items-start gap-2.5 rounded-xl bg-red-50 ring-1 ring-red-100 p-3">
            <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-600" />
            <span className="text-sm font-medium text-red-700">{assign.error.message}</span>
          </div>
        )}
      </div>
    </Modal>
  );
};

export default AddUserServiceModal;

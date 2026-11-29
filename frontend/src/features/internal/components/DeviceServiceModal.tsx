import React, { useEffect, useState } from 'react';
import { AlertCircle, ShieldCheck } from 'lucide-react';
import Modal from '@/shared/components/Modal';
import DatePicker from '@/shared/components/DatePicker';
import FieldLabel from '@/shared/components/FieldLabel';
import Select from '@/shared/components/Select';
import { today } from '@/shared/lib/today';
import RequestReferenceField from './RequestReferenceField';
import {
  useAssignDeviceService,
  useDeviceContext,
  useDeviceServiceAvailability,
} from '../hooks/useDevices';

type Props = {
  device: string | null;
  defaultRequest?: string;
  onClose: () => void;
};

const inputClass =
  'h-10 w-full rounded-control border-0 bg-slate-100/80 px-3.5 text-sm text-slate-900 outline-none transition focus:bg-white focus:ring-1 focus:ring-blue-500';

const DeviceServiceModal: React.FC<Props> = ({ device, defaultRequest, onClose }) => {
  const context = useDeviceContext(device);
  const availability = useDeviceServiceAvailability(device);
  const assign = useAssignDeviceService();

  const [service, setService] = useState('');
  const [effectiveDate, setEffectiveDate] = useState(today());
  const [notes, setNotes] = useState('');
  const [sourceRequest, setSourceRequest] = useState('');
  const [serial, setSerial] = useState('');
  const [username, setUsername] = useState('');

  useEffect(() => {
    if (!device) return;
    setService('');
    setEffectiveDate(today());
    setNotes('');
    setSourceRequest(defaultRequest ?? '');
    setSerial('');
    setUsername('');
    assign.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [device]);

  const data = context.data;
  // what this machine may be given is a backend reading, never a catalogue filtered here
  const refusal = availability.data?.target_reason ?? null;
  const available = refusal ? [] : (availability.data?.available ?? []);
  const selectedOffer = available.find((item) => item.service_item === service);
  // a machine service is issued against the serial engraved on the machine
  const serialMissing = Boolean(data) && !(data?.device.serial_number ?? '').trim();
  // sold to both, it is also issued against the username of whoever holds the machine
  const usernameMissing =
    selectedOffer?.service_scope === 'Both' &&
    Boolean(data?.device.assigned_client_user) &&
    !(data?.holder_username ?? '').trim();

  const submit = async () => {
    if (!device) return;

    try {
      await assign.mutateAsync({
        device,
        service_item: service,
        effective_date: effectiveDate || undefined,
        notes: notes.trim() || undefined,
        source_request: sourceRequest || undefined,
        serial_number: serialMissing ? serial.trim() : undefined,
        username: usernameMissing ? username.trim() : undefined,
      });
      onClose();
    } catch {
      // surfaced by the error banner below
    }
  };

  return (
    <Modal
      open={Boolean(device)}
      onClose={onClose}
      icon={ShieldCheck}
      tone="emerald"
      title="Add a service to this device"
      subtitle={
        data
          ? `${data.device.hostname}${data.user_name ? ` · held by ${data.user_name}` : ' · unassigned'}`
          : undefined
      }
      widthClass="max-w-2xl"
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
            disabled={!service || assign.isLoading || (serialMissing && !serial.trim()) || (usernameMissing && !username.trim())}
            className="flex min-w-[7rem] items-center justify-center rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {assign.isLoading ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            ) : (
              'Add service'
            )}
          </button>
        </div>
      }
    >
      {context.isLoading && <p className="py-8 text-center text-sm text-slate-500">Loading…</p>}

      {!!context.error && (
        <p className="py-8 text-center text-sm text-red-600">
          {(context.error as Error)?.message || 'Failed to load this device.'}
        </p>
      )}

      {data && (
        <div className="space-y-4">
          {refusal && (
            <div className="flex items-start gap-2.5 rounded-xl bg-amber-50 ring-1 ring-amber-200 p-3">
              <AlertCircle size={16} className="mt-0.5 shrink-0 text-amber-600" />
              <span className="text-sm font-medium text-amber-900">{refusal}</span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel required>Service</FieldLabel>
              <Select
                protect
                searchable
                className="w-full"
                value={service}
                onChange={setService}
                placeholder={
                  available.length ? 'Select a service' : 'No device service left to add'
                }
                options={available.map((item) => ({
                  value: item.service_item,
                  label: item.item_name,
                  description:
                    item.warning ??
                    (item.service_scope === 'Both' ? 'User or device' : 'Billed per device'),
                }))}
              />
            </div>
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

            {serialMissing && (
              <div>
                <FieldLabel required>Serial Number</FieldLabel>
                <input
                  value={serial}
                  onChange={(event) => setSerial(event.target.value)}
                  placeholder="Read it off the machine"
                  aria-label="Serial Number"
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

          <RequestReferenceField
            requests={data.customer_requests}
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

          {assign.error instanceof Error && (
            <div className="flex items-start gap-2.5 rounded-xl bg-red-50 ring-1 ring-red-100 p-3">
              <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-600" />
              <span className="text-sm font-medium text-red-700">{assign.error.message}</span>
            </div>
          )}
        </div>
      )}
    </Modal>
  );
};

export default DeviceServiceModal;

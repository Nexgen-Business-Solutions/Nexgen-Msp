import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowUpRight, Laptop, TriangleAlert } from 'lucide-react';
import Modal from '@/shared/components/Modal';
import InterfaceEditor from '@/shared/components/InterfaceEditor';
import FieldLabel from '@/shared/components/FieldLabel';
import Select from '@/shared/components/Select';
import type { CustomerRequestRef, DeviceInterface } from '@/lib/api/internal';
import { today } from '@/shared/lib/today';
import RequestReferenceField from './RequestReferenceField';
import { useAddDevice, useCustomerRequests } from '../hooks/useUsers';
import {
  useCreateDevice,
  useCustomerDevices,
  useCustomerUsers,
  useDeviceFilterOptions,
  useHandOverDevice,
  useHostnameMatch,
  useSerialMatch,
} from '../hooks/useDevices';

type Props = {
  open: boolean;
  /** The person the machine goes to. Left out, the customer and the holder are picked here. */
  clientUser?: string;
  userName?: string;
  customer?: string;
  deviceTypes: string[];
  interfaceTypes: string[];
  requests: CustomerRequestRef[];
  defaultRequest?: string;
  onClose: () => void;
};


const labelClass = 'mb-1.5 block text-xs font-semibold text-slate-700';
const inputClass =
  'h-10 w-full rounded-control border-0 bg-slate-100/80 px-3.5 text-sm text-slate-900 outline-none transition focus:bg-white focus:ring-1 focus:ring-blue-500 placeholder:text-slate-400';

const fmtDate = (value?: string | null) => (value ? String(value).slice(0, 10) : 'N/A');

const AddDeviceModal: React.FC<Props> = ({
  open,
  clientUser = '',
  userName = '',
  customer: givenCustomer = '',
  deviceTypes,
  interfaceTypes,
  requests,
  defaultRequest,
  onClose,
}) => {
  const navigate = useNavigate();
  // opened from the devices list: nobody is named yet, so the customer comes first
  const standalone = !clientUser;
  const [pickedCustomer, setPickedCustomer] = useState('');
  const [holder, setHolder] = useState('');
  const customer = standalone ? pickedCustomer : givenCustomer;
  const customerOptions = useDeviceFilterOptions();
  const people = useCustomerUsers(standalone && open ? pickedCustomer : null);
  const customerRequests = useCustomerRequests(standalone && open ? pickedCustomer : null);
  const create = useCreateDevice();
  const add = useAddDevice(clientUser);
  const handOver = useHandOverDevice();

  const [mode, setMode] = useState<'new' | 'existing'>('new');
  const [existing, setExisting] = useState('');
  const [handOverDate, setHandOverDate] = useState(today());
  const [handOverNote, setHandOverNote] = useState('');

  // a request line may be settled with a machine this person already holds
  const fleet = useCustomerDevices(open ? customer : null, clientUser);
  const [hostname, setHostname] = useState('');
  const [deviceType, setDeviceType] = useState('');
  const [serial, setSerial] = useState('');
  const [assignedDate, setAssignedDate] = useState(today());
  const [sourceRequest, setSourceRequest] = useState('');
  const [manufacturer, setManufacturer] = useState('');
  const [model, setModel] = useState('');
  const [operatingSystem, setOperatingSystem] = useState('');
  const [interfaces, setInterfaces] = useState<DeviceInterface[]>([
    { interface_type: 'Wi-Fi', mac_address: '' },
    { interface_type: 'LAN', mac_address: '' },
  ]);

  useEffect(() => {
    if (!open) return;
    setMode('new');
    setExisting('');
    setHandOverDate(today());
    setHandOverNote('');
    handOver.reset();
    setHostname('');
    setDeviceType('');
    setSerial('');
    setAssignedDate(today());
    setSourceRequest(defaultRequest ?? '');
    setManufacturer('');
    setModel('');
    setOperatingSystem('');
    setPickedCustomer('');
    setHolder('');
    create.reset();
    setInterfaces([
      { interface_type: 'Wi-Fi', mac_address: '' },
      { interface_type: 'LAN', mac_address: '' },
    ]);
    add.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  // asked while the name is being typed, so a name already taken is a machine to open
  // rather than a refusal thrown back after the form is filled in
  const clash = useHostnameMatch(open && mode === 'new' ? customer : null, hostname.trim());
  const taken = clash.data?.name ? clash.data : null;

  // the serial number is what identifies the machine, so it is required and cannot be shared
  const serialClash = useSerialMatch(open && mode === 'new' ? serial.trim() : undefined);
  const serialTaken = serialClash.data?.name ? serialClash.data : null;

  const chosen = (fleet.data ?? []).find((item) => item.name === existing) ?? null;

  const openDevice = (name: string) => {
    onClose();
    navigate(`/msp/devices/${name}`);
  };

  const handOverExisting = async () => {
    try {
      await handOver.mutateAsync({
        device: existing,
        client_user: clientUser,
        on_date: handOverDate,
        note: handOverNote.trim() || undefined,
      });
      onClose();
    } catch {
      // surfaced by the error banner below
    }
  };

  // what the case says about the machine, whichever way it is registered
  const hardware = {
    manufacturer: manufacturer.trim() || undefined,
    model: model.trim() || undefined,
    operating_system: operatingSystem.trim() || undefined,
  };

  const submit = async () => {
    try {
      if (standalone) {
        await create.mutateAsync({
          customer: pickedCustomer,
          hostname: hostname.trim(),
          device_type: deviceType || undefined,
          serial_number: serial.trim() || undefined,
          assigned_client_user: holder || undefined,
          assigned_date: assignedDate || undefined,
          interfaces: interfaces.filter((item) => item.mac_address.trim()),
          source_request: sourceRequest || undefined,
          ...hardware,
        });
        onClose();
        return;
      }
      await add.mutateAsync({
        client_user: clientUser,
        hostname: hostname.trim(),
        device_type: deviceType || undefined,
        serial_number: serial.trim() || undefined,
        assigned_date: assignedDate || undefined,
        interfaces: interfaces.filter((item) => item.mac_address.trim()),
        source_request: sourceRequest || undefined,
        ...hardware,
      });

      onClose();
    } catch {
      // surfaced by the mutation error banner above
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      icon={Laptop}
      tone="indigo"
      title={standalone ? 'New device' : 'Add a device'}
      subtitle={
        standalone
          ? 'Register a machine for a customer. Leave the holder empty to keep it in stock.'
          : mode === 'new'
          ? `Register hardware for ${userName}. Services are attached separately, through a request.`
          : `Hand a machine this customer already owns over to ${userName}. Its services follow it.`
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
            onClick={mode === 'new' ? submit : handOverExisting}
            disabled={
              mode === 'new'
                ? !hostname.trim() ||
                  !serial.trim() ||
                  (standalone && !pickedCustomer) ||
                  Boolean(serialTaken) ||
                  add.isLoading ||
                  create.isLoading
                : !existing ||
                  !handOverDate ||
                  handOver.isLoading
            }
            className="flex min-w-[7rem] items-center justify-center rounded-control bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {add.isLoading || create.isLoading || handOver.isLoading ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            ) : mode === 'new' ? (
              'Add device'
            ) : chosen?.assigned_client_user === clientUser ? (
              'Use this device'
            ) : (
              'Hand it over'
            )}
          </button>
        </div>
      }
    >
      <div className="space-y-5">
        {standalone && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel required>Customer</FieldLabel>
              <Select
                searchable
                className="w-full"
                value={pickedCustomer}
                onChange={(value) => {
                  setPickedCustomer(value);
                  setHolder('');
                  setSourceRequest('');
                }}
                placeholder="Select a customer"
                options={(customerOptions.data?.customers ?? []).map((item) => ({
                  value: item,
                  label: item,
                }))}
              />
            </div>
            <div>
              <FieldLabel>Held by</FieldLabel>
              <Select
                searchable
                className="w-full"
                value={holder}
                onChange={setHolder}
                placeholder={pickedCustomer ? 'Nobody' : 'Pick the customer first'}
                options={[
                  { value: '', label: 'Nobody', description: 'Keep it in stock' },
                  ...(people.data ?? []).map((item) => ({
                    value: item.name,
                    label: item.full_name,
                    description: item.department ?? undefined,
                  })),
                ]}
              />
            </div>
          </div>
        )}

        {!standalone && (
        <div className="inline-flex rounded-xl bg-slate-100 p-1 ring-1 ring-slate-200/70">
          <button
            type="button"
            onClick={() => setMode('new')}
            className={`rounded-control px-3.5 py-2.5 text-xs font-semibold transition-all ${
              mode === 'new' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
            }`}
          >
            Register new Device
          </button>
          <button
            type="button"
            onClick={() => setMode('existing')}
            className={`rounded-control px-3.5 py-2.5 text-xs font-semibold transition-all ${
              mode === 'existing' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
            }`}
          >
            Use existing stock Device
          </button>
        </div>
        )}

        {mode === 'existing' && (
          <div className="space-y-4">
            <div>
              <FieldLabel required>Which machine</FieldLabel>
              <Select
                searchable
                className="w-full"
                value={existing}
                onChange={setExisting}
                placeholder={
                  (fleet.data ?? []).length
                    ? 'Search a hostname or a serial'
                    : 'This customer has no other device'
                }
                options={(fleet.data ?? []).map((item) => ({
                  value: item.name,
                  label: item.hostname,
                  description: [
                    item.serial_number,
                    item.holder_name ? `held by ${item.holder_name}` : 'held by nobody',
                    item.status !== 'Active' ? item.status.toLowerCase() : null,
                  ]
                    .filter(Boolean)
                    .join(' · '),
                }))}
              />
            </div>

            {chosen && (
              <div className="rounded-xl bg-slate-50/70 ring-1 ring-slate-200/60 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-slate-900">{chosen.hostname}</p>
                  <button
                    type="button"
                    onClick={() => openDevice(chosen.name)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 transition-colors hover:text-blue-700"
                  >
                    Open its page
                    <ArrowUpRight size={13} />
                  </button>
                </div>
                <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-2 text-xs">
                  <div>
                    <dt className="text-slate-400">Held by</dt>
                    <dd className="mt-0.5 text-slate-700">
                      {chosen.holder_name ?? 'Nobody'}
                      {chosen.holder_status && chosen.holder_status !== 'Active' && (
                        <span className="ml-1.5 rounded-full bg-amber-100 px-1.5 py-0.5 font-semibold text-amber-700">
                          {chosen.holder_status.toUpperCase()}
                        </span>
                      )}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Since</dt>
                    <dd className="mt-0.5 text-slate-700">{fmtDate(chosen.held_since)}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Type</dt>
                    <dd className="mt-0.5 text-slate-700">{chosen.device_type ?? 'N/A'}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Status</dt>
                    <dd className="mt-0.5 text-slate-700">{chosen.status}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Serial number</dt>
                    <dd className="mt-0.5 text-slate-700">{chosen.serial_number ?? 'N/A'}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Open services</dt>
                    <dd className="mt-0.5 text-slate-700">
                      {chosen.open_services} — they follow the machine
                    </dd>
                  </div>
                  {chosen.interfaces.length > 0 && (
                    <div className="col-span-2">
                      <dt className="text-slate-400">MAC</dt>
                      <dd className="mt-0.5 font-mono text-slate-700">
                        {chosen.interfaces.map((row) => row.mac_address).join(' · ')}
                      </dd>
                    </div>
                  )}
                </dl>
              </div>
            )}

            <div>
              <FieldLabel required>Hand-over date</FieldLabel>
              <input
                type="date"
                value={handOverDate}
                max={today()}
                onChange={(event) => setHandOverDate(event.target.value)}
                className={inputClass}
              />
              <p className="mt-1.5 text-xs text-slate-400">
                Today by default. Set it back if it changed hands earlier.
              </p>
            </div>

            <div>
              <span className={labelClass}>Internal note</span>
              <textarea
                rows={2}
                value={handOverNote}
                onChange={(event) => setHandOverNote(event.target.value)}
                placeholder="Why it changed hands — kept for Nexgen, not shown to the customer."
                className="w-full resize-y py-3 leading-relaxed placeholder:text-slate-400 rounded-xl border-0 bg-slate-100/80 px-3.5 text-sm text-slate-900 outline-none transition focus:bg-white focus:ring-1 focus:ring-blue-500"
              />
            </div>

            {handOver.error instanceof Error && (
              <div className="flex items-start gap-2.5 rounded-xl bg-red-50 ring-1 ring-red-100 p-3">
                <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-600" />
                <span className="text-sm font-medium text-red-700">
                  {(handOver.error as Error).message}
                </span>
              </div>
            )}
          </div>
        )}

        {mode === 'new' && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <FieldLabel required>Hostname</FieldLabel>
            <input
              type="text"
              value={hostname}
              onChange={(event) => setHostname(event.target.value)}
              placeholder="SN-HYS-JDUPONT"
              aria-label="Hostname"
              className={`${inputClass} uppercase`}
            />
            {taken && (
              <div className="mt-2 rounded-xl bg-amber-50 ring-1 ring-amber-200 p-2.5">
                <p className="text-xs text-amber-800">
                  <span className="font-semibold">{taken.hostname}</span> is already exist and taken —{' '}
                  {taken.same_customer
                    ? taken.holder_name
                      ? `held by ${taken.holder_name} since ${fmtDate(taken.held_since)}`
                      : 'held by nobody'
                    : `it belongs to ${taken.customer}`}
                  {taken.status !== 'Active' ? ` · ${taken.status.toLowerCase()}` : ''}. You may
                  still register another machine with this Hostname, but need unique serial number.
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => openDevice(taken.name)}
                    className="inline-flex items-center gap-1 rounded-control bg-white px-3 py-2 text-xs font-semibold text-amber-800 ring-1 ring-amber-300 transition-colors hover:bg-amber-100"
                  >
                    Open it
                    <ArrowUpRight size={13} />
                  </button>
                  {taken.same_customer && !standalone && (
                    <button
                      type="button"
                      onClick={() => {
                        setMode('existing');
                        setExisting(taken.name);
                      }}
                      className="inline-flex items-center gap-1 rounded-control bg-white px-3 py-2 text-xs font-semibold text-amber-800 ring-1 ring-amber-300 transition-colors hover:bg-amber-100"
                    >
                      <TriangleAlert size={13} />
                      Pick it and hand it to {userName}
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
          <div>
            <span className={labelClass}>Device type</span>
            <Select
              className="w-full"
              value={deviceType}
              onChange={setDeviceType}
              placeholder="Select a type"
              options={deviceTypes.map((type) => ({ value: type, label: type }))}
            />
          </div>
          <div>
            <FieldLabel required>Serial number</FieldLabel>
            <input
              type="text"
              value={serial}
              onChange={(event) => setSerial(event.target.value)}
              placeholder="What is engraved on the case"
              aria-label="Serial number"
              className={inputClass}
            />
            {serialTaken && (
              <div className="mt-2 rounded-xl bg-red-50 ring-1 ring-red-200 p-2.5">
                <p className="text-xs text-red-700">
                  This serial number is already on{' '}
                  <span className="font-semibold">{serialTaken.hostname}</span> (
                  {serialTaken.customer}
                  {serialTaken.holder_name ? `, held by ${serialTaken.holder_name}` : ''}). Two
                  records cannot share it.
                </p>
                <button
                  type="button"
                  onClick={() => openDevice(serialTaken.name)}
                  className="mt-2 inline-flex items-center gap-1 rounded-control bg-white px-3 py-2 text-xs font-semibold text-red-700 ring-1 ring-red-300 transition-colors hover:bg-red-100"
                >
                  Open it
                  <ArrowUpRight size={13} />
                </button>
              </div>
            )}
          </div>
          <div>
            <span className={labelClass}>In service since</span>
            <input
              type="date"
              value={assignedDate}
              onChange={(event) => setAssignedDate(event.target.value)}
              className={inputClass}
            />
          </div>
          <div>
            <span className={labelClass}>Manufacturer</span>
            <input
              type="text"
              value={manufacturer}
              onChange={(event) => setManufacturer(event.target.value)}
              placeholder="Dell, HP, Lenovo…"
              aria-label="Manufacturer"
              className={inputClass}
            />
          </div>
          <div>
            <span className={labelClass}>Model</span>
            <input
              type="text"
              value={model}
              onChange={(event) => setModel(event.target.value)}
              placeholder="What the case says"
              aria-label="Model"
              className={inputClass}
            />
          </div>
          <div className="sm:col-span-2">
            <span className={labelClass}>Operating system</span>
            <input
              type="text"
              value={operatingSystem}
              onChange={(event) => setOperatingSystem(event.target.value)}
              placeholder="Windows 11 Pro"
              aria-label="Operating system"
              className={inputClass}
            />
          </div>
        </div>

        )}

        {mode === 'new' && (
          <InterfaceEditor value={interfaces} onChange={setInterfaces} suggestions={interfaceTypes} />
        )}

        {mode === 'new' && (!standalone || pickedCustomer) && (
          <RequestReferenceField
            requests={standalone ? customerRequests.data ?? [] : requests}
            value={sourceRequest}
            onChange={setSourceRequest}
          />
        )}

        {mode === 'new' && (add.error ?? create.error) instanceof Error && (
          <div className="flex items-start gap-2.5 rounded-xl bg-red-50 ring-1 ring-red-100 p-3">
            <AlertCircle size={16} className="mt-0.5 shrink-0 text-red-600" />
            <span className="text-sm font-medium text-red-700">
              {((add.error ?? create.error) as Error).message}
            </span>
          </div>
        )}
      </div>
    </Modal>
  );
};

export default AddDeviceModal;

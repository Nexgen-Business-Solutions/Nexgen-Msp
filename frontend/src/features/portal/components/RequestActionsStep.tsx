import React, { useMemo, useState } from 'react';
import BusinessText from '@/shared/components/BusinessText';
import { ArrowRightLeft, Info, Laptop, Layers, PackageOpen, Users, X } from 'lucide-react';
import Modal from '@/shared/components/Modal';
import Select from '@/shared/components/Select';
import type {
  RequestedDeviceDraft,
  RequestExclusion,
  RequestOperationDomain,
  RequestOperationOption,
  RequestServiceOption,
  RequestServiceStatusRow,
  RequestSubjectRow,
  RequestTarget,
  SelectableDevice,
} from '@/lib/api/portal';
import { askedAmong, askedFrom, askedIndex, keyOf, machinesAskedFor } from '../askedScope';
import { recall, remember } from '@/shared/lib/openingSelection';
import { machineIdentity } from '@/shared/request';
import RecordLink from '@/shared/components/RecordLink';
import RequestDeviceSummary from './RequestDeviceSummary';
import RequestPersonSummary from './RequestPersonSummary';
import { machinesTaken } from '../machinesTaken';
import { usePortalSummary, useRequestOperations, useRequestScope } from '../hooks/usePortal';
import {
  REVIEW_NEEDED,
  type HolderPerson,
  type NewPersonValues,
  type RequestActionGroup,
  type RequestSubject,
  type ServiceRequestSeed,
  type useRequestBuilder,
} from '../hooks/useRequestBuilder';
import RequestDevicePicker from './RequestDevicePicker';
import RequestNewDeviceModal from './RequestNewDeviceModal';
import RequestNewPersonModal from './RequestNewPersonModal';

type Builder = ReturnType<typeof useRequestBuilder>;
type Scope = {
  type: 'All' | 'Department' | 'Person' | 'Company';
  key: string | null;
  label: string;
};
type Machines = {
  deviceTypes: string[];
  subjects: RequestSubject[];
  known: RequestedDeviceDraft[];
};

const quietBtn =
  'rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50';
const primaryBtn =
  'rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60';
const quickBtn =
  'rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 transition-colors hover:bg-slate-50';
const quickPrimary =
  'rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1.5 text-[11px] font-semibold text-blue-700 transition-colors hover:bg-blue-100';

const ACTION_TONE: Record<string, string> = {
  'service.add':
    'border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 focus-visible:ring-blue-500',
  'service.suspend':
    'border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100 focus-visible:ring-amber-500',
  'service.resume':
    'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 focus-visible:ring-emerald-500',
  'service.end':
    'border-red-200 bg-red-50 text-red-700 hover:bg-red-100 focus-visible:ring-red-500',
};

const actionBtn = (code: string) =>
  `shrink-0 whitespace-nowrap rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 ${
    ACTION_TONE[code] ??
    'border-slate-200 bg-white text-slate-700 hover:bg-slate-50 focus-visible:ring-slate-400'
  }`;

const STATUS_TONE: Record<RequestServiceStatusRow['status'], string> = {
  Active: 'bg-emerald-50 text-emerald-700',
  'Pending Setup': 'bg-blue-50 text-blue-700',
  Suspended: 'bg-amber-50 text-amber-800',
  Ended: 'bg-red-50 text-red-700',
  'Not subscribed': 'bg-slate-100 text-slate-600',
  'No device': 'bg-slate-100 text-slate-600',
};

const CHANGED_SCOPE =
  'The people in this scope changed after this action was added. Review its impact before submitting.';

const Th: React.FC<{ children?: React.ReactNode; align?: 'left' | 'right' }> = ({
  children,
  align = 'left',
}) => (
  <th
    className={`whitespace-nowrap px-3 py-2 text-[10px] font-semibold uppercase tracking-wider text-slate-500 ${
      align === 'right' ? 'text-right' : 'text-left'
    }`}
  >
    {children}
  </th>
);

const NewDeviceBadge = () => (
  <span className="ml-1.5 rounded-full border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[9px] font-bold text-amber-700">
    NEW DEVICE
  </span>
);

const intendedFor = (device: RequestedDeviceDraft, subject?: RequestSubject) =>
  Boolean(subject) &&
  (device.intended_holder_subject_key === subject?.key ||
    Boolean(subject?.clientUser && device.intended_holder_client_user === subject.clientUser));

const holderValueOf = (subject?: RequestSubject) =>
  !subject ? '' : subject.kind === 'new' ? `subject:${subject.key}` : `cu:${subject.clientUser}`;

const onRequestedDevice = (target: RequestTarget, device: RequestedDeviceDraft): RequestTarget => ({
  ...target,
  target_scope: 'Device',
  managed_device: null,
  device_requirement_key: device.device_requirement_key,
  requested_device: device.requested_device ?? null,
  device_label: device.display_label,
  device_serial_number: device.serial_number ?? null,
});

const futurePeopleOf = (subjects: RequestSubject[]) =>
  subjects
    .filter((subject) => subject.kind === 'new')
    .map((subject) => ({ key: subject.key, fullName: subject.fullName ?? '' }));

const usePendingDevices = () => {
  const [devices, setDevices] = useState<RequestedDeviceDraft[]>([]);
  const [holders, setHolders] = useState<HolderPerson[]>([]);

  const add = (device: RequestedDeviceDraft, holder: HolderPerson | null) => {
    setDevices((current) => [...current, device]);
    if (holder) setHolders((current) => [...current, holder]);
  };

  const usedBy = (targets: RequestTarget[]) =>
    devices.filter((device) =>
      targets.some((target) => target.device_requirement_key === device.device_requirement_key)
    );

  return { devices, holders, add, usedBy };
};

const MachineSlot: React.FC<{
  person: string;
  choices: RequestedDeviceDraft[];
  onUse: (device: RequestedDeviceDraft) => void;
  onNew: () => void;
}> = ({ person, choices, onUse, onNew }) => (
  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
    {choices.map((device) => (
      <button
        key={device.device_requirement_key}
        type="button"
        onClick={() => onUse(device)}
        aria-label={`Use ${device.display_label} for ${person}`}
        className={quickPrimary}
      >
        Use {device.display_label}
      </button>
    ))}
    <button
      type="button"
      onClick={onNew}
      aria-label={`New device for ${person}`}
      className={quickBtn}
    >
      New device
    </button>
  </div>
);

/** One entry of the left rail: a group of people, or one person. */
const Nav: React.FC<{
  active: boolean;
  title: string;
  hint: string;
  count?: number;
  badge?: boolean;
  onClick: () => void;
}> = ({ active, title, hint, count, badge, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    aria-current={active ? 'true' : undefined}
    className={`mx-2 flex w-[calc(100%-1rem)] items-center justify-between gap-2 rounded-lg border px-3 py-2.5 text-left transition-colors ${
      active
        ? 'border-blue-200 bg-blue-50'
        : 'border-transparent bg-white hover:bg-slate-50'
    }`}
  >
    <span className="min-w-0">
      <span className="flex items-center gap-1.5">
        <span className="block truncate text-xs font-semibold text-slate-900">{title}</span>
        {badge && (
          <span className="rounded-full border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[9px] font-bold text-amber-700">
            NEW
          </span>
        )}
      </span>
      <span className="mt-0.5 block truncate text-[10px] text-slate-500">{hint}</span>
    </span>
    {count !== undefined && (
      <span className="shrink-0 rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
        {count}
      </span>
    )}
  </button>
);

/** The exact impact of one grouped service action, target by target. */
const ServiceImpact: React.FC<{
  option: RequestOperationOption;
  scope: Scope;
  selectedSubjectCount: number;
  serviceItem: string;
  asked: Set<string>;
  machines: Machines;
  onClose: () => void;
  onAdd: (
    targets: RequestTarget[],
    exclusions: RequestExclusion[],
    devices: RequestedDeviceDraft[],
    holders: HolderPerson[]
  ) => void;
}> = ({ option, scope, selectedSubjectCount, serviceItem, asked, machines, onClose, onAdd }) => {
  // what this request already asks for is unticked and locked: asking twice is one line, not two
  const [kept, setKept] = useState(
    () => new Set(option.targets.map(keyOf).filter((key) => !asked.has(key)))
  );
  const [attached, setAttached] = useState<Record<string, string>>({});
  const [creatingFor, setCreatingFor] = useState<string | null>(null);
  const pending = usePendingDevices();
  const devices = [...machines.known, ...pending.devices];
  const subjectOf = (key: string) => machines.subjects.find((subject) => subject.key === key);

  const rows = [
    ...option.targets.map((target) => ({
      base: target as RequestTarget | null,
      exclusion: null as RequestExclusion | null,
      machineless: false,
      subjectKey: target.subject_key,
    })),
    ...option.exclusions.map((exclusion) => ({
      base: null as RequestTarget | null,
      exclusion,
      machineless: exclusion.reason_code === 'NO_CURRENT_DEVICE',
      subjectKey: exclusion.subject_key,
    })),
  ];

  const settle = (
    row: (typeof rows)[number],
    device = devices.find((entry) => entry.device_requirement_key === attached[row.subjectKey])
  ) => {
    if (!row.machineless) return row.base;
    if (!device) return null;

    const subject = subjectOf(row.subjectKey);
    const base: RequestTarget = row.base ?? {
      subject_key: row.subjectKey,
      client_user: row.exclusion?.client_user ?? null,
      requested_client_user: subject?.requestedClientUser ?? null,
      full_name: row.exclusion?.full_name ?? '',
      department: subject?.department ?? null,
      target_scope: 'Device',
      managed_device: null,
      device_label: null,
      source_service_assignment: null,
    };

    return onRequestedDevice(base, device);
  };

  const attach = (subjectKey: string, device: RequestedDeviceDraft) => {
    setAttached((current) => ({ ...current, [subjectKey]: device.device_requirement_key }));

    const row = rows.find((entry) => entry.machineless && entry.subjectKey === subjectKey);
    const target = row && settle(row, device);

    if (target && !asked.has(keyOf(target))) {
      setKept((current) => new Set(current).add(keyOf(target)));
    }
  };

  const settled = rows.map((row) => ({ row, target: settle(row) }));

  return (
    <>
      <Modal
        open
        onClose={onClose}
        icon={Layers}
        title={option.operation_label_snapshot}
        subtitle={`${option.applicable_subject_count} of ${selectedSubjectCount} people are applicable.`}
        widthClass="max-w-3xl"
        footer={
          <div className="flex items-center justify-end gap-2">
            <button type="button" onClick={onClose} className={quietBtn}>
              Cancel
            </button>
            <button
              type="button"
              disabled={kept.size === 0}
              onClick={() => {
                const targets = settled
                  .map((entry) => entry.target)
                  .filter((target): target is RequestTarget =>
                    Boolean(target && kept.has(keyOf(target)))
                  );
                const exclusions = settled
                  .filter((entry) => entry.row.exclusion && !entry.target)
                  .map((entry) => entry.row.exclusion as RequestExclusion);

                onAdd(targets, exclusions, pending.usedBy(targets), pending.holders);
              }}
              className={primaryBtn}
            >
              Add action
            </button>
          </div>
        }
      >
        <div className="max-h-96 overflow-auto rounded-lg border border-slate-200">
          <table className="w-full">
            <thead className="sticky top-0 bg-slate-50">
              <tr>
                <Th />
                <Th>Person</Th>
                <Th>Current state</Th>
                <Th>Result</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {settled.map(({ row, target }, index) => {
                const id = target ? keyOf(target) : `x${index}`;
                const name = target?.full_name ?? row.base?.full_name ?? row.exclusion?.full_name ?? '';
                const machine = target ?? row.exclusion;
                const device =
                  machine && machine.device_label
                    ? machineIdentity(
                        { label: machine.device_label, serial_number: machine.device_serial_number },
                        Boolean(target?.device_requirement_key)
                      )
                    : null;
                const subject = subjectOf(row.subjectKey);

                return (
                  <tr key={`${row.subjectKey}|${row.base ? keyOf(row.base) : 'x'}|${index}`}>
                    <td className="px-3 py-2 align-top">
                      <input
                        type="checkbox"
                        aria-label={`Include ${name}`}
                        disabled={!target || asked.has(id)}
                        checked={Boolean(target) && kept.has(id)}
                        onChange={(event) =>
                          setKept((current) => {
                            const next = new Set(current);
                            if (event.target.checked) next.add(id);
                            else next.delete(id);
                            return next;
                          })
                        }
                        className="h-4 w-4 rounded border-slate-300 text-blue-600 disabled:opacity-40"
                      />
                    </td>
                    <td className="px-3 py-2">
                      <span className="text-sm font-medium text-slate-900">{name}</span>
                      {device && <span className="ml-1.5 text-xs text-slate-500">{device}</span>}
                      {target?.device_requirement_key && <NewDeviceBadge />}
                      {row.machineless && !target && (
                        <MachineSlot
                          person={name}
                          choices={devices.filter((entry) => intendedFor(entry, subject))}
                          onUse={(entry) => attach(row.subjectKey, entry)}
                          onNew={() => setCreatingFor(row.subjectKey)}
                        />
                      )}
                    </td>
                    <td className="px-3 py-2 text-sm text-slate-600">
                      {asked.has(id) ? 'already asked in this request' : target?.current_state ?? '—'}
                    </td>
                    <td className="px-3 py-2">
                      {target ? (
                        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                          Will apply
                        </span>
                      ) : (
                        <span
                          title={row.exclusion?.reason ?? 'A Device is needed for this service.'}
                          className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600"
                        >
                          Left unchanged
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <p className="mt-2 text-xs text-slate-500">
          {scope.label} · {serviceItem}
        </p>
      </Modal>

      {creatingFor && (
        <RequestNewDeviceModal
          deviceTypes={machines.deviceTypes}
          futurePeople={futurePeopleOf(machines.subjects)}
          holder={holderValueOf(subjectOf(creatingFor))}
          onClose={() => setCreatingFor(null)}
          onAdd={(device, holder) => {
            pending.add(device, holder);
            attach(creatingFor, device);
            setCreatingFor(null);
          }}
        />
      )}
    </>
  );
};

/** One new holder per Device, and nothing for the Devices left alone. */
const Transfers: React.FC<{
  option: RequestOperationOption;
  subjects: RequestSubject[];
  onClose: () => void;
  onAdd: (targets: RequestTarget[]) => void;
  /** names somebody who does not exist yet, so a machine can be handed to them */
  onNewPerson?: (values: NewPersonValues) => string;
}> = ({ option, subjects, onClose, onAdd, onNewPerson }) => {
  const [holders, setHolders] = useState<Record<string, string>>({});
  const [naming, setNaming] = useState<string | null>(null);
  const chosen = option.targets.filter(
    (target) => holders[target.managed_device ?? ''] && holders[target.managed_device ?? ''] !== ''
  );
  const future = subjects.filter((subject) => subject.kind === 'new');

  const handedTo = (target: RequestTarget): RequestTarget => {
    const value = holders[target.managed_device ?? ''];

    if (!value.startsWith('subject:')) return { ...target, requested_holder: value };

    const subject = future.find((row) => row.key === value.slice(8));
    const next: RequestTarget = {
      ...target,
      requested_holder_subject_key: value.slice(8),
      requested_holder_requested_client_user: subject?.requestedClientUser ?? null,
    };
    delete next.requested_holder;

    return next;
  };

  if (naming && onNewPerson) {
    return (
      <RequestNewPersonModal
        onClose={() => setNaming(null)}
        onAdd={(values) => {
          const key = onNewPerson(values);
          setHolders((current) => ({ ...current, [naming]: `subject:${key}` }));
          setNaming(null);
        }}
      />
    );
  }

  return (
    <Modal
      open
      onClose={onClose}
      icon={ArrowRightLeft}
      title="Configure holder changes"
      subtitle="Define only the new holder that differs for each Device."
      widthClass="max-w-3xl"
      footer={
        <div className="flex items-center justify-end gap-2">
          <button type="button" onClick={onClose} className={quietBtn}>
            Cancel
          </button>
          <button
            type="button"
            disabled={chosen.length === 0}
            onClick={() => onAdd(chosen.map(handedTo))}
            className={primaryBtn}
          >
            Add configured transfers
          </button>
        </div>
      }
    >
      <div className="max-h-96 overflow-auto rounded-lg border border-slate-200">
        <table className="w-full">
          <thead className="sticky top-0 bg-slate-50">
            <tr>
              <Th>Device</Th>
              <Th>Current holder</Th>
              <Th>New holder</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {option.targets.map((target) => (
              <tr key={target.managed_device}>
                <td className="px-3 py-2 text-sm font-medium text-slate-900">
                  {machineIdentity({
                    label: target.device_label,
                    serial_number: target.device_serial_number,
                  })}
                </td>
                <td className="px-3 py-2 text-sm text-slate-600">
                  {target.current_holder_label ?? '—'}
                </td>
                <td className="px-3 py-2">
                  <Select
                    className="w-56"
                    value={holders[target.managed_device ?? ''] ?? ''}
                    onChange={(value) =>
                      setHolders((current) => ({
                        ...current,
                        [target.managed_device ?? '']: value,
                      }))
                    }
                    placeholder="No change"
                    // everybody but whoever holds it today: handing it to its own holder
                    // would be no change at all
                    options={[
                      ...future.map((subject) => ({
                        value: `subject:${subject.key}`,
                        label: subject.fullName || 'New person',
                        description: 'New person in this request',
                      })),
                      ...(option.holder_options ?? [])
                        .filter((holder) => holder.value !== target.current_holder)
                        .map((holder) => ({
                          value: holder.value,
                          label: holder.label,
                          description: holder.description ?? undefined,
                        })),
                    ]}
                  />
                  {onNewPerson && (
                    <button
                      type="button"
                      onClick={() => setNaming(target.managed_device ?? '')}
                      className="mt-1 text-[11px] font-semibold text-blue-600 transition-colors hover:text-blue-700"
                    >
                      New person
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Modal>
  );
};

/** Which of the Devices in scope should go back to stock. */
/** Asking for a machine: the person is the target, and which machine it is may be left open. */
const AssignDevice: React.FC<{
  option: RequestOperationOption;
  asked: Map<string, string[]>;
  machines: Machines;
  holdings: Map<string, string[]>;
  taken: Map<string, string>;
  onClose: () => void;
  onAdd: (targets: RequestTarget[], devices: RequestedDeviceDraft[], holders: HolderPerson[]) => void;
}> = ({ option, asked, machines, holdings, taken, onClose, onAdd }) => {
  const [kept, setKept] = useState(
    () =>
      new Set(
        option.targets.filter((target) => !asked.has(target.subject_key)).map(keyOf)
      )
  );
  const [choice, setChoice] = useState<Record<string, 'stock' | 'new'>>({});
  const [picked, setPicked] = useState<Record<string, SelectableDevice>>({});
  const [attached, setAttached] = useState<Record<string, string>>({});
  const [picking, setPicking] = useState<string | null>(null);
  const [creatingFor, setCreatingFor] = useState<RequestTarget | null>(null);
  const pending = usePendingDevices();
  const devices = [...machines.known, ...pending.devices];
  const subjectOf = (key: string) => machines.subjects.find((subject) => subject.key === key);

  const takenFor = (id: string) => {
    const all = new Map(taken);

    for (const other of option.targets) {
      const key = keyOf(other);

      if (key === id || !kept.has(key)) continue;

      const machine = (choice[key] ?? 'stock') === 'stock' ? picked[key]?.name : attached[key];

      if (machine) all.set(machine, other.full_name);
    }

    return all;
  };

  const settled = (target: RequestTarget): RequestTarget => {
    const id = keyOf(target);
    const how = choice[id] ?? 'stock';

    if (how === 'stock' && picked[id]) {
      const device = picked[id];

      return {
        ...target,
        managed_device: device.name,
        device_label: device.hostname || device.name,
        device_serial_number: device.serial_number,
        current_holder: device.current_holder,
        current_holder_label: device.current_holder_name ?? null,
      };
    }

    const requested = devices.find((entry) => entry.device_requirement_key === attached[id]);

    if (how === 'new' && requested) return onRequestedDevice(target, requested);

    return target;
  };

  return (
    <>
      <Modal
        open
        onClose={onClose}
        icon={Laptop}
        title="Ask for a Device"
        subtitle={`${option.without_device_count ?? 0} of ${option.targets.length} selected hold no Device.`}
        widthClass="max-w-3xl"
        footer={
          <div className="flex items-center justify-end gap-2">
            <button type="button" onClick={onClose} className={quietBtn}>
              Cancel
            </button>
            <button
              type="button"
              disabled={kept.size === 0}
              onClick={() => {
                const targets = option.targets
                  .filter((target) => kept.has(keyOf(target)))
                  .map(settled);

                onAdd(targets, pending.usedBy(targets), pending.holders);
              }}
              className={primaryBtn}
            >
              Add action
            </button>
          </div>
        }
      >
        <p className="mb-3 text-xs text-slate-500">
          Name one the company already has, or describe one that does not exist yet. What you
          describe is not required to be complete.
        </p>

        <div className="max-h-[26rem] overflow-auto rounded-lg border border-slate-200">
          <table className="w-full">
            <thead className="sticky top-0 bg-slate-50">
              <tr>
                <Th />
                <Th>Person</Th>
                <Th>Holds today</Th>
                <Th>Which Device</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {option.targets.map((target) => {
                const id = keyOf(target);
                const how = choice[id] ?? 'stock';
                const on = kept.has(id);
                const already = asked.get(target.subject_key) ?? [];
                const shown = settled(target);
                const subject = subjectOf(target.subject_key);

                return (
                  <tr key={id}>
                    <td className="px-3 py-2 align-top">
                      <input
                        type="checkbox"
                        aria-label={`Include ${target.full_name}`}
                        checked={on}
                        onChange={(event) =>
                          setKept((current) => {
                            const next = new Set(current);
                            if (event.target.checked) next.add(id);
                            else next.delete(id);
                            return next;
                          })
                        }
                        className="mt-1 h-4 w-4 rounded border-slate-300 text-blue-600 disabled:opacity-40"
                      />
                    </td>
                    <td className="px-3 py-2 align-top text-sm font-medium text-slate-900">
                      {target.full_name}
                      {already.length > 0 && (
                        <p className="text-[11px] font-normal text-slate-500">
                          Already asked in this request: {already.join(', ')}
                        </p>
                      )}
                    </td>
                    <td className="px-3 py-2 align-top text-xs text-slate-500">
                      {holdings.get(target.subject_key)?.join(' / ') || 'No Device'}
                    </td>
                    <td className="px-3 py-2 align-top">
                      <Select
                        className="w-full"
                        value={how}
                        onChange={(value) =>
                          setChoice((current) => ({
                            ...current,
                            [id]: value as 'stock' | 'new',
                          }))
                        }
                        options={[
                          { value: 'stock', label: 'One that already exists' },
                          { value: 'new', label: 'A new one' },
                        ]}
                      />

                      {on && how === 'stock' && (
                        <div className="mt-2 flex flex-wrap items-center gap-1.5">
                          {picked[id] && (
                            <span className="text-xs text-slate-700">
                              <span className="font-semibold">
                                {machineIdentity({
                                  label: shown.device_label,
                                  serial_number: shown.device_serial_number,
                                })}
                              </span>
                              {' · '}
                              {picked[id].status}
                              {' · '}
                              {picked[id].current_holder_name ||
                                picked[id].current_holder ||
                                'In stock'}
                            </span>
                          )}
                          <button
                            type="button"
                            onClick={() => setPicking(id)}
                            aria-label={`Choose a Device for ${target.full_name}`}
                            className={quickBtn}
                          >
                            {picked[id] ? 'Change' : 'Choose device'}
                          </button>
                        </div>
                      )}

                      {on && how === 'new' &&
                        (shown.device_requirement_key ? (
                          <p className="mt-2 text-xs font-semibold text-slate-700">
                            {machineIdentity(
                              {
                                label: shown.device_label,
                                serial_number: shown.device_serial_number,
                              },
                              true
                            )}
                            <NewDeviceBadge />
                          </p>
                        ) : (
                          <MachineSlot
                            person={target.full_name}
                            choices={devices.filter(
                              (entry) =>
                                intendedFor(entry, subject) &&
                                !takenFor(id).has(entry.device_requirement_key)
                            )}
                            onUse={(entry) =>
                              setAttached((current) => ({
                                ...current,
                                [id]: entry.device_requirement_key,
                              }))
                            }
                            onNew={() => setCreatingFor(target)}
                          />
                        ))}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Modal>

      {picking && (
        <RequestDevicePicker
          taken={takenFor(picking)}
          onClose={() => setPicking(null)}
          onPick={(device) => {
            setPicked((current) => ({ ...current, [picking]: device }));
            setPicking(null);
          }}
        />
      )}

      {creatingFor && (
        <RequestNewDeviceModal
          deviceTypes={machines.deviceTypes}
          futurePeople={futurePeopleOf(machines.subjects)}
          holder={holderValueOf(subjectOf(creatingFor.subject_key))}
          onClose={() => setCreatingFor(null)}
          onAdd={(device, holder) => {
            pending.add(device, holder);
            setAttached((current) => ({
              ...current,
              [keyOf(creatingFor)]: device.device_requirement_key,
            }));
            setCreatingFor(null);
          }}
        />
      )}
    </>
  );
};

const ReturnToStock: React.FC<{
  option: RequestOperationOption;
  onClose: () => void;
  onAdd: (targets: RequestTarget[]) => void;
}> = ({ option, onClose, onAdd }) => {
  const [kept, setKept] = useState(() => new Set(option.targets.map(keyOf)));

  return (
    <Modal
      open
      onClose={onClose}
      icon={PackageOpen}
      title="Return to stock"
      subtitle={`${option.targets.length} current Device(s) are available in this scope.`}
      widthClass="max-w-2xl"
      footer={
        <div className="flex items-center justify-end gap-2">
          <button type="button" onClick={onClose} className={quietBtn}>
            Cancel
          </button>
          <button
            type="button"
            disabled={kept.size === 0}
            onClick={() => onAdd(option.targets.filter((target) => kept.has(keyOf(target))))}
            className={primaryBtn}
          >
            Add action
          </button>
        </div>
      }
    >
      <div className="max-h-96 overflow-auto rounded-lg border border-slate-200">
        <table className="w-full">
          <thead className="sticky top-0 bg-slate-50">
            <tr>
              <Th />
              <Th>Device</Th>
              <Th>Current holder</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {option.targets.map((target) => {
              const id = keyOf(target);

              return (
                <tr key={id}>
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label={`Include ${target.device_label}`}
                      checked={kept.has(id)}
                      onChange={(event) =>
                        setKept((current) => {
                          const next = new Set(current);
                          if (event.target.checked) next.add(id);
                          else next.delete(id);
                          return next;
                        })
                      }
                      className="h-4 w-4 rounded border-slate-300 text-blue-600"
                    />
                  </td>
                  <td className="px-3 py-2 text-sm font-medium text-slate-900">
                    {machineIdentity({
                      label: target.device_label,
                      serial_number: target.device_serial_number,
                    })}
                  </td>
                  <td className="px-3 py-2 text-sm text-slate-600">
                    {target.current_holder_label ?? '—'}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Modal>
  );
};

const ReviewImpact: React.FC<{
  group: RequestActionGroup;
  option: RequestOperationOption | null;
  loading: boolean;
  onClose: () => void;
  onConfirm: (targets: RequestTarget[], exclusions: RequestExclusion[]) => void;
}> = ({ group, option, loading, onClose, onConfirm }) => {
  const known = new Set(group.targets.map(keyOf));
  const fresh = (option?.targets ?? []).filter((target) => !known.has(keyOf(target)));
  const [kept, setKept] = useState(() => known);
  const rows = [...group.targets, ...fresh];

  return (
    <Modal
      open
      onClose={onClose}
      icon={Layers}
      title={group.operationLabelSnapshot}
      subtitle={CHANGED_SCOPE}
      widthClass="max-w-3xl"
      footer={
        <div className="flex items-center justify-end gap-2">
          <button type="button" onClick={onClose} className={quietBtn}>
            Cancel
          </button>
          <button
            type="button"
            disabled={loading || kept.size === 0}
            onClick={() =>
              onConfirm(
                rows.filter((target) => kept.has(keyOf(target))),
                option?.exclusions ?? group.exclusions
              )
            }
            className={primaryBtn}
          >
            Confirm impact
          </button>
        </div>
      }
    >
      {loading ? (
        <p className="py-8 text-center text-sm text-slate-500">Reading what can be asked…</p>
      ) : (
        <div className="max-h-96 overflow-auto rounded-lg border border-slate-200">
          <table className="w-full">
            <thead className="sticky top-0 bg-slate-50">
              <tr>
                <Th />
                <Th>Person</Th>
                <Th>Current state</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((target) => {
                const id = keyOf(target);
                const added = !known.has(id);

                return (
                  <tr key={id}>
                    <td className="px-3 py-2">
                      <input
                        type="checkbox"
                        aria-label={`Include ${target.full_name}`}
                        disabled={added && group.operationCode === 'device.transfer'}
                        checked={kept.has(id)}
                        onChange={(event) =>
                          setKept((current) => {
                            const next = new Set(current);
                            if (event.target.checked) next.add(id);
                            else next.delete(id);
                            return next;
                          })
                        }
                        className="h-4 w-4 rounded border-slate-300 text-blue-600 disabled:opacity-40"
                      />
                    </td>
                    <td className="px-3 py-2">
                      <span className="text-sm font-medium text-slate-900">{target.full_name}</span>
                      {target.device_label && (
                        <span className="ml-1.5 text-xs text-slate-500">
                          {machineIdentity(
                            {
                              label: target.device_label,
                              serial_number: target.device_serial_number,
                            },
                            Boolean(target.device_requirement_key)
                          )}
                        </span>
                      )}
                      {target.device_requirement_key && <NewDeviceBadge />}
                    </td>
                    <td className="px-3 py-2 text-sm text-slate-600">
                      {added ? 'newly in scope' : target.current_state ?? '—'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Modal>
  );
};

/**
 * What a selection stands for, counted as the server reads it.
 *
 * People, machines and eligible targets are three different numbers: one person may hold two
 * machines, two people may share one, and a machine service reaches machines rather than
 * people. So the people are counted as people, the machines are counted once each by their
 * own key, and how many targets an act reaches stays the server's answer.
 */
const tally = (scoped: RequestSubjectRow[]) => {
  const machines = new Set(scoped.flatMap((row) => row.devices.map((device) => device.name)));
  const people = scoped.filter((row) => row.kind !== 'device');

  return { people: people.length, devices: scoped.length - people.length, machines: machines.size };
};

type Tally = ReturnType<typeof tally>;

const counting = (value: number, one: string, many: string) =>
  `${value} ${value === 1 ? one : many}`;

/** What the excluded have in common, when they have something in common. */
const exclusionNote = (option: RequestOperationOption) => {
  const codes = new Set(option.exclusions.map((row) => row.reason_code));
  const one = codes.size === 1 ? [...codes][0] : null;
  const count = option.excluded_subject_count;

  if (one === 'NO_CURRENT_DEVICE')
    return counting(count, 'person without a linked device', 'people without a linked device');
  if (one === 'ALREADY_ACTIVE') return `${count} already ${count === 1 ? 'has' : 'have'} it`;
  if (one === 'PENDING_CONFLICT') return `${count} already in another request`;

  return `${count} not eligible`;
};

const figureClass = 'rounded-lg border border-slate-200 bg-slate-50/60 px-3 py-2';

const Figure: React.FC<{ label: string; value: number }> = ({ label, value }) => (
  <div className={figureClass}>
    <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{label}</p>
    <p className="mt-0.5 text-sm font-semibold text-slate-900">{value}</p>
  </div>
);

/**
 * Why an act reaches the targets it reaches, before anybody adds it.
 *
 * The numbers on the row raise the question — 24 people, 22 machines — and this answers it
 * from the same server reading the act itself is built on: who it reaches, who it misses and
 * the reason given for each one. Nothing here selects, creates or changes anything; a missing
 * machine is a fact about the Devices page, not something to invent on the way past.
 */
const ActionEligibility: React.FC<{
  option: RequestOperationOption;
  label: string;
  scopeLabel: string;
  counted: Tally;
  deviceScoped: boolean;
  mixedScope?: boolean;
  onClose: () => void;
}> = ({ option, label, scopeLabel, counted, deviceScoped, mixedScope, onClose }) => (
  <Modal
    open
    onClose={onClose}
    icon={Info}
    tone="slate"
    title={
      option.excluded_subject_count > 0
        ? `Why only ${option.applicable_target_count}?`
        : 'Eligibility'
    }
    subtitle={`${option.operation_label} · ${label} · ${scopeLabel}`}
    widthClass="max-w-3xl"
    footer={
      <div className="flex items-center justify-end">
        <button type="button" onClick={onClose} className={primaryBtn}>
          Done
        </button>
      </div>
    }
  >
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <Figure label="People selected" value={counted.people} />
        <Figure label="Linked devices" value={counted.machines} />
        <Figure
          label={mixedScope ? 'Eligible targets' : deviceScoped ? 'Eligible devices' : 'Eligible people'}
          value={option.applicable_target_count}
        />
        <Figure label="Excluded" value={option.excluded_subject_count} />
      </div>

      <div className="overflow-hidden rounded-lg border border-slate-200">
        <table className="w-full">
          <thead className="bg-slate-50">
            <tr>
              <Th>{mixedScope ? 'Eligible target' : deviceScoped ? 'Eligible device' : 'Eligible person'}</Th>
              <Th>Person</Th>
              <Th>Current state</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {option.targets.map((target) => (
              <tr key={keyOf(target)}>
                <td className="px-3 py-2 text-sm font-medium text-slate-900">
                  <BusinessText>{target.device_label
                    ? machineIdentity(
                        {
                          label: target.device_label,
                          serial_number: target.device_serial_number,
                        },
                        Boolean(target.device_requirement_key)
                      )
                    : target.full_name}</BusinessText>
                </td>
                <td className="px-3 py-2 text-sm text-slate-600"><BusinessText>{target.full_name}</BusinessText></td>
                <td className="px-3 py-2 text-sm text-slate-600">{target.current_state ?? '—'}</td>
              </tr>
            ))}

            {option.targets.length === 0 && (
              <tr>
                <td colSpan={3} className="px-3 py-3 text-sm text-slate-500">
                  Nothing in this selection can take this action.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {option.exclusions.length > 0 && (
        <div className="overflow-hidden rounded-lg border border-slate-200">
          <table className="w-full">
            <thead className="bg-slate-50">
              <tr>
                <Th>Excluded</Th>
                <Th>Device</Th>
                <Th>Reason</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {option.exclusions.map((row) => (
                <tr key={`${row.subject_key}|${row.managed_device ?? 'none'}|${row.reason_code}`}>
                  <td className="px-3 py-2 text-sm font-medium text-slate-900"><BusinessText>{row.full_name}</BusinessText></td>
                  <td className="px-3 py-2 text-sm text-slate-600">
                    {row.device_label
                      ? machineIdentity({
                          label: row.device_label,
                          serial_number: row.device_serial_number,
                        })
                      : '—'}
                  </td>
                  <td className="px-3 py-2 text-sm text-slate-600">
                    {row.reason}
                    <span className="ml-1.5 rounded-full bg-slate-100 px-1.5 py-0.5 text-[9px] font-bold text-slate-500">
                      {row.reason_code}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {option.exclusions.some((row) => row.reason_code === 'NO_CURRENT_DEVICE') && (
        <p className="text-[11px] text-slate-500">
          A person with no linked Device is not given one from here. Machines are held and
          handed over on the{' '}
          <a
            href="/msp/devices"
            target="_blank"
            rel="noreferrer"
            className="font-semibold text-blue-700 hover:underline"
          >
            Devices
          </a>{' '}
          page, or asked for with Assign Device.
        </p>
      )}
    </div>
  </Modal>
);

/** The people the current scope stands for, read rather than guessed. */
const ScopePeople: React.FC<{ rows: RequestSubjectRow[]; onClose: () => void }> = ({
  rows,
  onClose,
}) => (
  <Modal
    open
    onClose={onClose}
    icon={Users}
    title="People in scope"
    subtitle={`${rows.length} person(s)`}
    widthClass="max-w-3xl"
    footer={
      <div className="flex items-center justify-end">
        <button type="button" onClick={onClose} className={primaryBtn}>
          Done
        </button>
      </div>
    }
  >
    <div className="max-h-96 overflow-auto rounded-lg border border-slate-200">
      <table className="w-full">
        <thead className="sticky top-0 bg-slate-50">
          <tr>
            <Th>Person</Th>
            <Th>Devices</Th>
            <Th>Current services</Th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row) => (
            <tr key={row.subject_key}>
              <td className="px-3 py-2">
                <p className="text-sm font-medium text-slate-900">{row.full_name}</p>
                <p className="text-[11px] text-slate-500">{row.department || 'No Department'}</p>
              </td>
              <td className="px-3 py-2 text-sm text-slate-600">
                {row.devices.map((device) => machineIdentity(device)).join(' / ') || '—'}
              </td>
              <td className="px-3 py-2 text-sm text-slate-600">
                {row.current_services.map((service) => service.label).join(', ') || '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  </Modal>
);

/**
 * Where one service stands for every target the server read, in three columns.
 *
 * The rows are the server's own reading — excluded and ended targets included — so nothing
 * is filtered or dated here; a person without a device arrives as such and is shown as such.
 */
const ServiceStatus: React.FC<{ card: RequestServiceOption; onClose: () => void }> = ({
  card,
  onClose,
}) => (
  <Modal
    open
    onClose={onClose}
    icon={Info}
    tone="slate"
    title={card.object_label}
    subtitle="Service status"
    widthClass="max-w-3xl"
    scroll={false}
    footer={
      <div className="flex items-center justify-end">
        <button type="button" onClick={onClose} className={primaryBtn}>
          Done
        </button>
      </div>
    }
  >
    {card.service_status_rows.length === 0 ? (
      <p className="p-5 text-center text-sm text-slate-500">
        No target has a status for this service yet.
      </p>
    ) : (
      <div className="max-h-[60vh] overflow-auto">
        <table className="w-full">
          <thead className="sticky top-0 bg-slate-50">
            <tr>
              <Th>Target</Th>
              <Th>Status</Th>
              <Th>Since</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {card.service_status_rows.map((row) => (
              <tr key={`${row.subject_key}|${row.managed_device ?? 'none'}`}>
                <td className="px-3 py-2 text-sm font-medium text-slate-900">
                  {row.managed_device || row.device_label
                    ? machineIdentity({
                        name: row.managed_device,
                        label: row.device_label,
                        serial_number: row.device_serial_number,
                      })
                    : row.full_name}
                </td>
                <td className="px-3 py-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${STATUS_TONE[row.status]}`}
                  >
                    {row.status}
                  </span>
                </td>
                <td className="px-3 py-2 text-sm text-slate-600">{row.status_since ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )}
  </Modal>
);

const optionOf = (group: RequestActionGroup, domains: RequestOperationDomain[]) => {
  for (const domain of domains) {
    if (domain.key === 'Service' && group.domain === 'Service') {
      const card = domain.options.find((entry) => entry.object_key === group.serviceItem);
      const found = card?.actions.find((entry) => entry.operation_code === group.operationCode);

      if (found) return found;
    }
    if (domain.key === 'Device' && group.domain === 'Device') {
      const found = domain.options.find((entry) => entry.operation_code === group.operationCode);

      if (found) return found;
    }
  }

  return null;
};

const EVERYBODY: Scope = { type: 'All', key: null, label: 'All selected' };

const standsIn = (scope: Scope | null, rows: RequestSubjectRow[], onCompany: boolean) => {
  if (!scope) return false;
  if (scope.type === 'Company') return onCompany;
  if (scope.type === 'All') return rows.length > 0;
  if (scope.type === 'Department') return rows.some((row) => row.department === scope.key);

  return rows.some((row) => row.subject_key === scope.key);
};

const openingScope = (
  picked: Scope | null,
  remembered: Scope | null,
  rows: RequestSubjectRow[],
  subjects: RequestSubject[],
  company: { on: boolean; label: string }
): Scope => {
  // the company can be chosen before anything is asked of it, which is how a service
  // only it can hold reaches the request at all. A scope somebody just clicked stands
  if (picked && (picked.type === 'Company' || standsIn(picked, rows, company.on))) return picked;
  if (remembered && standsIn(remembered, rows, company.on)) return remembered;

  const byHand = subjects.some(
    (subject) => !subject.selectionOrigin || subject.selectionOrigin === 'Individual'
  );
  const first = rows[0];

  // a request with nobody in it is about the company, and that is where it opens
  if (!first) return company.on ? { type: 'Company', key: null, label: company.label } : EVERYBODY;
  if (!byHand) return EVERYBODY;

  return { type: 'Person', key: first.subject_key, label: first.full_name || 'New person' };
};

/**
 * What the company itself holds: a retainer, a block of storage, a line.
 *
 * It has no row in the people table and never will, so it is not chosen from the rail like
 * a person: the card stands on its own, and the only thing it asks beyond the act is how
 * much of it — the one number that makes a company line read "5 TB" rather than "1".
 */
const CompanyServices: React.FC<{
  options: RequestServiceOption[];
  askedHere: (
    targets: RequestTarget[],
    operationCode: string,
    serviceItem?: string | null
  ) => number;
  onAdd: (option: RequestOperationOption, card: RequestServiceOption, quantity: number) => void;
  onStatus: (card: RequestServiceOption) => void;
}> = ({ options, askedHere, onAdd, onStatus }) => {
  const [amounts, setAmounts] = useState<Record<string, string>>({});

  return (
    <section className="mb-5">
      <div className="mb-2 flex items-baseline justify-between">
        <p className="text-xs font-semibold text-slate-900">The company itself</p>
        <span className="text-[10px] text-slate-500">Nobody is named on these</span>
      </div>

      <div className="overflow-hidden rounded-lg border border-slate-200">
        <table className="w-full">
          <thead className="bg-slate-50">
            <tr>
              <Th>Service</Th>
              <Th>How much</Th>
              <Th align="right">Available actions</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {options.map((card) => {
              // a service already running starts from what is running, because what is
              // being asked for is the new total and not the difference
              const running = card.current_quantity ?? null;
              const typed = amounts[card.object_key] ?? (running === null ? '1' : String(running));
              const quantity = Number(typed);
              const impossible = !Number.isFinite(quantity) || quantity <= 0;
              const delta = running === null ? null : quantity - running;

              return (
                <tr key={card.object_key}>
                  <td className="px-3 py-2.5 align-middle">
                    <p className="text-sm font-semibold text-slate-900">{card.object_label}</p>
                    <p className="mt-0.5 text-[10px] text-slate-500">
                      {card.current_count ? 'Already held by the company' : 'Billed to the company'}
                    </p>
                  </td>
                  <td className="px-3 py-2.5 align-middle">
                    {running !== null && (
                      <p className="mb-1 text-[11px] text-slate-500">
                        Running {running}
                      </p>
                    )}
                    {card.current_count && running === null ? (
                      <p className="text-[11px] text-slate-500">Already running</p>
                    ) : (
                      <>
                        <input
                          type="number"
                          min="0"
                          step="any"
                          value={typed}
                          aria-label={`How much of ${card.object_label}`}
                          onChange={(event) =>
                            setAmounts((current) => ({
                              ...current,
                              [card.object_key]: event.target.value,
                            }))
                          }
                          className="h-8 w-24 rounded-lg border border-slate-200 px-2 text-sm text-slate-900 outline-none focus:border-blue-500"
                        />
                        {delta === null ? (
                          <p className="mt-0.5 text-[10px] text-slate-500">
                            How many are wanted
                          </p>
                        ) : impossible ? (
                          <p className="mt-0.5 text-[10px] font-semibold text-red-700">
                            Say how much is wanted
                          </p>
                        ) : delta === 0 ? (
                          <p className="mt-0.5 text-[10px] text-slate-500">
                            No change to the quantity
                          </p>
                        ) : (
                          <p className="mt-0.5 text-[10px] font-semibold text-slate-700">
                            {delta > 0 ? 'Increase' : 'Decrease'} by {Math.abs(delta)}
                          </p>
                        )}
                      </>
                    )}
                  </td>
                  <td className="px-3 py-2.5 align-middle">
                    <div className="flex flex-nowrap items-center justify-end gap-1.5 overflow-x-auto max-sm:justify-start">
                      {card.actions.map((action) => {
                        const asked = askedHere(
                          action.targets,
                          action.operation_code,
                          card.object_key
                        );
                        // Suspend, Resume and End are about the whole service, so they are
                        // never sent the number somebody typed: a pause of five terabytes
                        // is a pause of five terabytes
                        const byTheUnit =
                          action.operation_code === 'service.add' ||
                          action.operation_code === 'service.change';
                        const unchanged = action.operation_code === 'service.change' && delta === 0;

                        return (
                          <React.Fragment key={action.operation_code}>
                            {asked > 0 && (
                              <span className="shrink-0 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                                Asked
                              </span>
                            )}
                            <button
                              type="button"
                              disabled={asked > 0 || (byTheUnit && impossible) || unchanged}
                              title={
                                asked > 0
                                  ? 'Already asked for in this request'
                                  : unchanged
                                    ? 'This is the quantity it already runs at'
                                    : undefined
                              }
                              onClick={() => onAdd(action, card, byTheUnit ? quantity : 1)}
                              className={`${actionBtn(
                                action.operation_code
                              )} disabled:cursor-not-allowed disabled:opacity-40`}
                            >
                              {action.operation_label}
                            </button>
                          </React.Fragment>
                        );
                      })}
                      <button
                        type="button"
                        aria-label={`View service status for ${card.object_label}`}
                        title={`See which targets have ${card.object_label} and since when`}
                        onClick={() => onStatus(card)}
                        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-400"
                      >
                        <Info size={14} />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
};

/**
 * What the customer wants done, for everybody at once, one Department, or one person.
 *
 * The rail chooses the scope; the workspace shows only the acts at least one target in that
 * scope can actually use. Nothing here decides eligibility: the server says which targets an
 * act reaches and why it misses the others, and the customer sees that exact list before the
 * action is added.
 */
const RequestActionsStep: React.FC<{ builder: Builder; serviceContext?: ServiceRequestSeed | null }> = ({ builder, serviceContext }) => {
  const [picked, setPicked] = useState<Scope | null>(null);
  const [reading, setReading] = useState(false);
  const [service, setService] = useState<{
    option: RequestOperationOption;
    card: RequestServiceOption;
  } | null>(null);
  const [device, setDevice] = useState<RequestOperationOption | null>(null);
  const [explaining, setExplaining] = useState<{
    option: RequestOperationOption;
    label: string;
    deviceScoped: boolean;
    mixedScope?: boolean;
  } | null>(null);
  const [statusOf, setStatusOf] = useState<RequestServiceOption | null>(null);
  const [reviewing, setReviewing] = useState<string | null>(null);

  const projection = useRequestScope(builder.subjectDrafts);
  const rows = useMemo(() => projection.data?.subjects ?? [], [projection.data]);
  const memory = builder.draft || builder.editing;
  const kept = memory ? `msp.request.scope.${memory}` : null;
  const figures = usePortalSummary();
  const company = figures.data?.customer ?? 'The company itself';
  const scope = useMemo(
    () =>
      openingScope(picked, kept ? recall<Scope>(kept) : null, rows, builder.subjects, {
        on: builder.aboutCompany,
        label: company,
      }),
    [picked, kept, rows, builder.subjects, builder.aboutCompany, company]
  );
  const setScope = (next: Scope) => {
    setPicked(next);
    if (kept) remember(kept, next);
  };

  const scoped = useMemo(() => {
    if (scope.type === 'Person') return rows.filter((row) => row.subject_key === scope.key);
    if (scope.type === 'Department') return rows.filter((row) => row.department === scope.key);

    return rows;
  }, [rows, scope]);

  const operations = useRequestOperations(
    builder.subjectDrafts,
    scoped.map((row) => row.subject_key),
    builder.groupDrafts,
    builder.deviceDrafts,
    builder.editing
  );
  const domains = useMemo(() => operations.data?.domains ?? [], [operations.data]);
  // the company is offered wherever the server has something to sell it, whether or not it
  // was picked in the People step: an act asked here puts it on the request, exactly as
  // asking something of a person does. Routing the offer is the point of the filtering
  const sellsToCompany = domains.some(
    (domain) => domain.key === 'Company' && domain.options.length > 0
  );
  const counted = useMemo(() => tally(scoped), [scoped]);
  const departments = [...new Set(rows.map((row) => row.department).filter(Boolean) as string[])];
  const person = scope.type === 'Person' ? scoped[0] : null;

  const assignOption = domains
    .flatMap((domain) => (domain.key === 'Device' ? domain.options : []))
    .find((option) => option.operation_code === 'device.assign');
  const machines: Machines = {
    deviceTypes: assignOption?.device_types ?? [],
    subjects: builder.subjects,
    known: builder.requestedDevices,
  };
  const reviewed = builder.actionGroups.find((group) => group.groupKey === reviewing) ?? null;

  /**
   * The targets an act already covers in this request.
   *
   * Nothing stopped the same act being added twice for the same person, and the recap then
   * showed it twice — two identical lines for one thing the customer wants once.
   */
  const alreadyAsked = useMemo(() => askedIndex(builder.actionGroups), [builder.actionGroups]);

  const askedHere = (
    targets: RequestTarget[],
    operationCode: string,
    serviceItem?: string | null
  ) => askedAmong(alreadyAsked, targets, operationCode, serviceItem);

  const add = (
    option: RequestOperationOption,
    targets: RequestTarget[],
    exclusions: RequestExclusion[],
    domain: 'Service' | 'Device',
    serviceItem?: string | null,
    devices: RequestedDeviceDraft[] = [],
    holders: HolderPerson[] = []
  ) => {
    builder.addActionGroup(
      {
        operationCode: option.operation_code,
        operationLabelSnapshot: option.operation_label_snapshot,
        domain,
        serviceItem: serviceItem ?? null,
        // the record keeps three provenances and the company is not one of them. What the
        // group is about is read off the scope of its targets, here as everywhere else
        sourceScopeType: scope.type === 'Company' ? 'All' : scope.type,
        sourceScopeKey: scope.type === 'Company' ? null : scope.key,
        sourceScopeLabel: scope.label,
        selectedSubjectCount: scoped.length,
        targets,
        exclusions,
      },
      devices,
      { assignLabel: assignOption?.operation_label_snapshot, holders }
    );
    setService(null);
    setDevice(null);
  };

  const review = (group: RequestActionGroup) => {
    setScope(
      group.targets.some((target) => target.target_scope === 'Customer')
        ? { type: 'Company', key: null, label: company }
        : group.sourceScopeType === 'Department'
          ? {
              type: 'Department',
              key: group.sourceScopeKey ?? null,
              label: group.sourceScopeLabel,
            }
          : { type: 'All', key: null, label: 'All selected' }
    );
    setReviewing(group.groupKey);
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[19rem_minmax(0,1fr)]">
      <aside className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 px-4 py-3">
          <p className="text-xs font-semibold text-slate-900">Apply actions to</p>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Choose a scope. The right side adapts.
          </p>
        </div>

        <div className="pb-2 max-lg:max-h-[60dvh] max-lg:overflow-y-auto">
          {(builder.aboutCompany || sellsToCompany) && (
            <>
              <p className="px-4 pb-1 pt-3 text-[9px] font-bold uppercase tracking-wider text-slate-400">
                Company
              </p>
              <Nav
                active={scope.type === 'Company'}
                title={company}
                hint={builder.aboutCompany ? 'The company itself' : 'Not on the request yet'}
                onClick={() => setScope({ type: 'Company', key: null, label: company })}
              />
            </>
          )}

          {rows.length > 0 && (
            <>
              <p className="px-4 pb-1 pt-3 text-[9px] font-bold uppercase tracking-wider text-slate-400">
                Groups
              </p>
              <Nav
                active={scope.type === 'All'}
                title="All selected"
                hint="Current selection"
                count={rows.length}
                onClick={() => setScope({ type: 'All', key: null, label: 'All selected' })}
              />
              {departments.map((department) => (
                <Nav
                  key={department}
                  active={scope.type === 'Department' && scope.key === department}
                  title={department}
                  hint="Department"
                  count={rows.filter((row) => row.department === department).length}
                  onClick={() =>
                    setScope({ type: 'Department', key: department, label: department })
                  }
                />
              ))}

              <p className="px-4 pb-1 pt-3 text-[9px] font-bold uppercase tracking-wider text-slate-400">
                People
              </p>
            </>
          )}
          {rows.map((row) => (
            <Nav
              key={row.subject_key}
              active={scope.type === 'Person' && scope.key === row.subject_key}
              title={row.full_name || 'New person'}
              hint={
                row.kind === 'device'
                  ? `Device · ${row.current_services.length} current services`
                  : `${row.devices.length} Devices · ${row.current_services.length} current services`
              }
              badge={row.kind === 'new'}
              onClick={() =>
                setScope({
                  type: 'Person',
                  key: row.subject_key,
                  label: row.full_name || 'New person',
                })
              }
            />
          ))}
        </div>
      </aside>

      <main className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-base font-semibold text-slate-900">
              {scope.type === 'Company' ? (
                company
              ) : person ? (
                <RecordLink
                  name={person.kind === 'device' ? person.managed_device : person.client_user}
                  kind={person.kind === 'device' ? 'device' : 'user'}
                >
                  {person.full_name}
                </RecordLink>
              ) : scope.type === 'Department' ? (
                `${scope.label} Department`
              ) : (
                'All selected people'
              )}
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              {scope.type === 'Company'
                ? 'The company itself · no person and no machine is named on these'
                : person
                ? person.kind === 'device'
                  ? `Device · nobody holds it · ${person.current_services.length} current services`
                  : `${person.department || 'No Department'} · ${person.devices.length} Devices · ${person.current_services.length} current services`
                : `${scoped.length} people · actions may apply to all or only part of this ${
                    scope.type === 'Department' ? 'group' : 'selection'
                  }.`}
            </p>
          </div>

          {person && person.kind !== 'device' && <RequestPersonSummary person={person} />}
          {person && person.kind === 'device' && <RequestDeviceSummary device={person} />}

          {!person && scope.type !== 'Company' && (
            <button
              type="button"
              onClick={() => setReading(true)}
              className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2.5 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-100"
            >
              View people
            </button>
          )}
        </div>

        <div className="px-5 py-4">
          <div className="mb-4 flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-50/60 px-3 py-2.5">
            <Info size={14} className="mt-0.5 shrink-0 text-slate-400" />
            <div>
              <p className="text-[11px] font-semibold text-slate-900">
                Group actions stay explicit
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                An action appears when at least one target can use it. You review the exact
                impact before adding it; other targets remain unchanged.
              </p>
            </div>
          </div>

          {operations.isLoading && (
            <p className="py-8 text-center text-sm text-slate-500">Reading what can be asked…</p>
          )}

          {serviceContext && !operations.isLoading && !domains.some((domain) => domain.key !== 'Device' && domain.options.some((card) => card.object_key === serviceContext.serviceItem && card.actions.length > 0)) && <p role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">No available operation for <BusinessText>{serviceContext.serviceLabel}</BusinessText> in this selection. Review the selected targets or choose another available service.</p>}

          {domains
            .filter((domain) =>
              // all selected means all of it: the company's own services are offered there
              // beside the people's, each on the only target that can hold it. One person
              // or one department is not the company, and carries none of them
              scope.type === 'Company'
                ? domain.key === 'Company'
                : scope.type === 'All' || domain.key !== 'Company'
            )
            // the company comes first: it is the one target on this card that is not a
            // person, and reading it after the people's services buried it
            .sort((left, right) => (left.key === 'Company' ? -1 : right.key === 'Company' ? 1 : 0))
            .map((domain) =>
            domain.key === 'Company' ? (
              <CompanyServices
                key={domain.key}
                options={[...domain.options].sort((left, right) => Number(right.object_key === serviceContext?.serviceItem) - Number(left.object_key === serviceContext?.serviceItem))}
                askedHere={askedHere}
                onStatus={setStatusOf}
                onAdd={(option, card, quantity) =>
                  add(
                    option,
                    option.targets.map((target) => ({ ...target, requested_quantity: quantity })),
                    option.exclusions,
                    // the group is a service group like any other: what makes it the
                    // company's is the scope of its target, which is where it is read from
                    'Service',
                    card.object_key
                  )
                }
              />
            ) : domain.key === 'Service' ? (
              <section key={domain.key} className="mb-5">
                <div className="mb-2 flex items-baseline justify-between">
                  <p className="text-xs font-semibold text-slate-900">{domain.label}</p>
                  <span className="text-[10px] text-slate-500">Current + requestable</span>
                </div>

                <div className="overflow-hidden rounded-lg border border-slate-200">
                  <table className="w-full">
                    <thead className="bg-slate-50">
                      <tr>
                        <Th>Service</Th>
                        <Th>Coverage</Th>
                        <Th align="right">Available actions</Th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {[...domain.options].sort((left, right) => Number(right.object_key === serviceContext?.serviceItem) - Number(left.object_key === serviceContext?.serviceItem)).map((card) => (
                        <tr key={card.object_key} className={card.object_key === serviceContext?.serviceItem ? 'bg-blue-50/50' : undefined}>
                          <td className="px-3 py-2.5 align-middle">
                            <p className="text-sm font-semibold text-slate-900">
                              <BusinessText>{card.object_label}</BusinessText>
                            </p>
                            <p className="mt-0.5 text-[10px] text-slate-500">MSP service</p>
                          </td>
                          <td className="px-3 py-2.5 align-middle">
                            <div className="flex items-center gap-2">
                              <p className="text-xs font-semibold text-slate-900">
                                {card.current_count} current · {card.without_count} without
                              </p>
                              <span className="shrink-0 rounded-full bg-blue-50 px-1.5 py-0.5 text-[9px] font-bold text-blue-700">
                                {card.service_scope}
                              </span>
                            </div>
                            <p className="mt-0.5 text-[10px] text-slate-500">
                              {counting(counted.people, 'person', 'people')} selected
                              {card.service_scope !== 'User' &&
                                ` · ${counting(counted.machines, 'linked device', 'linked devices')}`}
                            </p>
                          </td>
                          <td className="px-3 py-2.5 align-middle">
                            <div className="flex flex-nowrap items-center justify-end gap-1.5 overflow-x-auto max-sm:justify-start">
                              {card.actions.map((action) => {
                                const here = askedHere(
                                  action.targets,
                                  action.operation_code,
                                  card.object_key
                                );
                                const left = action.targets.length - here;
                                const all = here > 0 && left === 0;

                                return (
                                  <React.Fragment key={action.operation_code}>
                                    {here > 0 && (
                                      <span className="shrink-0 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                                        {all ? 'Asked' : `${here} asked`}
                                      </span>
                                    )}
                                    <button
                                      type="button"
                                      disabled={all || operations.isPreviousData}
                                      title={all ? 'Already asked for in this request' : undefined}
                                      onClick={() => setService({ option: action, card })}
                                      className={`${actionBtn(
                                        action.operation_code
                                      )} disabled:cursor-not-allowed disabled:opacity-40`}
                                    >
                                      {action.operation_label}
                                      {action.applicable_target_count > 0 &&
                                        ` · ${all ? action.applicable_target_count : left}`}
                                    </button>
                                  </React.Fragment>
                                );
                              })}
                              <button
                                type="button"
                                aria-label={`View service status for ${card.object_label}`}
                                title={`See which targets have ${card.object_label} and since when`}
                                onClick={() => setStatusOf(card)}
                                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-400"
                              >
                                <Info size={14} />
                              </button>
                            </div>
                            <div className="mt-1 flex flex-wrap justify-end gap-x-3 gap-y-1 text-[10px] text-slate-600 max-sm:justify-start">
                              {card.actions.map((action) => (
                                <p key={action.operation_code}>
                                  {action.operation_label}: {action.excluded_subject_count > 0 &&
                                    <>{exclusionNote(action)} — </>}
                                  <button
                                    type="button"
                                    disabled={operations.isPreviousData}
                                    aria-label={`${action.operation_label} ${card.object_label}: ${action.excluded_subject_count > 0 ? `Why only ${action.applicable_target_count}?` : 'View eligibility'}`}
                                    onClick={() => setExplaining({
                                      option: action,
                                      label: card.object_label,
                                      deviceScoped: card.service_scope === 'Device',
                                      mixedScope: card.service_scope === 'Both',
                                    })}
                                    className="font-semibold text-blue-700 hover:underline disabled:cursor-wait disabled:opacity-50"
                                  >
                                    {action.excluded_subject_count > 0
                                      ? `Why only ${action.applicable_target_count}?`
                                      : 'View eligibility'}
                                  </button>
                                </p>
                              ))}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : (
              <section key={domain.key} className="mb-5">
                <div className="mb-2 flex items-baseline justify-between">
                  <p className="text-xs font-semibold text-slate-900">{domain.label}</p>
                  <span className="text-[10px] text-slate-500">Real Device state</span>
                </div>

                <div className="overflow-hidden rounded-lg border border-slate-200">
                  <table className="w-full">
                    <thead className="bg-slate-50">
                      <tr>
                        <Th>Operation</Th>
                        <Th>Scope</Th>
                        <Th align="right">Action</Th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {domain.options.map((option) => (
                        <tr key={option.operation_code}>
                          <td className="px-3 py-2.5 align-middle">
                            <p className="text-sm font-semibold text-slate-900">
                              {option.operation_label}
                            </p>
                            <p className="mt-0.5 text-[10px] text-slate-500">
                              {option.operation_code === 'device.transfer'
                                ? 'Transfer current Devices to another holder'
                                : option.operation_code === 'device.assign'
                                  ? 'Give a Device: one on file, a new one, or our choice'
                                  : 'Take current Devices back into stock'}
                            </p>
                          </td>
                          <td className="px-3 py-2.5 align-middle">
                            <div className="flex items-center gap-2">
                              <p className="text-xs font-semibold text-slate-900">
                                {option.operation_code === 'device.assign'
                                  ? `${option.without_device_count ?? 0} without a Device`
                                  : `${option.device_count} Device(s)`}
                              </p>
                              <span className="shrink-0 rounded-full bg-blue-50 px-1.5 py-0.5 text-[9px] font-bold text-blue-700">
                                {option.applicable_subject_count} people
                              </span>
                            </div>
                            <p className="mt-0.5 text-[10px] text-slate-500">
                              Only what you configure creates request lines
                            </p>
                          </td>
                          <td className="px-3 py-2.5 align-middle">
                            <div className="flex items-center justify-end gap-1.5">
                              {askedHere(option.targets, option.operation_code) > 0 && (
                                <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                                  {askedHere(option.targets, option.operation_code)} asked
                                </span>
                              )}
                              <button
                                type="button"
                                disabled={operations.isPreviousData}
                                onClick={() => setDevice(option)}
                                className={
                                  option.operation_code === 'device.transfer' ||
                                  option.operation_code === 'device.assign'
                                    ? quickPrimary
                                    : quickBtn
                                }
                              >
                                {option.operation_code === 'device.transfer'
                                  ? 'Configure transfers'
                                  : option.operation_code === 'device.assign'
                                    ? 'Ask for a Device'
                                    : 'Review Devices'}
                              </button>
                            </div>
                            <p className="mt-1 text-right text-[10px] text-slate-500">
                              {option.excluded_subject_count > 0 && (
                                <>{exclusionNote(option)} — </>
                              )}
                              <button
                                type="button"
                                title={option.operation_label}
                                onClick={() =>
                                  setExplaining({
                                    option,
                                    label: option.operation_label,
                                    deviceScoped: true,
                                  })
                                }
                                className="font-semibold text-blue-700 hover:underline"
                              >
                                {option.excluded_subject_count > 0
                                  ? `Why only ${option.applicable_target_count}?`
                                  : 'View exclusions'}
                              </button>
                            </p>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )
          )}

          {!operations.isLoading && domains.length === 0 && (
            <p className="py-8 text-center text-sm text-slate-500">
              No action is available for this scope.
            </p>
          )}
        </div>

        <div className="border-t border-slate-100 bg-slate-50/60 px-5 py-3">
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Requested actions
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {builder.actionGroups.map((group) => {
              const stale = builder.needsReview(group);

              return (
                <span
                  key={group.groupKey}
                  data-group={group.groupKey}
                  className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-slate-700"
                >
                  <strong className="font-semibold text-blue-700">
                    {group.operationLabelSnapshot}
                  </strong>
                  · {group.targets.length} target{group.targets.length === 1 ? '' : 's'} ·{' '}
                  {group.sourceScopeLabel}
                  {group.targets.some((target) => target.device_requirement_key) && (
                    <NewDeviceBadge />
                  )}
                  {stale && (
                    <>
                      <span
                        title={CHANGED_SCOPE}
                        className="rounded-full bg-amber-100 px-1.5 py-0.5 text-[9px] font-bold text-amber-800"
                      >
                        Needs review
                      </span>
                      <button
                        type="button"
                        onClick={() => review(group)}
                        className="font-semibold text-amber-800 underline-offset-2 hover:underline"
                      >
                        Review impact
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    aria-label={`Remove ${group.operationLabelSnapshot}`}
                    onClick={() => builder.removeActionGroup(group.groupKey)}
                    className="text-red-600 transition-colors hover:text-red-700"
                  >
                    <X size={12} />
                  </button>
                </span>
              );
            })}

            {builder.actionGroups.length === 0 && (
              <span className="text-[11px] text-slate-500">No action added yet.</span>
            )}
          </div>

          {builder.reviewNeeded && (
            <p className="mt-2 text-[11px] font-medium text-amber-800">{REVIEW_NEEDED}</p>
          )}
        </div>
      </main>

      {reading && <ScopePeople rows={scoped} onClose={() => setReading(false)} />}

      {explaining && (
        <ActionEligibility
          option={explaining.option}
          label={explaining.label}
          scopeLabel={scope.label}
          counted={counted}
          deviceScoped={explaining.deviceScoped}
          mixedScope={explaining.mixedScope}
          onClose={() => setExplaining(null)}
        />
      )}

      {statusOf && <ServiceStatus card={statusOf} onClose={() => setStatusOf(null)} />}

      {service && (
        <ServiceImpact
          option={service.option}
          scope={scope}
          serviceItem={service.card.object_label}
          selectedSubjectCount={scoped.length}
          asked={askedFrom(alreadyAsked, service.option.operation_code, service.card.object_key)}
          machines={machines}
          onClose={() => setService(null)}
          onAdd={(targets, exclusions, devices, holders) =>
            add(
              service.option,
              targets,
              exclusions,
              'Service',
              service.card.object_key,
              devices,
              holders
            )
          }
        />
      )}

      {device &&
        (device.operation_code === 'device.transfer' ? (
          <Transfers
            option={device}
            subjects={builder.subjects}
            onClose={() => setDevice(null)}
            onAdd={(targets) => add(device, targets, device.exclusions, 'Device')}
            onNewPerson={builder.addNewSubject}
          />
        ) : device.operation_code === 'device.assign' ? (
          <AssignDevice
            option={device}
            asked={machinesAskedFor(builder.actionGroups)}
            machines={machines}
            holdings={
              new Map(
                rows.map((row) => [row.subject_key, row.devices.map((held) => machineIdentity(held))])
              )
            }
            taken={machinesTaken(builder.actionGroups, builder.subjects)}
            onClose={() => setDevice(null)}
            onAdd={(targets, devices, holders) =>
              add(device, targets, device.exclusions, 'Device', null, devices, holders)
            }
          />
        ) : (
          <ReturnToStock
            option={device}
            onClose={() => setDevice(null)}
            onAdd={(targets) => add(device, targets, device.exclusions, 'Device')}
          />
        ))}

      {reviewed && (
        <ReviewImpact
          key={`${reviewed.groupKey}|${operations.isFetching ? 'loading' : 'ready'}`}
          group={reviewed}
          option={optionOf(reviewed, domains)}
          loading={operations.isFetching}
          onClose={() => setReviewing(null)}
          onConfirm={(targets, exclusions) => {
            builder.reviewActionGroup(reviewed.groupKey, targets, exclusions);
            setReviewing(null);
          }}
        />
      )}
    </div>
  );
};

export default RequestActionsStep;

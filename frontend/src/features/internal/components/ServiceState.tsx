import React from 'react';
import StatusBadge from '@/shared/components/StatusBadge';
import { today } from '@/shared/lib/today';
import type { ScheduledServiceChange } from '@/lib/api/serviceState';

const CHANGE_LABEL = {
  activate: 'Starts',
  suspend: 'Suspends',
  resume: 'Resumes',
  end: 'Ends',
};

/** The state on the server's as-of day, beside decisions already scheduled for later. */
const ServiceState: React.FC<{
  status: string;
  suspendedFrom?: string | null;
  scheduledChanges?: ScheduledServiceChange[];
}> = ({ status, suspendedFrom, scheduledChanges }) => {
  const from = suspendedFrom ? String(suspendedFrom).slice(0, 10) : null;
  // Compatibility for older read payloads; new payloads carry the complete dated sequence.
  const changes: ScheduledServiceChange[] = scheduledChanges ?? (
    status === 'Suspended' && from && from > today()
      ? [{ action: 'suspend', effective_date: from, status: 'Suspended' }]
      : []
  );
  const scheduledStart = status === 'Pending Setup' && changes.some((change) => change.action === 'activate');
  const current = scheduledChanges === undefined && changes.length > 0 ? 'Active' : status;

  return (
    <span className="inline-flex flex-col items-start gap-0.5">
      <StatusBadge value={scheduledStart ? 'Scheduled' : current} />
      {changes.map((change) => (
        <span key={`${change.action}-${change.effective_date}`} className="text-[10px] text-slate-500">
          {CHANGE_LABEL[change.action]} on {String(change.effective_date).slice(0, 10)}
        </span>
      ))}
    </span>
  );
};

export default ServiceState;

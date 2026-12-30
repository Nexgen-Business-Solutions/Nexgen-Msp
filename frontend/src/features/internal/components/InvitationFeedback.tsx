import { Link } from 'react-router-dom';
import { AlertCircle, CheckCircle2 } from 'lucide-react';
import type { InvitationDelivery } from '@/lib/api/internal';
import BusinessText from '@/shared/components/BusinessText';

const reviewAdvice = 'Review notification history and the email queue before deciding whether to resend.';

/** Queue acceptance is separate from delivery; uncertainty never invites an immediate retry. */
export default function InvitationFeedback({ receipt }: { receipt: InvitationDelivery }) {
  const queued = receipt.state === 'Queued';
  const failed = receipt.state === 'Failed';
  const unknown = !queued && !failed;
  const title = queued ? 'Invitation queued' : failed ? 'Invitation not queued' : 'Invitation delivery unconfirmed';
  const Icon = queued ? CheckCircle2 : AlertCircle;

  return (
    <div role={queued ? 'status' : 'alert'} className={`rounded-lg border p-3 text-sm ${queued
      ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
      : failed ? 'border-red-200 bg-red-50 text-red-800' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
      <p className="flex items-center gap-2 font-semibold"><Icon size={16} />{title}</p>
      <p className="mt-1">Addressed to <BusinessText>{receipt.sent_to}</BusinessText>.</p>
      {queued ? <p className="mt-1">The email queue accepted the password link. Delivery has not been confirmed.</p> : (
        <>
          {receipt.error && <p className="mt-1">{receipt.error}</p>}
          {unknown && (!receipt.error || !receipt.error.includes(reviewAdvice)) && <p className="mt-1">{reviewAdvice}</p>}
          {failed && !receipt.error && <p className="mt-1">Review notification settings before trying again.</p>}
          <Link to="/msp/notifications" className="mt-2 inline-block font-semibold underline">Review notifications</Link>
        </>
      )}
    </div>
  );
}

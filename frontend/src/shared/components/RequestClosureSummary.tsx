import type { RequestClosure } from '@/lib/api/requestClosure';
import BusinessText from './BusinessText';

export default function RequestClosureSummary({ summary }: { summary?: RequestClosure | null }) {
  if (!summary) return null;
  return (
    <section aria-label="Closure and remaining work" className="space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
      <h2 className="font-semibold">Closed with work already performed</h2>
      <p>Closing this request did not undo completed changes. This is not confirmation that every requested action succeeded.</p>
      <p>{summary.performed_work.length} performed operation(s); {summary.prepared_entities.length} prepared person/device record(s).</p>
      {summary.remaining_work.length > 0 && (
        <div>
          <h3 className="font-semibold">Unfinished work at closure</h3>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {summary.remaining_work.map((work) => (
              <li key={work.name}><BusinessText>{work.label}</BusinessText> — {work.status}</li>
            ))}
          </ul>
        </div>
      )}
      {summary.remaining_work_disposition && <p className="whitespace-pre-wrap"><strong>Follow-up:</strong> {summary.remaining_work_disposition}</p>}
      {summary.follow_up_owner_name && <p><strong>Follow-up owner:</strong> <BusinessText>{summary.follow_up_owner_name}</BusinessText></p>}
      {summary.legacy && <p>Historical closure: a follow-up disposition was not recorded. Ask Nexgen to review the remaining work.</p>}
    </section>
  );
}

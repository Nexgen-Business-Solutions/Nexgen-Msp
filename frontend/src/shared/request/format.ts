import { formatDate as dayOf, formatDateTime as momentOf } from '@/shared/lib/formatDate';

// the app's own date wording ("Wed 17 Jun 2026"), with null for "nothing to show" so callers
// can fall back or drop the part from a "by · when" line
export const formatDate = (value?: string | null) => (value ? dayOf(value) : null);

export const formatStamp = (value?: string | null) => {
  if (!value) return null;
  if (!String(value).includes(':')) return formatDate(value);
  return momentOf(value);
};

export type BadgeTone = 'amber' | 'slate' | 'blue' | 'emerald' | 'red';

export const badgeClass = (tone: BadgeTone) =>
  `inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${
    {
      amber: 'border-amber-200 bg-amber-50 text-amber-700',
      slate: 'border-slate-200 bg-white text-slate-600',
      blue: 'border-info-200 bg-info-50 text-info-700', // fixed blue: the accent mustn't change a meaning
      emerald: 'border-emerald-200 bg-emerald-50 text-emerald-700',
      red: 'border-red-200 bg-red-50 text-red-700',
    }[tone]
  }`;

export const toneOfBadge = (label: string): BadgeTone => {
  const value = label.toUpperCase();
  if (value.startsWith('RESOLVED') || value.startsWith('COMPLETED') || value === 'READY') return 'emerald';
  if (value.startsWith('CANCELLED') || value === 'EXISTING') return 'slate';
  return 'amber';
};

// the dashboard's panel: a white card on a soft ring
export const sectionClass = 'scroll-mt-4 overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200/70 outline-none';

export const sectionHeadClass =
  'flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-4';

export const linkButtonClass =
  'whitespace-nowrap py-2.5 text-[13px] font-medium text-blue-600 transition-colors hover:text-blue-700 hover:underline';

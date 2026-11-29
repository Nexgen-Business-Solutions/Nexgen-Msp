import { fromDateTime, fromIsoDate } from '@/shared/components/date/dateUtils';

// built once: a formatter is far dearer to make than to use, and tables call these per cell
let dayFormat: Intl.DateTimeFormat | null = null;
let timeFormat: Intl.DateTimeFormat | null = null;

/** the reader's own language and order, with short names: "Wed 17 Jun 2026" in British English */
const days = () =>
  (dayFormat ??= new Intl.DateTimeFormat(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }));

const times = () =>
  (timeFormat ??= new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' }));

/**
 * A stored date ("2026-06-17", or the date part of a datetime) as people read it, in the
 * browser's language: "Wed 17 Jun 2026", "mer. 17 juin 2026". Read as a local day, so it
 * never slips to the day before in a timezone west of UTC.
 */
export const formatDate = (value?: string | null, fallback = 'N/A') => {
  if (!value) return fallback;
  const date = fromIsoDate(String(value));
  return date ? days().format(date) : String(value);
};

/** A stored date and time as "Wed 17 Jun 2026, 14:30", in the browser's language. */
export const formatDateTime = (value?: string | null, fallback = 'N/A') => {
  if (!value) return fallback;
  const date = fromDateTime(String(value));
  return date ? `${days().format(date)}, ${times().format(date)}` : String(value);
};

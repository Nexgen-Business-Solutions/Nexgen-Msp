import { addDays, endOfDay, format, startOfDay } from 'date-fns';

/** How a date is stored and sent to the server. */
export const ISO_DATE = 'yyyy-MM-dd';
/** How a date and time is stored and sent to the server (Frappe's own shape). */
export const SERVER_DATETIME = 'yyyy-MM-dd HH:mm:ss';
/** How a date and time is shown in the field: seconds are noise to a person. */
export const DISPLAY_DATETIME = 'yyyy-MM-dd HH:mm';

export type Time = { hours: number; minutes: number };

const MONTHS: Record<string, number> = {
  jan: 0, january: 0, janv: 0, janvier: 0,
  feb: 1, february: 1, fev: 1, fevr: 1, fevrier: 1,
  mar: 2, march: 2, mars: 2,
  apr: 3, april: 3, avr: 3, avril: 3,
  may: 4, mai: 4,
  jun: 5, june: 5, juin: 5,
  jul: 6, july: 6, juil: 6, juillet: 6,
  aug: 7, august: 7, aou: 7, aout: 7,
  sep: 8, sept: 8, september: 8, septembre: 8,
  oct: 9, october: 9, octobre: 9,
  nov: 10, november: 10, novembre: 10,
  dec: 11, december: 11, decembre: 11,
};

// "févr." and "Août" are typed as often as "feb" and "aug"
const plain = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/\./g, '')
    .toLowerCase();

/** A real calendar day, or null: 2026-02-30 is not a day, and neither is year 0. */
export const buildDate = (year: number, month: number, day: number): Date | null => {
  if (!Number.isInteger(year) || year < 1000 || year > 9999) return null;
  if (month < 0 || month > 11 || day < 1 || day > 31) return null;

  const date = new Date(year, month, day);

  return date.getFullYear() === year && date.getMonth() === month && date.getDate() === day
    ? date
    : null;
};

/** A stored date ("2026-11-25", or the date part of a datetime) as a local midnight. */
export const fromIsoDate = (value?: string | null): Date | null => {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec((value ?? '').trim());

  return match ? buildDate(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : null;
};

export const toIsoDate = (date: Date) => format(date, ISO_DATE);

/** A stored date and time ("2026-11-25 14:30:00", "2026-11-25T14:30") as a local time. */
export const fromDateTime = (value?: string | null): Date | null => {
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?/.exec(
    (value ?? '').trim()
  );
  if (!match) return null;

  const day = buildDate(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  if (!day) return null;

  const hours = Number(match[4] ?? 0);
  const minutes = Number(match[5] ?? 0);
  const seconds = Number(match[6] ?? 0);
  if (hours > 23 || minutes > 59 || seconds > 59) return null;

  return withTime(day, { hours, minutes }, seconds);
};

export const toDateTime = (date: Date) => format(date, SERVER_DATETIME);

export const withTime = (day: Date, time: Time, seconds = 0) => {
  const next = new Date(day);
  next.setHours(time.hours, time.minutes, seconds, 0);
  return next;
};

/** "09:00" → { hours: 9, minutes: 0 } */
export const timeOf = (value: string): Time => {
  const parsed = parseTypedTime(value);
  return parsed ?? { hours: 0, minutes: 0 };
};

/**
 * What a person typed, read as a day. Accepted, besides the stored 2026-11-25:
 * 25/11/2026, 25-11-2026 and 25.11.2026 (day first, as written in Cameroon and most of the
 * world), 20261125, 25 Nov 2026, Nov 25 2026, 25 novembre 2026, and the words today,
 * tomorrow and yesterday, or a count of days from today such as +3 or -7.
 */
export const parseTypedDate = (text: string, today: Date = new Date()): Date | null => {
  const raw = plain(text.trim()).replace(/\s+/g, ' ');
  if (!raw) return null;

  const base = startOfDay(today);

  if (raw === 'today' || raw === 't' || raw === 'now' || raw === "aujourd'hui") return base;
  if (raw === 'tomorrow' || raw === 'demain') return addDays(base, 1);
  if (raw === 'yesterday' || raw === 'hier') return addDays(base, -1);

  let match = /^([+-])\s?(\d{1,4})d?$/.exec(raw);
  if (match) return addDays(base, Number(match[2]) * (match[1] === '-' ? -1 : 1));

  match = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(raw);
  if (match) return buildDate(Number(match[1]), Number(match[2]) - 1, Number(match[3]));

  match = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/.exec(raw);
  if (match) return buildDate(Number(match[3]), Number(match[2]) - 1, Number(match[1]));

  match = /^(\d{8})$/.exec(raw);
  if (match) {
    const digits = match[1];
    // 20261125 reads year first; 25112026 reads day first
    return (
      buildDate(Number(digits.slice(0, 4)), Number(digits.slice(4, 6)) - 1, Number(digits.slice(6))) ??
      buildDate(Number(digits.slice(4)), Number(digits.slice(2, 4)) - 1, Number(digits.slice(0, 2)))
    );
  }

  match = /^(\d{1,2})(?:st|nd|rd|th|er)? ([a-z]+),? (\d{4})$/.exec(raw);
  if (match && match[2] in MONTHS) return buildDate(Number(match[3]), MONTHS[match[2]], Number(match[1]));

  match = /^([a-z]+) (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})$/.exec(raw);
  if (match && match[1] in MONTHS) return buildDate(Number(match[3]), MONTHS[match[1]], Number(match[2]));

  return null;
};

/** 14:30, 14h30, 1430, 9, 9:05, 2:30 pm, 2pm */
export const parseTypedTime = (text: string): Time | null => {
  const raw = text.trim().toLowerCase().replace(/\s+/g, '').replace(/\./g, '');
  const match = /^(\d{1,2})(?:[:h]?(\d{2}))?(am|pm|a|p)?$/.exec(raw);
  if (!match) return null;

  let hours = Number(match[1]);
  const minutes = Number(match[2] ?? 0);
  const meridiem = match[3]?.[0];

  if (minutes > 59) return null;
  if (meridiem) {
    if (hours < 1 || hours > 12) return null;
    hours = (hours % 12) + (meridiem === 'p' ? 12 : 0);
  }
  if (hours > 23) return null;

  return { hours, minutes };
};

/**
 * A date and time as typed: any date parseTypedDate reads, then a time parseTypedTime
 * reads, apart by a space, a T or a comma. A date alone takes the given time; "now" is now.
 */
export const parseTypedDateTime = (
  text: string,
  fallbackTime: Time,
  now: Date = new Date()
): Date | null => {
  const raw = text.trim();
  if (!raw) return null;
  if (/^now$/i.test(raw)) return withTime(now, { hours: now.getHours(), minutes: now.getMinutes() });

  const split = /^(.*?\S)(?:\s*[T,]\s*|\s+)(\d{1,2}(?:[:h.]?\d{2})?\s*(?:[ap]\.?m?\.?)?)$/i.exec(raw);

  if (split) {
    const day = parseTypedDate(split[1], now);
    const time = parseTypedTime(split[2]);
    if (day && time) return withTime(day, time);
  }

  const day = parseTypedDate(raw, now);
  return day ? withTime(day, fallbackTime) : null;
};

/** A typed value complete enough to apply while still typing, without waiting for Enter. */
export const looksComplete = (text: string, withClock: boolean) => {
  const raw = text.trim();
  const day = /^(\d{4}-\d{2}-\d{2}|\d{2}[/.-]\d{2}[/.-]\d{4})/;
  return withClock
    ? new RegExp(`${day.source}[ T]\\d{2}:\\d{2}$`).test(raw)
    : new RegExp(`${day.source}$`).test(raw);
};

/** The bounds a field takes as strings, as instants: a bare date as max means the whole day. */
export const boundsOf = (min?: string, max?: string) => {
  const low = fromDateTime(min);
  const high = fromDateTime(max);
  const bareMax = Boolean(max && /^\d{4}-\d{2}-\d{2}$/.test(max.trim()));

  return { min: low, max: high && bareMax ? endOfDay(high) : high };
};

export const dayOutOfRange = (day: Date, min: Date | null, max: Date | null) =>
  Boolean((min && day < startOfDay(min)) || (max && day > endOfDay(max)));

export const clamp = (value: Date, min: Date | null, max: Date | null) =>
  min && value < min ? new Date(min) : max && value > max ? new Date(max) : value;

import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  addDays,
  addMonths,
  addYears,
  endOfMonth,
  endOfWeek,
  endOfYear,
  format,
  isSameDay,
  isSameMonth,
  setMonth as withMonth,
  startOfDay,
  startOfMonth,
  startOfWeek,
  startOfYear,
} from 'date-fns';
import { ChevronDown, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react';
import { dayOutOfRange } from './dateUtils';

type View = 'days' | 'months' | 'years';

type Props = {
  selected: Date | null;
  /** any day of the month on show */
  month: Date;
  onMonthChange: (month: Date) => void;
  onPick: (day: Date) => void;
  min?: Date | null;
  max?: Date | null;
  weekStartsOn?: 0 | 1;
  /** bigger targets, for fingers */
  touch?: boolean;
  /** changes whenever keyboard focus should move into the day grid */
  focusSignal?: number;
  /** take keyboard focus as soon as it opens (a sheet, or a calendar opened by keyboard) */
  autoFocus?: boolean;
};

const YEARS_PER_PAGE = 12;

const navButton =
  'grid size-8 shrink-0 place-items-center rounded-control text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-500 disabled:pointer-events-none disabled:opacity-30';

const headerButton =
  'inline-flex items-center gap-1 rounded-control px-2 py-1 text-sm font-semibold text-slate-900 transition-colors hover:bg-slate-100 focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-500';

const cellBase =
  'relative flex items-center justify-center rounded-control text-sm tabular-nums transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-1';

/**
 * A month of days to pick from, with a month and a year view a click away. It holds only
 * which view is open and which day has the keyboard: the month on show and the choice belong
 * to the field around it.
 */
const Calendar: React.FC<Props> = ({
  selected,
  month,
  onMonthChange,
  onPick,
  min = null,
  max = null,
  weekStartsOn = 1,
  touch = false,
  focusSignal = 0,
  autoFocus = false,
}) => {
  const [view, setView] = useState<View>('days');
  const [cursor, setCursor] = useState<Date>(() => startOfDay(selected ?? new Date()));
  const gridRef = useRef<HTMLDivElement>(null);
  const wantsFocus = useRef(false);
  const today = startOfDay(new Date());

  // the keyboard's day stays in the month on show, whichever way the month was changed
  const active = isSameMonth(cursor, month)
    ? cursor
    : selected && isSameMonth(selected, month)
      ? startOfDay(selected)
      : isSameMonth(today, month)
        ? today
        : startOfMonth(month);

  const weeks = useMemo(() => {
    const first = startOfWeek(startOfMonth(month), { weekStartsOn });
    // always six rows, so the panel never jumps in height from one month to the next
    return Array.from({ length: 6 }, (_, row) =>
      Array.from({ length: 7 }, (_, col) => addDays(first, row * 7 + col))
    );
  }, [month, weekStartsOn]);

  const weekdays = useMemo(() => {
    const first = startOfWeek(new Date(), { weekStartsOn });
    return Array.from({ length: 7 }, (_, index) => addDays(first, index));
  }, [weekStartsOn]);

  // after a key moved the cursor, or the field asked for it, the cursor's day takes focus
  const lastSignal = useRef<number | null>(autoFocus ? null : focusSignal);
  useLayoutEffect(() => {
    if (focusSignal === lastSignal.current) return;
    lastSignal.current = focusSignal;
    wantsFocus.current = true;
    setView('days');
  }, [focusSignal]);

  // cheap enough to check after every render: it only acts when a focus move is pending
  useLayoutEffect(() => {
    if (!wantsFocus.current || view !== 'days') return;
    wantsFocus.current = false;
    gridRef.current?.querySelector<HTMLButtonElement>('[data-active="true"]')?.focus();
  });

  const moveTo = (day: Date) => {
    setCursor(day);
    if (!isSameMonth(day, month)) onMonthChange(startOfMonth(day));
    wantsFocus.current = true;
  };

  const onGridKey = (event: React.KeyboardEvent) => {
    const moves: Record<string, () => Date> = {
      ArrowLeft: () => addDays(active, -1),
      ArrowRight: () => addDays(active, 1),
      ArrowUp: () => addDays(active, -7),
      ArrowDown: () => addDays(active, 7),
      Home: () => startOfWeek(active, { weekStartsOn }),
      End: () => endOfWeek(active, { weekStartsOn }),
      PageUp: () => (event.shiftKey ? addYears(active, -1) : addMonths(active, -1)),
      PageDown: () => (event.shiftKey ? addYears(active, 1) : addMonths(active, 1)),
    };
    const move = moves[event.key];
    if (!move) return;

    event.preventDefault();
    moveTo(startOfDay(move()));
  };

  const monthOut = (value: Date) =>
    Boolean((min && endOfMonth(value) < startOfDay(min)) || (max && startOfMonth(value) > max));
  const yearOut = (value: Date) =>
    Boolean((min && endOfYear(value) < startOfDay(min)) || (max && startOfYear(value) > max));

  const cellSize = touch ? 'h-11' : 'h-9';
  const year = month.getFullYear();
  const pageStart = Math.floor(year / YEARS_PER_PAGE) * YEARS_PER_PAGE;

  if (view === 'years') {
    return (
      <div className="p-3">
        <div className="mb-2 flex items-center justify-between gap-1">
          <button
            type="button"
            className={navButton}
            aria-label="Previous years"
            onClick={() => onMonthChange(addYears(month, -YEARS_PER_PAGE))}
          >
            <ChevronLeft size={16} />
          </button>
          <span className="text-sm font-semibold text-slate-900 tabular-nums">
            {pageStart} – {pageStart + YEARS_PER_PAGE - 1}
          </span>
          <button
            type="button"
            className={navButton}
            aria-label="Next years"
            onClick={() => onMonthChange(addYears(month, YEARS_PER_PAGE))}
          >
            <ChevronRight size={16} />
          </button>
        </div>
        <div className="grid grid-cols-3 gap-1.5" role="listbox" aria-label="Years">
          {Array.from({ length: YEARS_PER_PAGE }, (_, index) => {
            const value = new Date(pageStart + index, month.getMonth(), 1);
            const chosen = selected?.getFullYear() === value.getFullYear();
            const current = today.getFullYear() === value.getFullYear();
            const out = yearOut(value);

            return (
              <button
                key={index}
                type="button"
                role="option"
                aria-selected={chosen}
                disabled={out}
                onClick={() => {
                  onMonthChange(startOfMonth(value));
                  setView('months');
                }}
                className={`${cellBase} ${touch ? 'h-12' : 'h-10'} ${
                  chosen
                    ? 'bg-blue-500 font-semibold text-white'
                    : current
                      ? 'font-semibold text-blue-700 ring-1 ring-blue-300 hover:bg-blue-50'
                      : 'text-slate-700 hover:bg-slate-100'
                } disabled:pointer-events-none disabled:text-slate-300`}
              >
                {value.getFullYear()}
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  if (view === 'months') {
    return (
      <div className="p-3">
        <div className="mb-2 flex items-center justify-between gap-1">
          <button
            type="button"
            className={navButton}
            aria-label="Previous year"
            onClick={() => onMonthChange(addYears(month, -1))}
          >
            <ChevronLeft size={16} />
          </button>
          <button type="button" className={headerButton} onClick={() => setView('years')}>
            {year}
            <ChevronDown size={14} className="text-slate-400" />
          </button>
          <button
            type="button"
            className={navButton}
            aria-label="Next year"
            onClick={() => onMonthChange(addYears(month, 1))}
          >
            <ChevronRight size={16} />
          </button>
        </div>
        <div className="grid grid-cols-3 gap-1.5" role="listbox" aria-label="Months">
          {Array.from({ length: 12 }, (_, index) => {
            const value = withMonth(startOfMonth(month), index);
            const chosen = Boolean(selected && isSameMonth(selected, value));
            const current = isSameMonth(today, value);
            const out = monthOut(value);

            return (
              <button
                key={index}
                type="button"
                role="option"
                aria-selected={chosen}
                aria-label={format(value, 'MMMM yyyy')}
                disabled={out}
                onClick={() => {
                  onMonthChange(value);
                  setView('days');
                }}
                className={`${cellBase} ${touch ? 'h-12' : 'h-10'} ${
                  chosen
                    ? 'bg-blue-500 font-semibold text-white'
                    : current
                      ? 'font-semibold text-blue-700 ring-1 ring-blue-300 hover:bg-blue-50'
                      : 'text-slate-700 hover:bg-slate-100'
                } disabled:pointer-events-none disabled:text-slate-300`}
              >
                {format(value, 'MMM')}
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  const previousMonth = addMonths(month, -1);
  const nextMonth = addMonths(month, 1);

  return (
    <div className="p-3">
      <div className="mb-2 flex items-center justify-between gap-1">
        <div className="flex">
          <button
            type="button"
            className={navButton}
            aria-label="Previous year"
            title="Previous year"
            disabled={monthOut(addYears(month, -1)) && monthOut(previousMonth)}
            onClick={() => onMonthChange(addYears(month, -1))}
          >
            <ChevronsLeft size={16} />
          </button>
          <button
            type="button"
            className={navButton}
            aria-label="Previous month"
            title="Previous month"
            disabled={monthOut(previousMonth)}
            onClick={() => onMonthChange(previousMonth)}
          >
            <ChevronLeft size={16} />
          </button>
        </div>

        <div className="flex min-w-0 items-center" aria-live="polite">
          <button
            type="button"
            className={headerButton}
            aria-label={`Choose a month, ${format(month, 'MMMM')} shown`}
            onClick={() => setView('months')}
          >
            {format(month, 'MMMM')}
            <ChevronDown size={14} className="text-slate-400" />
          </button>
          <button
            type="button"
            className={headerButton}
            aria-label={`Choose a year, ${year} shown`}
            onClick={() => setView('years')}
          >
            {year}
            <ChevronDown size={14} className="text-slate-400" />
          </button>
        </div>

        <div className="flex">
          <button
            type="button"
            className={navButton}
            aria-label="Next month"
            title="Next month"
            disabled={monthOut(nextMonth)}
            onClick={() => onMonthChange(nextMonth)}
          >
            <ChevronRight size={16} />
          </button>
          <button
            type="button"
            className={navButton}
            aria-label="Next year"
            title="Next year"
            disabled={monthOut(addYears(month, 1)) && monthOut(nextMonth)}
            onClick={() => onMonthChange(addYears(month, 1))}
          >
            <ChevronsRight size={16} />
          </button>
        </div>
      </div>

      <div role="grid" aria-label={format(month, 'MMMM yyyy')} ref={gridRef} onKeyDown={onGridKey}>
        <div role="row" className="grid grid-cols-7">
          {weekdays.map((day) => (
            <span
              key={day.getDay()}
              role="columnheader"
              aria-label={format(day, 'EEEE')}
              className="py-1.5 text-center text-[11px] font-semibold uppercase tracking-wide text-slate-400"
            >
              {format(day, 'EEEEEE')}
            </span>
          ))}
        </div>

        {weeks.map((week) => (
          <div key={week[0].toISOString()} role="row" className="grid grid-cols-7 gap-y-0.5">
            {week.map((day) => {
              const inMonth = isSameMonth(day, month);
              const chosen = Boolean(selected && isSameDay(day, selected));
              const isToday = isSameDay(day, today);
              const out = dayOutOfRange(day, min, max);
              const isActive = isSameDay(day, active);

              return (
                <div key={day.toISOString()} role="gridcell" aria-selected={chosen} className="px-0.5">
                  <button
                    type="button"
                    tabIndex={isActive ? 0 : -1}
                    data-active={isActive || undefined}
                    data-day={format(day, 'yyyy-MM-dd')}
                    aria-label={`${format(day, 'EEEE d MMMM yyyy')}${isToday ? ', today' : ''}`}
                    aria-pressed={chosen}
                    aria-disabled={out || undefined}
                    onClick={() => {
                      if (out) return;
                      setCursor(day);
                      onPick(day);
                    }}
                    className={`${cellBase} ${cellSize} w-full ${
                      chosen
                        ? 'bg-blue-500 font-semibold text-white hover:bg-blue-600'
                        : out
                          ? 'cursor-not-allowed text-slate-300 line-through decoration-slate-300'
                          : isToday
                            ? 'font-semibold text-blue-700 ring-1 ring-inset ring-blue-300 hover:bg-blue-50'
                            : inMonth
                              ? 'text-slate-800 hover:bg-slate-100'
                              : 'text-slate-400 hover:bg-slate-50'
                    }`}
                  >
                    {day.getDate()}
                  </button>
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
};

export default Calendar;

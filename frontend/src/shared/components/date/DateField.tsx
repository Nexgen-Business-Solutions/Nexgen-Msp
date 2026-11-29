import React, { useCallback, useId, useMemo, useRef, useState } from 'react';
import { format, startOfDay, startOfMonth } from 'date-fns';
import { CalendarDays, X } from 'lucide-react';
import Calendar from './Calendar';
import PickerShell from './PickerShell';
import TimeFields from './TimeFields';
import { useCompactScreen } from './useCompactScreen';
import {
  DISPLAY_DATETIME,
  ISO_DATE,
  boundsOf,
  clamp,
  dayOutOfRange,
  fromDateTime,
  fromIsoDate,
  looksComplete,
  parseTypedDate,
  parseTypedDateTime,
  timeOf,
  toDateTime,
  toIsoDate,
  withTime,
  type Time,
} from './dateUtils';

export type DateFieldProps = {
  /** "2026-11-25" for a date, "2026-11-25 14:30:00" for a date and time; "" when empty */
  value: string;
  onChange: (value: string) => void;
  /** the earliest choice, in the same shape as the value (a bare date works for both) */
  min?: string;
  max?: string;
  id?: string;
  /** set to send the stored value with a plain form */
  name?: string;
  placeholder?: string;
  disabled?: boolean;
  required?: boolean;
  /** the field is the one a message elsewhere is complaining about */
  invalid?: boolean;
  ariaLabel?: string;
  describedBy?: string;
  /** offer to empty the field (on by default) */
  clearable?: boolean;
  /** the wrapper's classes: width and margins */
  className?: string;
  /** replaces the input's own look, for a place with its own field style */
  inputClassName?: string;
  /** 1 starts weeks on Monday (the default), 0 on Sunday */
  weekStartsOn?: 0 | 1;
  autoFocus?: boolean;
};

export type DateTimeFieldProps = DateFieldProps & {
  /** what the minute arrows step by; typing takes any minute */
  minuteStep?: number;
  /** the time a day takes when it is picked before any time is, "09:00" by default */
  defaultTime?: string;
};

const fieldClass =
  'h-10 w-full rounded-control border-0 bg-slate-100/80 pl-3.5 pr-[4.25rem] text-sm tabular-nums text-slate-900 outline-none transition placeholder:text-slate-400 focus:bg-white focus:ring-1 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-60';

const fieldInvalid = 'bg-amber-50/70 ring-1 ring-amber-400 focus:ring-amber-500';

const iconButton =
  'grid size-8 place-items-center rounded-control text-slate-400 transition-colors hover:bg-slate-200/70 hover:text-slate-700 focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-500 disabled:pointer-events-none';

const footerButton =
  'inline-flex h-9 items-center justify-center rounded-control px-3.5 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-40';

const clockOf = (date: Date): Time => ({ hours: date.getHours(), minutes: date.getMinutes() });

/**
 * The one field behind DatePicker and DateTimePicker. The text can always be typed into, in
 * any of the shapes parseTypedDate reads, and is applied as soon as it is a whole date (or on
 * Enter, or on leaving the field). The calendar beside it has the month and year views, the
 * arrows to step through months and years, Today or Now, and Clear.
 */
const DateField: React.FC<DateTimeFieldProps & { withClock: boolean }> = ({
  withClock,
  value,
  onChange,
  min,
  max,
  id,
  name,
  placeholder,
  disabled = false,
  required = false,
  invalid = false,
  ariaLabel,
  describedBy,
  clearable = true,
  className,
  inputClassName,
  weekStartsOn = 1,
  autoFocus,
  minuteStep = 5,
  defaultTime = '09:00',
}) => {
  const compact = useCompactScreen();
  const reactId = useId();
  const inputId = id ?? `date-field-${reactId}`;
  const panelId = `${inputId}-calendar`;
  const errorId = `${inputId}-error`;

  const anchorRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  const read = useCallback(
    (raw: string) => (withClock ? fromDateTime(raw) : fromIsoDate(raw)),
    [withClock]
  );
  const show = useCallback((date: Date) => format(date, withClock ? DISPLAY_DATETIME : ISO_DATE), [withClock]);
  const shown = (raw: string) => {
    const date = read(raw);
    // a value this field cannot read is still shown, never silently blanked
    return date ? show(date) : raw;
  };

  const selected = read(value);
  const bounds = useMemo(
    () => (withClock ? boundsOf(min, max) : { min: fromIsoDate(min), max: fromIsoDate(max) }),
    [withClock, min, max]
  );
  const fallbackTime = timeOf(defaultTime);

  const [text, setText] = useState(() => shown(value));
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState(() => startOfMonth(selected ?? new Date()));
  const [focusSignal, setFocusSignal] = useState(0);
  const [focusOnOpen, setFocusOnOpen] = useState(false);

  // the value this field emptied itself, after refusing what was typed: its text and its
  // message stay on screen when the empty value comes back from the parent
  const [refused, setRefused] = useState<string | null>(null);

  // a value changed from outside shows at once, unless the person is typing over it
  const [seen, setSeen] = useState(value);
  if (seen !== value) {
    setSeen(value);
    if (refused !== null && value === refused) {
      setRefused(null);
    } else if (!editing) {
      setText(shown(value));
      setError(null);
    }
  }

  const rangeProblem = (date: Date) => {
    const { min: low, max: high } = bounds;
    if (withClock) {
      if (low && date < low) return `Choose ${show(low)} or later.`;
      if (high && date > high) return `Choose ${show(high)} or earlier.`;
      return null;
    }
    if (low && date < startOfDay(low)) return `Choose ${toIsoDate(low)} or later.`;
    if (high && date > startOfDay(high)) return `Choose ${toIsoDate(high)} or earlier.`;
    return null;
  };

  const apply = (date: Date) => {
    const stored = withClock ? toDateTime(date) : toIsoDate(date);
    if (stored !== value) onChange(stored);
    setText(show(date));
    setEditing(false);
    setError(null);
    setMonth(startOfMonth(date));
  };

  const parse = (raw: string) =>
    withClock ? parseTypedDateTime(raw, fallbackTime) : parseTypedDate(raw);

  const notADate = () =>
    `Enter a ${withClock ? 'date and time' : 'date'} like ${
      withClock ? `${toIsoDate(new Date())} 14:30` : toIsoDate(new Date())
    }.`;

  /**
   * Text that is not an allowed date says why, and leaves the field without a value: a form
   * must never go ahead with an earlier date while the field shows a refusal. A form that
   * needs the date then holds back its confirm button, as it did with the browser's field.
   */
  const refuse = (message: string) => {
    setError(message);
    if (value) {
      setRefused('');
      onChange('');
    }
    return false;
  };

  /** reads what was typed; true when it was applied (or emptied) */
  const commitText = (raw: string) => {
    const trimmed = raw.trim();
    setEditing(false);

    if (!trimmed) {
      if (clearable) {
        if (value) onChange('');
        setText('');
      } else {
        setText(shown(value));
      }
      setError(null);
      return true;
    }

    const parsed = parse(trimmed);
    if (!parsed) return refuse(notADate());

    const problem = rangeProblem(parsed);
    if (problem) return refuse(problem);

    apply(parsed);
    return true;
  };

  const refocus = useCallback(() => {
    (compact ? buttonRef : inputRef).current?.focus({ preventScroll: true });
  }, [compact]);

  const openPicker = (byKeyboard: boolean) => {
    if (disabled) return;
    const today = startOfDay(new Date());
    setMonth(startOfMonth(selected ?? clamp(today, bounds.min, bounds.max)));
    setFocusOnOpen(byKeyboard || compact);
    setOpen(true);
  };

  const close = (giveFocusBack: boolean) => {
    setOpen(false);
    if (giveFocusBack) refocus();
  };

  const onDismiss = useCallback(
    (reason: 'escape' | 'outside' | 'blur') => {
      setOpen(false);
      if (reason === 'escape') refocus();
    },
    [refocus]
  );

  const pickDay = (day: Date) => {
    if (!withClock) {
      apply(day);
      close(true);
      return;
    }
    // a new day keeps the time already chosen
    apply(clamp(withTime(day, selected ? clockOf(selected) : fallbackTime), bounds.min, bounds.max));
  };

  const pickTime = (time: Time) => {
    const day = selected ?? clamp(startOfDay(new Date()), bounds.min, bounds.max);
    apply(clamp(withTime(day, time), bounds.min, bounds.max));
  };

  const pickNow = () => {
    const now = new Date();
    if (withClock) {
      apply(clamp(withTime(now, clockOf(now)), bounds.min, bounds.max));
    } else {
      apply(startOfDay(now));
      close(true);
    }
  };

  const clear = () => {
    if (value) onChange('');
    setText('');
    setEditing(false);
    setError(null);
    if (open) close(true);
  };

  const onType = (event: React.ChangeEvent<HTMLInputElement>) => {
    const next = event.target.value;
    setText(next);
    setEditing(true);
    setError(null);

    // a whole date applies while typing, or is refused at once; anything shorter waits for
    // Enter or leaving the field
    if (looksComplete(next, withClock)) {
      const parsed = parse(next);
      const problem = parsed ? rangeProblem(parsed) : notADate();
      if (parsed && !problem) {
        const stored = withClock ? toDateTime(parsed) : toIsoDate(parsed);
        if (stored !== value) onChange(stored);
        setMonth(startOfMonth(parsed));
      } else if (problem) {
        refuse(problem);
      }
    }
  };

  const onTypedKey = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      if (editing) {
        event.preventDefault();
        if (commitText(text) && open) close(!compact);
      } else if (open) {
        event.preventDefault();
        close(false);
      }
      return;
    }

    if (event.key === 'ArrowDown' && !compact) {
      event.preventDefault();
      if (!open) openPicker(true);
      else setFocusSignal((count) => count + 1);
      return;
    }

    // Escape with the calendar closed undoes the typing, and leaves any dialog alone
    if (event.key === 'Escape' && !open && editing) {
      event.preventDefault();
      event.stopPropagation();
      event.nativeEvent.stopImmediatePropagation();
      setText(shown(value));
      setEditing(false);
      setError(null);
    }
  };

  const onLeave = (event: React.FocusEvent<HTMLInputElement>) => {
    if (editing) commitText(text);
    const next = event.relatedTarget as Node | null;
    if (open && next && !panelRef.current?.contains(next) && !anchorRef.current?.contains(next)) {
      setOpen(false);
    }
  };

  const showError = Boolean(error);
  const described = [describedBy, showError ? errorId : null].filter(Boolean).join(' ') || undefined;
  const typedLabel = withClock ? 'Date and time' : 'Date';
  const todayOut = withClock
    ? Boolean(rangeProblem(new Date()))
    : dayOutOfRange(startOfDay(new Date()), bounds.min, bounds.max);

  const footer = (
    <div className="flex items-center justify-between gap-2 border-t border-slate-100 px-3 py-2.5">
      {clearable ? (
        <button
          type="button"
          onClick={clear}
          disabled={!value && !text}
          className={`${footerButton} text-slate-600 hover:bg-slate-100 hover:text-slate-900`}
        >
          Clear
        </button>
      ) : (
        <span />
      )}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={pickNow}
          disabled={todayOut}
          className={`${footerButton} bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50`}
        >
          {withClock ? 'Now' : 'Today'}
        </button>
        {withClock && (
          <button
            type="button"
            onClick={() => close(true)}
            className={`${footerButton} bg-blue-500 text-white hover:bg-blue-600`}
          >
            Done
          </button>
        )}
      </div>
    </div>
  );

  return (
    <div className={className}>
      <div ref={anchorRef} className="relative">
        <input
          ref={inputRef}
          id={inputId}
          type="text"
          value={text}
          placeholder={placeholder ?? (withClock ? 'YYYY-MM-DD HH:MM' : 'YYYY-MM-DD')}
          disabled={disabled}
          required={required}
          autoFocus={autoFocus}
          // on a phone the sheet holds the typing, so the keyboard does not cover the calendar
          readOnly={compact}
          autoComplete="off"
          spellCheck={false}
          aria-label={ariaLabel}
          aria-invalid={invalid || showError || undefined}
          aria-describedby={described}
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-controls={open ? panelId : undefined}
          data-date-field={withClock ? 'datetime' : 'date'}
          // the bounds, readable by tests and tools without typing a day to find them
          data-min={min || undefined}
          data-max={max || undefined}
          onChange={onType}
          onKeyDown={onTypedKey}
          onBlur={onLeave}
          onClick={() => {
            if (!open) openPicker(false);
          }}
          className={`${inputClassName ?? fieldClass} ${invalid || showError ? fieldInvalid : ''} ${
            compact ? 'cursor-pointer' : ''
          }`}
        />
        <div className="absolute inset-y-0 right-1 flex items-center">
          {clearable && value && !disabled && (
            <button
              type="button"
              tabIndex={-1}
              aria-label={`Clear ${typedLabel.toLowerCase()}`}
              title="Clear"
              onClick={clear}
              className={iconButton}
            >
              <X size={14} />
            </button>
          )}
          <button
            ref={buttonRef}
            type="button"
            disabled={disabled}
            aria-label={open ? 'Close calendar' : 'Open calendar'}
            aria-haspopup="dialog"
            aria-expanded={open}
            onClick={() => (open ? close(true) : openPicker(compact))}
            className={`${iconButton} ${open ? 'text-blue-600' : ''}`}
          >
            <CalendarDays size={16} />
          </button>
        </div>
      </div>

      {showError && (
        <p id={errorId} role="alert" className="mt-1.5 text-xs text-red-600">
          {error}
        </p>
      )}

      {name && <input type="hidden" name={name} value={value} />}

      <PickerShell
        open={open}
        compact={compact}
        anchorRef={anchorRef}
        panelRef={panelRef}
        id={panelId}
        label={withClock ? 'Choose a date and time' : 'Choose a date'}
        onDismiss={onDismiss}
      >
        {/* a click in the panel keeps the typing where it is, except into the clock's own boxes */}
        <div
          onMouseDown={(event) => {
            if (!(event.target instanceof HTMLInputElement)) event.preventDefault();
          }}
        >
          {compact && (
            <div className="px-4 pt-3">
              <label htmlFor={`${inputId}-typed`} className="mb-1.5 block text-[13px] font-medium text-slate-600">
                Type it instead
              </label>
              <input
                id={`${inputId}-typed`}
                type="text"
                inputMode="text"
                enterKeyHint="done"
                autoComplete="off"
                spellCheck={false}
                value={text}
                placeholder={placeholder ?? (withClock ? 'YYYY-MM-DD HH:MM' : 'YYYY-MM-DD')}
                aria-invalid={showError || undefined}
                aria-describedby={showError ? `${errorId}-sheet` : undefined}
                onChange={onType}
                onKeyDown={onTypedKey}
                onBlur={() => editing && commitText(text)}
                className={`${fieldClass.replace('pr-[4.25rem]', 'pr-3.5')} h-11 text-base ${showError ? fieldInvalid : ''}`}
              />
              {showError && (
                <p id={`${errorId}-sheet`} className="mt-1.5 text-xs text-red-600">
                  {error}
                </p>
              )}
            </div>
          )}

          <Calendar
            selected={selected}
            month={month}
            onMonthChange={setMonth}
            onPick={pickDay}
            min={bounds.min}
            max={bounds.max}
            weekStartsOn={weekStartsOn}
            touch={compact}
            focusSignal={focusSignal}
            autoFocus={focusOnOpen}
          />

          {withClock && (
            <TimeFields
              value={selected ? clockOf(selected) : fallbackTime}
              onChange={pickTime}
              minuteStep={minuteStep}
              touch={compact}
            />
          )}

          {footer}
        </div>
      </PickerShell>
    </div>
  );
};

export default DateField;

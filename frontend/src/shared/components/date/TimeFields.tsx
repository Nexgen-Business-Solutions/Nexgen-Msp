import React, { useState } from 'react';
import { ChevronDown, ChevronUp, Clock } from 'lucide-react';
import type { Time } from './dateUtils';

const pad = (value: number) => String(value).padStart(2, '0');

const stepButton =
  'grid h-6 w-full place-items-center rounded-control text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-500';

/** One part of the clock: type it, step it with the arrows, or with the keyboard's. */
const Segment: React.FC<{
  label: string;
  value: number;
  max: number;
  step: number;
  touch: boolean;
  onChange: (value: number) => void;
}> = ({ label, value, max, step, touch, onChange }) => {
  const [draft, setDraft] = useState<string | null>(null);
  const span = max + 1;

  const bump = (direction: 1 | -1) => {
    // stepping lands on the step's grid (09:07 up by 5 is 09:10), and wraps at the ends
    const base = direction > 0 ? Math.floor(value / step) * step + step : Math.ceil(value / step) * step - step;
    onChange(((base % span) + span) % span);
  };

  const settle = () => {
    if (draft === null) return;
    const typed = Number(draft);
    if (draft !== '' && Number.isFinite(typed)) onChange(Math.min(Math.max(Math.trunc(typed), 0), max));
    setDraft(null);
  };

  return (
    <div className={`flex flex-col items-center ${touch ? 'w-16' : 'w-14'}`}>
      <button type="button" tabIndex={-1} aria-label={`More ${label.toLowerCase()}`} className={stepButton} onClick={() => bump(1)}>
        <ChevronUp size={15} />
      </button>
      <input
        type="text"
        inputMode="numeric"
        aria-label={label}
        maxLength={2}
        value={draft ?? pad(value)}
        onFocus={(event) => event.target.select()}
        onChange={(event) => {
          const digits = event.target.value.replace(/\D/g, '').slice(0, 2);
          setDraft(digits);
          // two digits are a whole answer: apply it at once
          if (digits.length === 2) {
            onChange(Math.min(Number(digits), max));
            setDraft(null);
          }
        }}
        onBlur={settle}
        onKeyDown={(event) => {
          if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
            event.preventDefault();
            setDraft(null);
            bump(event.key === 'ArrowUp' ? 1 : -1);
          } else if (event.key === 'Enter') {
            settle();
          }
        }}
        className={`${touch ? 'h-11 text-lg' : 'h-9 text-base'} w-full rounded-control border-0 bg-slate-100/80 text-center font-semibold tabular-nums text-slate-900 outline-none transition focus:bg-white focus:ring-1 focus:ring-blue-500`}
      />
      <button type="button" tabIndex={-1} aria-label={`Fewer ${label.toLowerCase()}`} className={stepButton} onClick={() => bump(-1)}>
        <ChevronDown size={15} />
      </button>
    </div>
  );
};

/** Hours and minutes, 24-hour, under the calendar of a date-and-time field. */
const TimeFields: React.FC<{
  value: Time;
  onChange: (time: Time) => void;
  minuteStep?: number;
  touch?: boolean;
}> = ({ value, onChange, minuteStep = 5, touch = false }) => (
  <div className="flex items-center justify-between gap-3 border-t border-slate-100 px-4 py-3">
    <span className="inline-flex items-center gap-2 text-sm font-medium text-slate-600">
      <Clock size={15} className="text-slate-400" />
      Time
    </span>
    <div className="flex items-center gap-1.5" role="group" aria-label="Time">
      <Segment
        label="Hours"
        value={value.hours}
        max={23}
        step={1}
        touch={touch}
        onChange={(hours) => onChange({ ...value, hours })}
      />
      <span className="pb-0.5 text-lg font-semibold text-slate-400">:</span>
      <Segment
        label="Minutes"
        value={value.minutes}
        max={59}
        step={minuteStep}
        touch={touch}
        onChange={(minutes) => onChange({ ...value, minutes })}
      />
    </div>
  </div>
);

export default TimeFields;

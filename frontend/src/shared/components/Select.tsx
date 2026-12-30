import React, { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Check, ChevronDown, Search } from 'lucide-react';
import { useAnchoredDropdown } from '@/shared/hooks/useAnchoredDropdown';

export interface SelectOption {
  value: string;
  label: string;
  description?: string;
  disabled?: boolean;
}

interface Props {
  value: string;
  onChange: (value: string) => void;
  options: SelectOption[];
  label?: string;
  /** Accessible name when an external visible field label is used. */
  ariaLabel?: string;
  placeholder?: string;
  className?: string;
  openDirection?: 'up' | 'down';
  searchable?: boolean;
  onSearch?: (query: string) => void;
  footnote?: ReactNode;
  /** the control is the one a message is complaining about */
  invalid?: boolean;
  /** the id of that message, so a screen reader reads it with the control */
  describedBy?: string;
  /** the options are names the business owns, which a page translator must leave alone */
  protect?: boolean;
}

// past a handful of entries, scrolling to find one stops being reasonable
const SEARCH_THRESHOLD = 8;

const Select: React.FC<Props> = ({
  value,
  onChange,
  options,
  label,
  ariaLabel,
  placeholder,
  className,
  openDirection = 'down',
  searchable,
  onSearch,
  footnote,
  invalid,
  describedBy,
  protect,
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const listId = useId();
  const triggerId = useId();
  const labelId = `${triggerId}-label`;
  const valueId = `${triggerId}-value`;
  const startAt = useRef<'first' | 'last' | null>(null);
  const focusedOpen = useRef(false);
  const typeahead = useRef({ text: '', at: 0 });
  const close = useCallback(() => {
    setOpen(false);
    setQuery('');
    onSearch?.('');
  }, [onSearch]);
  const { anchorRef, panelRef, panelStyle } = useAnchoredDropdown(open, close, openDirection);

  const selected = options.find((option) => option.value === value);
  const withSearch = searchable ?? (Boolean(onSearch) || options.length > SEARCH_THRESHOLD);

  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle || onSearch) return options;

    return options.filter((option) =>
      `${option.label} ${option.description ?? ''}`.toLowerCase().includes(needle)
    );
  }, [options, query, onSearch]);

  useEffect(() => {
    if (!open) { focusedOpen.current = false; return; }
    if (!panelStyle || focusedOpen.current) return;
    const panel = panelRef.current;
    if (!panel) return;
    focusedOpen.current = true;
    const choices = Array.from(panel?.querySelectorAll<HTMLButtonElement>('[role="option"]:not(:disabled)') ?? []);
    const search = panel?.querySelector<HTMLInputElement>('input');
    const chosen = choices.find((option) => option.getAttribute('aria-selected') === 'true');
    (search ?? (startAt.current === 'last' ? choices.at(-1) : chosen ?? choices[0]) ?? panel)?.focus();
  }, [open, panelStyle, panelRef]);

  const pick = (next: string) => {
    onChange(next);
    close();
  };

  const navigateOptions = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const choices = Array.from(panelRef.current?.querySelectorAll<HTMLButtonElement>('[role="option"]:not(:disabled)') ?? []);
    if (!choices.length) {
      if (event.key === 'Enter') event.preventDefault();
      return;
    }
    const index = choices.indexOf(document.activeElement as HTMLButtonElement);
    const searching = event.target instanceof HTMLInputElement;
    let next: HTMLButtonElement | undefined;
    if (event.key === 'ArrowDown') next = choices[(index + 1) % choices.length];
    else if (event.key === 'ArrowUp') next = choices[index <= 0 ? choices.length - 1 : index - 1];
    else if (event.key === 'Home' && !searching) next = choices[0];
    else if (event.key === 'End' && !searching) next = choices.at(-1);
    else if (event.key === 'Enter' || (event.key === ' ' && !searching)) {
      event.preventDefault();
      (choices[index] ?? choices[0]).click();
      return;
    } else if (event.key.length === 1 && !searching && !event.ctrlKey && !event.metaKey && !event.altKey) {
      const now = Date.now();
      typeahead.current = { text: `${now - typeahead.current.at < 700 ? typeahead.current.text : ''}${event.key}`.toLowerCase(), at: now };
      next = choices.find((option) => option.textContent?.toLowerCase().startsWith(typeahead.current.text));
    }
    if (next) {
      event.preventDefault();
      next.focus();
      next.scrollIntoView?.({ block: 'nearest' });
    }
  };

  return (
    <div ref={anchorRef} className={`relative ${className ?? 'min-w-[12rem]'}`}>
      <button
        type="button"
        id={triggerId}
        aria-label={ariaLabel ? `${ariaLabel}: ${selected?.label ?? placeholder ?? 'Select…'}` : undefined}
        aria-labelledby={!ariaLabel && label ? `${labelId} ${valueId}` : undefined}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        onKeyDown={(event) => {
          if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
            event.preventDefault();
            startAt.current = ['ArrowUp', 'End'].includes(event.key) ? 'last' : 'first';
            setOpen(true);
          }
        }}
        title={selected?.label ?? undefined}
        onClick={() => { startAt.current = null; setOpen((prev) => !prev); }}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        className={`flex h-10 w-full items-center justify-between gap-2 rounded-lg border bg-white px-3 text-left transition-colors focus:outline-none focus:ring-4 ${
          invalid
            ? 'border-amber-400 ring-amber-100 hover:border-amber-500 focus:ring-amber-100'
            : 'border-slate-200 hover:border-slate-300 focus:ring-blue-100'
        }`}
      >
        <span className="min-w-0">
          {label && <span id={labelId} className="block text-[11px] font-medium text-slate-500">{label}</span>}
          <span
            id={valueId}
            className={`block truncate text-sm font-medium ${
              selected ? 'text-slate-700' : 'text-slate-400'
            }`}
          >
            {selected && protect && selected.value ? (
              <span translate="no" className="notranslate">
                {selected.label}
              </span>
            ) : (
              (selected?.label ?? placeholder ?? 'Select…')
            )}
          </span>
        </span>
        <ChevronDown
          size={16}
          className={`shrink-0 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open &&
        panelStyle &&
        createPortal(
          <div
            ref={panelRef}
            id={listId}
            tabIndex={-1}
            aria-labelledby={triggerId}
            onKeyDown={navigateOptions}
            role="listbox"
            style={panelStyle}
            className="z-[200] overflow-auto rounded-lg border border-slate-200 bg-white p-1 shadow-xl"
          >
            {withSearch && (
              <div className="sticky top-0 -mx-1 -mt-1 mb-1 border-b border-slate-100 bg-white px-2 pb-2 pt-2">
                <div className="relative">
                  <Search
                    size={14}
                    className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400"
                  />
                  <input
                    aria-label={label || ariaLabel ? `Search ${(label ?? ariaLabel)?.toLowerCase()}` : 'Search options'}
                    type="text"
                    value={query}
                    onChange={(event) => {
                      setQuery(event.target.value);
                      onSearch?.(event.target.value);
                    }}
                    placeholder="Search…"
                    className="h-8 w-full rounded-md border border-slate-200 pl-8 pr-2 text-sm outline-none focus:border-blue-500"
                  />
                </div>
              </div>
            )}

            {shown.length === 0 && (
              <p className="px-3 py-6 text-center text-sm text-slate-400">Nothing matches.</p>
            )}

            {shown.map((option) => {
              const isSelected = option.value === value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="option"
                  tabIndex={-1}
                  aria-selected={isSelected}
                  aria-disabled={option.disabled || undefined}
                  disabled={option.disabled}
                  onClick={() => pick(option.value)}
                  className={`flex w-full items-start justify-between gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors ${
                    isSelected
                      ? 'bg-blue-50 font-semibold text-blue-700'
                      : option.disabled
                        ? 'cursor-not-allowed text-slate-400'
                        : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <span className="min-w-0">
                    <span
                      // "Any service" is the interface talking, and that may be translated
                      className={protect && option.value ? 'notranslate block' : 'block'}
                      translate={protect && option.value ? 'no' : undefined}
                    >
                      {option.label}
                    </span>
                    {option.description && (
                      <span
                        className={`mt-0.5 block text-xs font-normal leading-snug ${
                          isSelected ? 'text-blue-600/80' : 'text-slate-500'
                        }`}
                      >
                        {option.description}
                      </span>
                    )}
                  </span>
                  {isSelected && <Check size={15} className="mt-0.5 shrink-0 text-blue-600" />}
                </button>
              );
            })}
            {footnote}
          </div>,
          document.body
        )}
    </div>
  );
};

export default Select;

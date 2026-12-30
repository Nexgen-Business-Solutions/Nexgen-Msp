import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { FilterState } from '@/shared/components/FilterBar';
import { usePortalFilters } from '../store/usePortalFilters';

/** URL-backed list state survives detail visits, refresh and browser Back. */
export function usePortalListContext(empty: FilterState) {
  const [params, setParams] = useSearchParams();
  const customer = usePortalFilters((state) => state.customer);
  const mismatch = Boolean(params.get('scope') && customer && params.get('scope') !== customer);
  useEffect(() => {
    if (mismatch) setParams({}, { replace: true });
  }, [mismatch, setParams]);
  const current = mismatch ? new URLSearchParams() : params;
  const filters = Object.fromEntries(Object.keys(empty).map((key) => [key, current.get(key) ?? empty[key]]));
  const nonnegative = (value: string | null, fallback: number) => {
    const parsed = value === null ? fallback : Number(value);
    return Number.isSafeInteger(parsed) && parsed >= 0 ? parsed : fallback;
  };
  const patch = (changes: Record<string, string | number | undefined>, resetPage = false) => {
    const next = new URLSearchParams(current);
    for (const [key, value] of Object.entries(changes)) {
      if (value === undefined || value === '') next.delete(key);
      else next.set(key, String(value));
    }
    if (resetPage) next.delete('start');
    if (customer) next.set('scope', customer);
    setParams(next, { replace: true });
  };
  return {
    filters,
    search: current.get('q') ?? '',
    start: nonnegative(current.get('start'), 0),
    pageLength: nonnegative(current.get('rows'), 20) || 20,
    setSearch: (value: string) => patch({ q: value }, true),
    setFilters: (value: FilterState) => patch(Object.fromEntries(Object.keys(empty).map((key) => [key, typeof value[key] === 'string' ? value[key] : ''])), true),
    setStart: (value: number) => patch({ start: Math.max(0, value) || undefined }),
    setPageLength: (value: number) => patch({ rows: value }, true),
  };
}

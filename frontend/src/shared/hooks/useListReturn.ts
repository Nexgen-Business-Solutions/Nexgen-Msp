import { useLocation, useSearchParams } from 'react-router-dom';

/** Only a local matching register may be a detail screen's return destination. */
export function safeListReturn(search: string, register: '/msp/users' | '/msp/devices') {
  const candidate = new URLSearchParams(search).get('returnTo');
  if (!candidate) return register;
  try {
    const url = new URL(candidate, 'https://msp.local');
    if (url.origin !== 'https://msp.local' || url.pathname !== register) return register;
    url.searchParams.delete('returnTo');
    return `${url.pathname}${url.search}`;
  } catch { return register; }
}

export function useListDetailLink() {
  const location = useLocation();
  return (detail: string) => `${detail}${detail.includes('?') ? '&' : '?'}returnTo=${encodeURIComponent(location.pathname + location.search)}`;
}

export function useListReturn(register: '/msp/users' | '/msp/devices') {
  const [params] = useSearchParams();
  return safeListReturn(params.toString(), register);
}

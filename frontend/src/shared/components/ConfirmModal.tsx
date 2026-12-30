import React from 'react';
import { useOverlayLayer } from '@/shared/hooks/useOverlayLayer';
import { createPortal } from 'react-dom';
import { AlertTriangle, Info, X } from 'lucide-react';

export type ConfirmTone = 'danger' | 'warning' | 'info';

export type ConfirmModalProps = {
  open: boolean;
  title: string;
  description?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: ConfirmTone;
  loading?: boolean;
  error?: string | null;
  onConfirm: () => void;
  onCancel: () => void;
  /** what exactly is about to change, when a sentence is not enough */
  children?: React.ReactNode;
};

const toneStyles: Record<
  ConfirmTone,
  { icon: typeof AlertTriangle; gradient: string; iconColor: string; button: string }
> = {
  danger: {
    icon: AlertTriangle,
    gradient: 'bg-red-50',
    iconColor: 'text-red-600',
    button: 'bg-red-600 hover:bg-red-700 shadow-red-600/20',
  },
  warning: {
    icon: AlertTriangle,
    gradient: 'bg-amber-50',
    iconColor: 'text-amber-600',
    button: 'bg-amber-600 hover:bg-amber-700 shadow-amber-600/20',
  },
  info: {
    icon: Info,
    gradient: 'bg-blue-50',
    iconColor: 'text-blue-600',
    button: 'bg-blue-600 hover:bg-blue-700 shadow-blue-600/20',
  },
};

const ConfirmModal: React.FC<ConfirmModalProps> = ({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  tone = 'danger',
  loading = false,
  error,
  onConfirm,
  onCancel,
  children,
}) => {
  const contentRef = React.useRef<HTMLDivElement>(null);
  const titleId = React.useId();
  const descriptionId = React.useId();
  useOverlayLayer({ open, content: contentRef, modal: true, onEscape: () => { if (!loading) onCancel(); } });

  if (!open) return null;

  const { icon: Icon, gradient, iconColor, button } = toneStyles[tone];

  return createPortal(
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center overflow-y-auto bg-slate-900/40 p-4 backdrop-blur-[1px] sm:p-8"
      onMouseDown={() => !loading && onCancel()}
    >
      <div
        ref={contentRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        className="relative my-auto w-full max-w-md overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <button
          type="button"
          onClick={() => !loading && onCancel()}
          aria-label="Close confirmation"
          disabled={loading}
          className="absolute right-3 top-3 flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600"
        >
          <X size={16} />
        </button>

        <div className="px-6 pb-2 pt-6">
          <div className="flex items-start gap-3.5">
            <span
              className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${gradient}`}
            >
              <Icon size={20} className={iconColor} strokeWidth={2.2} />
            </span>
            <div className="min-w-0 pt-0.5">
              <h2 id={titleId} className="text-base font-bold text-slate-900">
                {title}
              </h2>
              {description && (
                <p id={descriptionId} className="mt-1.5 text-sm leading-relaxed text-slate-500">{description}</p>
              )}
              {children}
              {error && (
                <p role="alert" className="mt-3 whitespace-pre-line rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-sm font-medium text-red-700">
                  {error}
                </p>
              )}
            </div>
          </div>
        </div>

        <div className="flex items-center justify-end gap-2 px-6 pb-6 pt-4">
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            className="rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={loading}
            className={`flex min-w-[6rem] items-center justify-center rounded-lg px-4 py-2.5 text-sm font-semibold text-white shadow-lg transition-colors disabled:cursor-not-allowed disabled:opacity-70 ${button}`}
          >
            {loading ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            ) : (
              confirmLabel
            )}
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};

export default ConfirmModal;

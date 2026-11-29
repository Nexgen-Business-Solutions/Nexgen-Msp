import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { FileSearch, FileText, Plus, Receipt, SearchX, TriangleAlert } from 'lucide-react';
import FilterBar, { type FilterState } from '@/shared/components/FilterBar';
import TablePagination from '@/shared/components/TablePagination';
import type { BillingAction, BillingWorkspaceRow } from '@/lib/api/internal';
import { useBillingWorkspace } from '../hooks/useBilling';
import { useMspContracts } from '../hooks/useMspContracts';
import PastCoverageModal from '../components/PastCoverageModal';
import {
  Card,
  CardHead,
  Empty,
  Foot,
  Pill,
  RowChevron,
  Td,
  Th,
  btn,
  btnPrimary,
  openRowClass,
  rowClass,
} from '../components/billing/ui';
import { day, money } from '../components/billing/format';

const STATUS_FILTERS = [
  { value: '', label: 'All statuses', tabs: ['runs', 'invoices'] },
  { value: 'open', label: 'Open or draft', tabs: ['runs', 'invoices'] },
  { value: 'awaiting', label: 'Awaiting approval', tabs: ['runs'] },
  { value: 'posted', label: 'Posted or paid', tabs: ['runs', 'invoices'] },
  { value: 'issue', label: 'Exceptions or disputed', tabs: ['runs'] },
];

type Figures = NonNullable<ReturnType<typeof useBillingWorkspace>['data']>['figures'];

/** The cuts of the runs people reach for, one click each, with the count the page already has. */
const VIEWS: {
  id: string;
  label: string;
  status: string;
  count?: keyof Figures;
  /** a count above zero here is something to clear up, not just a number */
  alert?: boolean;
}[] = [
  { id: 'all', label: 'All runs', status: '', count: 'runs' },
  { id: 'open', label: 'Open or draft', status: 'open' },
  { id: 'awaiting', label: 'Awaiting approval', status: 'awaiting', count: 'awaiting' },
  { id: 'issue', label: 'Exceptions or disputed', status: 'issue', count: 'blocked', alert: true },
  { id: 'posted', label: 'Posted or paid', status: 'posted' },
];

const RUN_COLUMNS = [
  'Run',
  'Customer',
  'Period',
  'Lines',
  'Exceptions',
  'Total',
  'Sales invoice',
  'Status',
  '',
];

const INVOICE_COLUMNS = [
  'Sales invoice',
  'Customer',
  'Issued / due',
  'Total',
  'Outstanding',
  'Source',
  'Billing run',
  'Status',
  '',
];

/** What each proposed operation is called, and what its button offers to do about it. */
const OPERATIONS: Record<BillingAction['kind'], { label: string; tone: 'blue' | 'amber' | 'purple'; cta: string }> = {
  period: { label: 'Regular billing', tone: 'blue', cta: 'Prepare run' },
  additions: { label: 'Additions', tone: 'amber', cta: 'Bill additions' },
  credit_note: { label: 'Credit note', tone: 'purple', cta: 'Review credit' },
};

const statusTone = (status: string) => {
  if (['Paid', 'Invoiced'].includes(status)) return 'green' as const;
  // a document somebody stopped: said in the one colour nobody reads as progress
  if (status === 'Cancelled') return 'red' as const;
  if (['Draft', 'Validating', 'Invoice Drafted'].includes(status)) return 'gray' as const;
  if (['Unpaid', 'Overdue', 'Ready for Approval', 'Exception'].includes(status)) return 'amber' as const;
  if (status === 'Return' || status === 'Credit Note Issued') return 'purple' as const;

  return 'blue' as const;
};

/** Where a proposed operation stands today, which is what decides who opens it now. */
const actionState = (action: BillingAction) => {
  if (action.open_run) return { label: 'Draft in progress', tone: 'blue' as const };
  if (action.kind === 'credit_note') {
    return action.proven === false
      ? { label: 'Needs review', tone: 'amber' as const }
      : { label: 'Owed back', tone: 'gray' as const };
  }
  if (action.kind === 'additions') return { label: 'Left off the invoice', tone: 'gray' as const };
  if (action.state === 'Overdue') {
    return {
      label: action.days_left != null ? `Overdue · ${Math.abs(action.days_left)}d` : 'Overdue',
      tone: 'red' as const,
    };
  }
  if (action.state === 'Never billed') return { label: 'Never billed', tone: 'amber' as const };
  if (action.state === 'Due soon') {
    return {
      label: action.days_left != null ? `Due in ${action.days_left}d` : 'Due soon',
      tone: 'gray' as const,
    };
  }

  return { label: 'Scheduled', tone: 'gray' as const };
};

/**
 * Billing, as the approved R04 design draws it.
 *
 * The figures and the work waiting sit above two lists that answer two different
 * questions: what this application has drawn, and what the accounting desk holds whether
 * it drew it or not. Every operation starts from a line here and runs through one wizard.
 */
export default function Billing() {
  const navigate = useNavigate();
  const [tab, setTab] = useState<'runs' | 'invoices'>('runs');
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const [recording, setRecording] = useState(false);
  // only the reconciliation screen needs the list of companies, so it is read with it
  const contracts = useMspContracts(recording ? {} : { status: '__none__' });

  const workspace = useBillingWorkspace({
    tab,
    search: search.trim() || undefined,
    status: status || undefined,
    page,
  });

  const data = workspace.data;
  const figures = data?.figures;
  const totals = (figures?.invoiced_totals ?? []).map(
    (entry) => `${entry.amount.toLocaleString()} ${entry.currency}`.trim()
  );
  // a contract already covered well into the future is not work waiting to be done
  const actions = (data?.actions ?? []).filter(
    (action) => action.kind !== 'period' || action.state !== 'Scheduled' || action.open_run
  );
  const rows = data?.rows ?? [];
  const columns = tab === 'runs' ? RUN_COLUMNS : INVOICE_COLUMNS;

  const start = (operation: BillingAction) => {
    if (operation.open_run) {
      navigate(`/msp/billing/${encodeURIComponent(operation.open_run)}`);
      return;
    }

    // the window of the operation itself: a catch-up must never open on the next cycle.
    // A proposal raised here opens as the proposal it is — its lines ticked, waiting to be
    // validated — never as a blank charge for somebody to cut.
    navigate(
      `/msp/billing/new?kind=${operation.kind}` +
        `&contract=${encodeURIComponent(operation.contract)}` +
        `&start=${operation.period_start ?? operation.run_start}` +
        `&end=${operation.period_end ?? operation.run_end}` +
        (operation.kind === 'credit_note' ? '&scope=detected' : '') +
        (operation.run ? `&against=${encodeURIComponent(operation.run)}` : '')
    );
  };

  const look = (value: string) => {
    const next = value as 'runs' | 'invoices';
    const keeps = STATUS_FILTERS.find((entry) => entry.value === status);

    setTab(next);
    if (keeps && !keeps.tabs.includes(next)) setStatus('');
    setPage(1);
  };

  const clear = () => {
    setSearch('');
    setStatus('');
    setPage(1);
  };

  /** A quick view and the rows behind it: the list on exactly what it counted. */
  const narrow = (to: string) => {
    setTab('runs');
    setStatus(to);
    setPage(1);
  };

  return (
    <div className="space-y-6 px-6 pb-6 pt-5">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 py-1" aria-label="Quick views">
          {VIEWS.map((view) => {
            const selected = tab === 'runs' && status === view.status;
            const value = view.count ? figures?.[view.count] : undefined;

            return (
              <button
                key={view.id}
                type="button"
                aria-pressed={selected}
                onClick={() => narrow(view.status)}
                className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-control px-3.5 py-2 text-sm font-medium transition-colors ${
                  selected
                    ? 'bg-blue-500 text-white'
                    : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                {view.label}
                {typeof value === 'number' && (
                  <span
                    className={`rounded-full px-1.5 text-xs font-semibold tabular-nums ${
                      selected
                        ? 'bg-white/20 text-white'
                        : view.alert && value > 0
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {value}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {/* a charge raised before this application leaves nothing to credit against, so
              it is written down here first */}
          <button type="button" onClick={() => setRecording(true)} className={btn}>
            <FileSearch size={14} />
            Record past coverage
          </button>
          <button
            type="button"
            onClick={() => navigate('/msp/billing/new')}
            className={btnPrimary}
          >
            <Plus size={14} />
            New billing run
          </button>
        </div>
      </div>

      {/* the figures that are not a cut of the list, said in one line rather than in cards */}
      <p className="-mt-3 flex flex-wrap items-baseline gap-x-1.5 gap-y-1 text-sm text-slate-500">
        {workspace.isLoading ? (
          <span>Reading the figures…</span>
        ) : (
          <>
            <span>Invoiced across every run:</span>
            <strong className="font-semibold tabular-nums text-slate-900">{totals[0] ?? '0'}</strong>
            {totals.length > 1 && (
              <span className="font-medium tabular-nums text-slate-700">{`+ ${totals.slice(1).join(' · ')}`}</span>
            )}
            <span aria-hidden className="text-slate-300">·</span>
            <span>{`${figures?.settled ?? 0} invoiced or drafted`}</span>
            <span aria-hidden className="text-slate-300">·</span>
            <span className={figures?.blocked_lines ? 'font-medium text-amber-700' : undefined}>
              {`${figures?.blocked_lines ?? 0} lines to resolve`}
            </span>
          </>
        )}
      </p>

      {(workspace.isLoading || actions.length > 0) && (
        <Card>
          <CardHead
            title="Ready to bill"
            hint="Worked out from each contract's billing schedule and service history."
            count={workspace.isLoading ? '…' : actions.length}
          />
          <div className="max-h-[52vh] overflow-auto">
            <table className="w-full">
              <thead>
                <tr>
                  <Th>What</Th>
                  <Th>Customer / contract</Th>
                  <Th>Period</Th>
                  <Th align="right">Lines</Th>
                  <Th align="right">Estimated amount</Th>
                  <Th>Status</Th>
                  <Th align="right" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {workspace.isLoading && (
                  <Empty span={7} loading>
                    Reading the contracts…
                  </Empty>
                )}
                {actions.map((action) => {
                  const operation = OPERATIONS[action.kind];
                  const state = actionState(action);
                  const cta = action.open_run
                    ? 'Continue run'
                    : action.kind === 'additions' &&
                        !actions.some(
                          (other) => other.kind === 'period' && other.contract === action.contract
                        )
                      ? 'Bill additions'
                      : operation.cta;

                  return (
                    <tr
                      key={`${action.contract}-${action.kind}`}
                      className={rowClass}
                    >
                      <Td>
                        <Pill tone={operation.tone}>{operation.label}</Pill>
                      </Td>
                      <Td className="max-w-[20rem] whitespace-normal">
                        <p className="truncate text-sm font-semibold text-slate-900">
                          {action.customer}
                        </p>
                        <p className="truncate text-xs text-slate-500">
                          {[
                            action.contract,
                            [action.frequency, action.timing].filter(Boolean).join(' / '),
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                        </p>
                      </Td>
                      <Td className="tabular-nums">
                        {day(action.period_start)} – {day(action.period_end)}
                      </Td>
                      <Td align="right" className="tabular-nums">
                        {action.lines}
                      </Td>
                      <Td align="right" className="tabular-nums">
                        <strong className="font-semibold text-slate-900">
                          {action.amount === null
                            ? '—'
                            : money(action.amount, action.currency)}
                        </strong>
                      </Td>
                      <Td>
                        <Pill tone={state.tone}>{state.label}</Pill>
                      </Td>
                      <Td align="right">
                        <button
                          type="button"
                          onClick={() => start(action)}
                          className={
                            action.kind === 'period' && !action.open_run ? btnPrimary : btn
                          }
                        >
                          {cta} →
                        </button>
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <FilterBar
        values={{ status } as FilterState}
        search={search}
        searchPlaceholder={
          tab === 'runs'
            ? 'Search by customer, run or invoice'
            : 'Search by invoice or customer'
        }
        subtitle="Narrow the list further."
        inline={['status']}
        onSearch={(value) => {
          setSearch(value);
          setPage(1);
        }}
        onApply={(values) => {
          setStatus((values.status as string) ?? '');
          setPage(1);
        }}
        onClear={clear}
        fields={[
          {
            key: 'status',
            label: 'Status',
            kind: 'select',
            allLabel: 'All statuses',
            options: STATUS_FILTERS.filter((entry) => entry.value && entry.tabs.includes(tab)).map(
              (entry) => ({ value: entry.value, label: entry.label })
            ),
          },
        ]}
      />

      <Card>
        <div className="flex items-center gap-2 overflow-x-auto border-b border-slate-200 px-5">
          {(
            [
              ['runs', 'Billing runs', data?.counts.runs],
              ['invoices', 'Sales invoices', data?.counts.invoices],
            ] as const
          ).map(([value, label, count]) => (
            <button
              key={value}
              type="button"
              onClick={() => look(value)}
              className={`-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-4 text-sm font-semibold transition-colors ${
                tab === value
                  ? 'border-blue-500 text-blue-700'
                  : 'border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              {label}
              {count !== undefined && (
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-medium tabular-nums ${
                    tab === value ? 'bg-blue-50 text-blue-700' : 'bg-slate-100 text-slate-500'
                  }`}
                >
                  {count}
                </span>
              )}
            </button>
          ))}
        </div>

        <div className="max-h-[62vh] overflow-auto">
          <table className="w-full">
            <thead>
              <tr>
                {columns.map((column, index) => (
                  <Th
                    key={column || index}
                    align={
                      (tab === 'runs' && [3, 4, 5].includes(index)) ||
                      (tab === 'invoices' && [3, 4].includes(index))
                        ? 'right'
                        : 'left'
                    }
                  >
                    {column}
                  </Th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {workspace.isLoading && (
                <Empty span={columns.length} loading>
                  Loading…
                </Empty>
              )}
              {workspace.error instanceof Error && (
                <tr>
                  <td colSpan={columns.length} className="px-5 py-10">
                    <div className="flex items-center justify-center gap-3 text-sm text-red-700">
                      <span className="grid size-9 place-items-center rounded-full bg-red-50 text-red-600 ring-1 ring-red-100">
                        <TriangleAlert className="size-[18px]" strokeWidth={1.75} />
                      </span>
                      {workspace.error.message}
                    </div>
                  </td>
                </tr>
              )}
              {!workspace.isLoading && !workspace.error && rows.length === 0 && (
                <Empty span={columns.length} icon={search || status ? SearchX : tab === 'runs' ? FileText : Receipt}>
                  {tab === 'runs' ? 'No run matches.' : 'No invoice matches.'}
                  {(search || status) && (
                    <button
                      type="button"
                      onClick={clear}
                      className="ml-3 font-medium text-blue-600 transition-colors hover:text-blue-700"
                    >
                      Clear search and filters
                    </button>
                  )}
                </Empty>
              )}
              {!workspace.isLoading &&
                rows.map((row) =>
                  tab === 'runs' ? (
                    <RunRow key={row.name} row={row} navigate={navigate} />
                  ) : (
                    <InvoiceRow key={row.name} row={row} navigate={navigate} />
                  )
                )}
            </tbody>
          </table>
        </div>

        <Foot
          left={
            tab === 'runs'
              ? `${data?.total ?? 0} billing run${(data?.total ?? 0) === 1 ? '' : 's'}`
              : `${data?.total ?? 0} sales invoice${(data?.total ?? 0) === 1 ? '' : 's'} · including those not drawn from a billing run`
          }
          right={tab === 'runs' ? 'Runs prepared here' : 'Every sales invoice in ERPNext'}
        />

        {(data?.total ?? 0) > (data?.page_length ?? 20) && (
          <div className="px-5 pb-4">
            <TablePagination
              start={((data?.page ?? 1) - 1) * (data?.page_length ?? 20)}
              pageLength={data?.page_length ?? 20}
              total={data?.total ?? 0}
              loading={workspace.isFetching}
              onPrevious={() => setPage((current) => Math.max(1, current - 1))}
              onNext={() => setPage((current) => current + 1)}
            />
          </div>
        )}
      </Card>

      <PastCoverageModal
        open={recording}
        customers={[...new Set((contracts.data ?? []).map((row) => row.customer))]
          .sort()
          .map((value) => ({ value, label: value }))}
        onClose={() => setRecording(false)}
        onRecorded={(run) => {
          setRecording(false);
          navigate(`/msp/billing/${run}`);
        }}
      />
    </div>
  );
}

const RunRow = ({
  row,
  navigate,
}: {
  row: BillingWorkspaceRow;
  navigate: (to: string) => void;
}) => (
  <tr
    tabIndex={0}
    onClick={() => navigate(`/msp/billing/${row.name}`)}
    onKeyDown={(event) => {
      if (event.key === 'Enter') navigate(`/msp/billing/${row.name}`);
    }}
    className={openRowClass}
  >
    <Td>
      <p className="text-sm font-semibold text-slate-900">{row.name}</p>
      <p className="text-xs text-slate-500">{row.kind}</p>
    </Td>
    <Td className="max-w-[16rem] truncate">{row.customer}</Td>
    <Td className="tabular-nums">
      {day(row.period_start)} – {day(row.period_end)}
    </Td>
    <Td align="right" className="tabular-nums">
      {row.lines}
    </Td>
    <Td align="right">
      {row.exceptions ? (
        <Pill tone="amber">{row.exceptions}</Pill>
      ) : (
        <span className="text-slate-300">—</span>
      )}
    </Td>
    <Td align="right" className="font-semibold tabular-nums text-slate-900">
      {money(row.amount, row.currency)}
    </Td>
    <Td>{row.sales_invoice || <span className="text-slate-300">—</span>}</Td>
    <Td>
      <div className="flex items-center gap-1.5">
        <Pill tone={statusTone(row.status)}>{row.status}</Pill>
        {row.disputed && <Pill tone="red">Disputed</Pill>}
        {row.needs_reconciliation && (
          <Pill tone="amber" title="This run and ERPNext do not agree. Open it to reconcile.">
            Out of sync
          </Pill>
        )}
      </div>
    </Td>
    <RowChevron />
  </tr>
);

const InvoiceRow = ({
  row,
  navigate,
}: {
  row: BillingWorkspaceRow;
  navigate: (to: string) => void;
}) => (
  <tr
    tabIndex={0}
    onClick={() => navigate(`/msp/billing/invoices/${encodeURIComponent(row.name)}`)}
    onKeyDown={(event) => {
      if (event.key === 'Enter') navigate(`/msp/billing/invoices/${encodeURIComponent(row.name)}`);
    }}
    className={openRowClass}
  >
    <Td>
      <p className="text-sm font-semibold text-slate-900">{row.name}</p>
      {row.is_return && <p className="text-xs font-medium text-violet-600">Credit note</p>}
    </Td>
    <Td className="max-w-[16rem] truncate">{row.customer}</Td>
    <Td className="tabular-nums">
      {day(row.posting_date)}
      <span className="block text-xs text-slate-500">Due {day(row.due_date)}</span>
    </Td>
    <Td align="right" className="font-semibold tabular-nums text-slate-900">
      {money(row.amount, row.currency)}
    </Td>
    <Td align="right" className="tabular-nums">
      {money(row.outstanding, row.currency)}
    </Td>
    <Td>
      <Pill tone={row.origin === 'MSP' ? 'blue' : 'gray'}>
        {row.origin === 'MSP' ? 'MSP billing' : 'ERPNext / historical'}
      </Pill>
    </Td>
    <Td>{row.billing_run || <span className="text-slate-300">—</span>}</Td>
    <Td>
      <Pill tone={statusTone(row.status)}>{row.status}</Pill>
    </Td>
    <RowChevron />
  </tr>
);

import type { DatedServiceState } from './serviceState';
import { download, get, post, postForm } from './client';
import type {
  Paginated,
  Mentionable,
  RequestComment,
  RequestConversation,
  RequestSubjectSnapshot,
  RequestActionGroupSnapshot,
  SelectableClientUser,
  SelectableDevice,
  SelectablePage,
} from './portal';
import type { RequestedEntityPresentation, RequestRelationship } from './requestPresentation';

const BASE = 'nexgen_msp.api.internal.endpoints.v1';

export type RequestFilterOptions = {
  customers: string[];
  statuses: string[];
  open_statuses: string[];
  request_types: string[];
  priorities: string[];
  is_admin: boolean;
};

export type RequestStats = {
  open: number;
  urgent_open: number;
  ageing_open: number;
  under_review: number;
  awaiting_review: number;
  in_progress: number;
  completed: number;
  by_status: Record<string, number>;
};

export type RequestRow = {
  name: string;
  customer: string;
  request_type: string;
  status: string;
  priority: string;
  source: string;
  requester: string | null;
  billing_run: string | null;
  creation: string;
  /** the day and hour it reached Nexgen, which is not the day it was opened */
  submitted_on: string;
  modified: string;
  line_count: number;
  pending_lines: number;
  users: string | null;
  age_hours: number;
};

export type RequestAction = {
  action: string;
  label: string;
  needs_reason: boolean;
};

export type RequestDetailLine = {
  idx: number;
  action: string;
  /** what the customer built this line from: the person, and the act they added */
  subject_key: string | null;
  action_group_key: string | null;
  /** the operation the line asks for, and who it names when it is about a machine */
  operation_code: string | null;
  operation_payload: string | null;
  state_snapshot: string | null;
  requested_holder: string | null;
  requested_holder_name: string | null;
  action_label: string | null;
  action_description: string | null;
  target_scope: string;
  service_scope: string;
  client_user: string | null;
  requested_client_user?: string | null;
  requested_device?: string | null;
  /** the person a machine still to be prepared is for, when the line names no person itself */
  requested_for_user?: string | null;
  client_user_name: string | null;
  client_user_department: string | null;
  managed_device: string | null;
  device_hostname: string | null;
  device_type: string | null;
  device_holder: string | null;
  requested_service: string;
  requested_service_name: string | null;
  requested_quantity: number;
  requested_effective_date: string | null;
  comment: string | null;
  device_serial: string | null;
  client_username: string | null;
  needs_serial: boolean;
  needs_username: boolean;
  line_status: string;
  rejection_reason: string | null;
};

export type RequestDetail = {
  closure_summary?: import('./requestClosure').RequestClosure | null;
  name: string;
  customer: string;
  billing_run: string | null;
  request_type: string;
  status: string;
  priority: string;
  details?: string | null;
  source: string;
  requester: string | null;
  requester_name: string | null;
  creation: string;
  modified: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  rejection_reason: string | null;
  lines: RequestDetailLine[];
  available_actions: RequestAction[];
  can_decide_lines: boolean;
  can_start: boolean;
  review: RequestReview | null;
  people?: Record<string, PersonFacts>;
  /** the people and the acts the customer built, when the request was raised from the request builder */
  subjects?: RequestSubjectSnapshot[];
  action_groups?: RequestActionGroupSnapshot[];
};

export type PersonFacts = {
  name: string;
  full_name: string;
  department: string | null;
  email: string | null;
  username: string | null;
  lifecycle_status: string;
  start_date: string | null;
  disabled_date: string | null;
  devices: { name: string; hostname: string | null; serial_number: string | null; device_type: string | null; from_date: string | null }[];
  services: {
    name: string;
    service_name: string;
    status: string;
    assignment_scope?: string;
    managed_device?: string | null;
    hostname?: string | null;
  }[];
  open_requests: { name: string; status: string }[];
};

export type RequestReview = {
  has_contract: boolean;
  contract_status: string | null;
  contract_active: boolean;
  currency: string | null;
  shows_rates: boolean;
  lines: { idx: number; priced: boolean; rate: number | null; duplicate: string | null }[];
};

export type RequestListParams = {
  search?: string;
  status?: string;
  priority?: string;
  request_type?: string;
  customer?: string;
  scope?: string;
  start?: number;
  page_length?: number;
};

export const getRequestFilterOptions = (signal?: AbortSignal) =>
  get<RequestFilterOptions>(`${BASE}.get_request_filter_options`, undefined, signal);

export const getRequestStats = (params: RequestListParams = {}, signal?: AbortSignal) =>
  get<RequestStats>(`${BASE}.get_request_stats`, params, signal);

export const listRequests = (params: RequestListParams = {}, signal?: AbortSignal) =>
  get<Paginated<RequestRow>>(`${BASE}.list_requests`, params, signal);

export const getRequest = (name: string, signal?: AbortSignal) =>
  get<RequestDetail>(`${BASE}.get_request`, { name }, signal);

export const runRequestAction = (payload: {
  name: string;
  action: string;
  reason?: string;
  remaining_work_disposition?: string;
  follow_up_owner?: string;
}) =>
  post<RequestDetail>(`${BASE}.run_request_action`, payload);

export const setRequestLineStatus = (payload: {
  name: string;
  idx: number;
  line_status: string;
  reason?: string;
}) => post<RequestDetail>(`${BASE}.set_request_line_status`, payload);

export type GroupOutcome<T> = {
  results: { ok: boolean; message: string | null; idx?: number; work_order?: string; code?: string | null }[];
  failed: number;
} & T;

export const setRequestLineStatuses = (payload: {
  name: string;
  idxs: number[];
  line_status: string;
  reason?: string;
}) =>
  post<GroupOutcome<{ decided: number; request: RequestDetail }>>(
    `${BASE}.set_request_line_statuses`,
    { ...payload, idxs: JSON.stringify(payload.idxs) }
  );

// ---------------------------------------------------------------- the technician's workbench

export type WorkChecklistItem = {
  name: string;
  idx: number;
  step: string;
  is_done: number;
  note: string | null;
};

export type WorkDeviceCard = {
  name: string;
  hostname: string | null;
  serial_number: string | null;
  device_type: string | null;
  status: string;
  assigned_client_user: string | null;
  holder_name?: string | null;
};

export type WorkDisplayStatus =
  | 'Ready'
  | 'Needs information'
  | 'Waiting for prerequisite'
  | 'Completed'
  | 'Failed'
  | 'Cancelled'
  | 'Blocked';

export type WorkTarget = {
  kind: 'client_user' | 'requested_client_user' | 'managed_device' | 'requested_device' | 'customer';
  name: string | null;
  requested_entity: string | null;
  label: string;
  sublabel: string | null;
  badge: 'NEW' | 'UNRESOLVED' | null;
};

export type WorkPrerequisite = {
  kind:
    | 'prepare_person'
    | 'prepare_holder'
    | 'prepare_device'
    | 'complete_username'
    | 'complete_serial'
    | 'complete_device_information';
  label: string;
  requested_entity: string | null;
};

export type WorkPrimaryAction = {
  operation_code: string;
  label: string;
  enabled: boolean;
};

export type WorkCard = {
  /** the act the customer added that this unit of work came from */
  action_group_key?: string | null;
  /** what this unit is still owed before it can run */
  requirements?: WorkRequirement[];
  name: string;
  plan_key: string;
  work_type: 'Service Action' | 'User Setup' | 'Device Provisioning' | 'Device Operation';
  action: string | null;
  /** the operation this work carries out, and what it was asked to do */
  operation_code: string | null;
  requested_holder?: string | null;
  requested_holder_name?: string | null;
  override_reason?: string | null;
  /** who holds the machine now, and who held it when the change was asked for */
  current_holder?: string | null;
  current_holder_name?: string | null;
  snapshot_holder?: string | null;
  snapshot_holder_name?: string | null;
  holder_changed?: boolean;
  status: string;
  target_scope: string | null;
  subject_key: string | null;
  device_requirement_key: string | null;
  request_line_name: string | null;
  request_line_idx: number;
  client_user: string | null;
  managed_device: string | null;
  service_item: string | null;
  service_name: string | null;
  source_service_assignment: string | null;
  effective_date: string | null;
  execution_notes: string | null;
  customer_visible_note: string | null;
  failure_reason: string | null;
  completed_by: string | null;
  completed_at: string | null;
  resulting_assignment: string | null;
  resulting_client_user: string | null;
  resulting_device: string | null;
  origin?: 'Request' | 'Technician' | null;
  technician_reason?: string | null;
  action_label?: string | null;
  service_scope?: string | null;
  checklist: WorkChecklistItem[];
  requested_client_user: string | null;
  requested_device: string | null;
  requested_holder_requested_client_user: string | null;
  display_status: WorkDisplayStatus;
  target: WorkTarget;
  relationship: RequestRelationship | null;
  primary_action: WorkPrimaryAction;
  prerequisite_action: WorkPrerequisite | null;
  dependency_label: string | null;
  ready: boolean;
  waiting_on: string | null;
  comment?: string | null;
  requested_quantity?: number | null;
  /** how much was running before this work put the service onto another assignment */
  previous_quantity?: number | null;
  asked_hostname?: string | null;
  asked_serial?: string | null;
  asked_device_type?: string | null;
  device: WorkDeviceCard | null;
  current: {
    name: string;
    operational_status: string;
    quantity: number;
    effective_start_date: string | null;
    effective_end_date: string | null;
    /** the last day already invoiced for this assignment, when it ever was */
    billed_to?: string | null;
  } | null;
};

export type WorkStage = {
  key: 'review' | 'execute' | 'verify' | 'complete';
  label: string;
  done: boolean;
  needed: boolean;
  state: 'done' | 'current' | 'todo' | 'skipped';
};

export type RequestContext = {
  customer: string;
  requester: string | null;
  requester_name: string | null;
  raised_at: string;
  requested_date: string | null;
  priority: string;
  people: number;
  lines: number;
  details: string | null;
  customer_approved: boolean;
};

export type RecapEntry = {
  /** the act the customer asked for, when this was one */
  action_group_key?: string | null;
  work_order: string;
  subject_key: string | null;
  subject: string | null;
  department: string | null;
  kind: 'requested' | 'technician' | 'object' | 'cancelled';
  title: string;
  detail: string;
  reason: string | null;
  at: string | null;
  by: string | null;
};

export type FulfilmentOutcome = {
  accepted: number;
  rejected: number;
  requested_done: number;
  unresolved_accepted: number;
  technician_added: number;
  technician_done: number;
  requested_client_users_total: number;
  requested_client_users_resolved: number;
  requested_devices_total: number;
  requested_devices_resolved: number;
  requested_cancelled?: number;
  requested_client_users_cancelled?: number;
  requested_devices_cancelled?: number;
};

export type ExecutionPlan = {
  request: string;
  customer: string;
  status: string;
  context: RequestContext;
  recap: RecapEntry[];
  outcome: FulfilmentOutcome;
  stages: { stages: WorkStage[]; current: WorkStage['key'] };
  action_groups: ActionWorkGroup[];
  requested_entities: RequestedEntityPresentation[];
  preparation: ExecutionPreparation;
  people: ExecutionPerson[];
  /** what the whole request is still waiting on, gathered per record */
  requirements?: WorkRequirement[];
  rejected: { idx: number; service: string; reason: string | null }[];
  summary: {
    people: number;
    devices: number;
    services: number;
    open: number;
    blocked: number;
    failed: number;
  };
  activity: { at: string; who: string; about: string | null; said: string }[];
};

export type ExecutionPreparation = {
  new_people: number;
  unresolved_devices: number;
  missing_usernames: number;
  missing_serials: number;
};

export type ExecutionPerson = {
  subject_key: string;
  full_name: string;
  department: string | null;
  is_new: boolean;
  client_user: string | null;
  managed_device?: string | null;
  requested_client_user: string | null;
  total: number;
  remaining: number;
};

export const getRequestExecutionPlan = (name: string, signal?: AbortSignal) =>
  get<ExecutionPlan>(`${BASE}.get_request_execution_plan`, { name }, signal);

/** What one unit of work is still owed, said by the server and never inferred on screen. */
export type WorkRequirement = {
  key: string;
  kind:
    | 'username'
    | 'serial_number'
    | 'requested_client_user'
    | 'requested_holder'
    | 'requested_device'
    | 'other';
  blocking: boolean;
  satisfied: boolean;
  owner_type?: string | null;
  owner_name?: string | null;
  owner_label?: string | null;
  owner_department?: string | null;
  owner_username?: string | null;
  owner_email?: string | null;
  owner_modified?: string | null;
  label: string;
  current_value?: string | null;
  reason: string;
  can_batch_edit: boolean;
  work_orders?: string[];
  /** the one unit of work a preparation row settles, and who it is for */
  work_order?: string | null;
  subject_key?: string | null;
};

export const saveRequiredIdentifiers = (payload: {
  request: string;
  values: {
    kind: string;
    owner: string;
    owner_type?: string | null;
    value: string;
    modified?: string | null;
  }[];
}) =>
  post<
    GroupOutcome<{ saved: number; plan: ExecutionPlan }> & {
      results: { owner: string; kind: string; ok: boolean; message: string | null; code: string | null }[];
    }
  >(`${BASE}.save_required_identifiers`, {
    request: payload.request,
    values: JSON.stringify(payload.values),
  });

export type ActionWorkGroup = {
  group_key: string | null;
  operation_code: string | null;
  label: string;
  scope_label: string | null;
  origin: 'Customer' | 'Technician';
  total: number;
  remaining: number;
  ready: number;
  needs_information: number;
  by_status: Record<string, number>;
  work: WorkCard[];
};

export const executeWorkOrders = (payload: {
  request: string;
  executions: { work_order: string; inputs?: Record<string, unknown> }[];
}) =>
  post<GroupOutcome<{ completed: number; skipped: number; plan: ExecutionPlan }>>(
    `${BASE}.execute_work_orders`,
    { request: payload.request, executions: JSON.stringify(payload.executions) }
  );

export type RequestedClientUserValues = {
  full_name?: string | null;
  department?: string | null;
  email?: string | null;
  username?: string | null;
  external_employee_id?: string | null;
  start_date?: string | null;
};

export type RequestedDeviceValues = {
  hostname?: string | null;
  device_type?: string | null;
  serial_number?: string | null;
  asset_tag?: string | null;
  manufacturer?: string | null;
  model?: string | null;
  operating_system?: string | null;
};

export type RequestedEntityOutcome = {
  entity: RequestedEntityPresentation;
  plan: ExecutionPlan;
};

export const saveRequestedClientUser = (payload: { name: string; values: RequestedClientUserValues }) =>
  post<RequestedEntityOutcome>(`${BASE}.save_requested_client_user`, {
    name: payload.name,
    values: JSON.stringify(payload.values),
  });

export const resolveRequestedClientUser = (payload: {
  name: string;
  mode: 'create' | 'existing';
  values?: RequestedClientUserValues;
  client_user?: string;
}) =>
  post<RequestedEntityOutcome>(`${BASE}.resolve_requested_client_user`, {
    name: payload.name,
    mode: payload.mode,
    ...(payload.values ? { values: JSON.stringify(payload.values) } : {}),
    ...(payload.client_user ? { client_user: payload.client_user } : {}),
  });

export const saveRequestedDevice = (payload: { name: string; values: RequestedDeviceValues }) =>
  post<RequestedEntityOutcome>(`${BASE}.save_requested_device`, {
    name: payload.name,
    values: JSON.stringify(payload.values),
  });

export const resolveRequestedDevice = (payload: {
  name: string;
  mode: 'existing' | 'new';
  values?: RequestedDeviceValues;
  managed_device?: string;
  interfaces?: DeviceInterface[];
}) =>
  post<RequestedEntityOutcome>(`${BASE}.resolve_requested_device`, {
    name: payload.name,
    mode: payload.mode,
    ...(payload.values ? { values: JSON.stringify(payload.values) } : {}),
    ...(payload.managed_device ? { managed_device: payload.managed_device } : {}),
    ...(payload.interfaces?.length ? { interfaces: JSON.stringify(payload.interfaces) } : {}),
  });

export const cancelRequestedClientUser = (payload: { name: string; reason: string }) =>
  post<RequestedEntityOutcome>(`${BASE}.cancel_requested_client_user`, payload);

export const cancelRequestedDevice = (payload: { name: string; reason: string }) =>
  post<RequestedEntityOutcome>(`${BASE}.cancel_requested_device`, payload);

export const listSelectableClientUsers = (
  customer: string,
  search?: string,
  signal?: AbortSignal,
  limit?: number
) =>
  get<SelectablePage<SelectableClientUser>>(
    `${BASE}.list_selectable_client_users`,
    { customer, ...(search ? { search } : {}), ...(limit ? { limit } : {}) },
    signal
  );

export const listSelectableDevices = (customer: string, search?: string, signal?: AbortSignal, limit?: number) =>
  get<SelectablePage<SelectableDevice>>(
    `${BASE}.list_selectable_devices`,
    { customer, ...(search ? { search } : {}), ...(limit ? { limit } : {}) },
    signal
  );

export type ItemIntegrityRow = {
  item_code: string;
  item_name: string | null;
  disabled: number;
  modified: string | null;
  modified_by: string | null;
  is_stock_item: number;
  is_sales_item: number;
  stock_uom: string | null;
  sales_uom: string | null;
  has_month_uom: boolean;
  month_conversion_factor: number | null;
  msp_service_scope: string | null;
  msp_invoice_label: string | null;
  msp_service_enabled: number;
  open_msp_assignments: number;
  historical_msp_assignments: number;
  msp_contract_references: number;
  msp_billing_line_references: number;
  import_mapping_reference: boolean;
  disabled_last_changed_at: string | null;
  disabled_last_changed_by: string | null;
  previous_disabled_value: number | string | null;
  stock_uom_last_changed_at: string | null;
  previous_stock_uom: string | null;
  sales_uom_last_changed_at: string | null;
  previous_sales_uom: string | null;
  evidence_level: 'HIGH' | 'MEDIUM' | 'LOW' | 'NONE';
  group: 'Safe to restore' | 'Needs review' | 'No change recommended';
  restorable: Record<string, { previous: string | number; current: string | number; changed_at: string; changed_by: string; source_of_evidence: string }>;
};

export type ItemIntegrityAudit = {
  rows: ItemIntegrityRow[];
  groups: Record<string, ItemIntegrityRow[]>;
  generated_at: string;
};

export type ItemRestoreResult = {
  results: { item: string; ok: boolean; code?: string; message?: string; restored?: Record<string, unknown> }[];
  restored: number;
  failed: number;
};

export const auditItemIntegrity = (signal?: AbortSignal) =>
  get<ItemIntegrityAudit>(`${BASE}.audit_item_integrity`, undefined, signal);

export const restoreItemState = (selections: { item: string; fields: Record<string, string | number> }[]) =>
  post<ItemRestoreResult>(`${BASE}.restore_item_state`, { selections });

export const resolveAccountAccess = (payload: {
  email: string;
  source?: 'contact' | 'permission';
  customers?: string[];
}) => post<TeamMemberDetail>(`${BASE}.resolve_account_access`, payload);

export const settleWorkDoneElsewhere = (name: string) =>
  post<ExecutionPlan>(`${BASE}.settle_request_work_done_elsewhere`, { name });

export const recordRequestActivity = (payload: {
  name: string;
  subject_key: string;
  label: string;
  detail?: string;
}) => post<ExecutionPlan>(`${BASE}.record_request_activity`, payload);

export const completeRequest = (payload: { name: string }) =>
  post<ExecutionPlan>(`${BASE}.complete_request`, payload);

export type DeviceInterface = {
  interface_type: string;
  mac_address: string;
};

export type ContextDevice = {
  name: string;
  hostname: string;
  device_type: string;
  status: string;
  assigned_client_user: string | null;
  assigned_date: string | null;
  interfaces?: DeviceInterface[];
};

export type AssignmentInfo = DatedServiceState & {
  name: string;
  assignment_scope: string;
  managed_device: string | null;
  operational_status: string;
  billing_status: string;
  effective_start_date: string | null;
};



export type DashboardQueueRow = {
  name: string;
  customer: string;
  request_type: string;
  status: string;
  priority: string;
  creation: string;
  age_hours: number;
  line_count: number;
  users: string | null;
};

export type DashboardPendingLine = {
  request: string;
  idx: number;
  action: string;
  customer: string;
  priority: string;
  user_name: string | null;
  holder_username: string | null;
  service: string;
  hostname: string | null;
  requested_effective_date: string | null;
  comment: string | null;
};

export type DashboardPortfolio = {
  customers: number;
  client_users: number;
  active_client_users: number;
  devices: number;
  active_services: number;
  billable_services: number;
  added_this_month: number;
  removed_this_month: number;
  rated_services: number;
  by_service: { service: string; total: number; billable: number }[];
};

export type InternalDashboard = {
  is_admin: boolean;
  requests: {
    open: number;
    urgent_open: number;
    ageing_open: number;
    awaiting_review: number;
    under_review: number;
    in_progress: number;
    completed: number;
    lines_to_execute: number;
    requests_to_execute: number;
  };
  queue: DashboardQueueRow[];
  pending_lines: DashboardPendingLine[];
  portfolio?: DashboardPortfolio;
};

export const getDashboard = (signal?: AbortSignal) =>
  get<InternalDashboard>(`${BASE}.get_dashboard`, undefined, signal);

export type UserFilterOptions = {
  customers: string[];
  departments: string[];
  services: { value: string; label: string }[];
  statuses: string[];
  coverage: string[];
};

export type UserStats = {
  active_users: number;
  without_device: number;
  disabled_with_personal_services: number;
  disabled_holding_device: number;
};

export type UserRow = {
  name: string;
  full_name: string;
  username: string | null;
  department: string | null;
  customer: string;
  lifecycle_status: string;
  start_date: string | null;
  disabled_date: string | null;
  email: string | null;
  remarks: string | null;
  services: string | null;
  inactive_service_names: string | null;
  hostnames: string | null;
  device_type: string | null;
  active_services: number;
  inactive_services: number;
  /** said apart, because "inactive" never said which of the two it meant */
  suspended_services: number;
  ended_services: number;
  personal_services: number;
  device_services: number;
  current_devices: number;
  open_requests: number;
  needs_attention: number;
  serial_numbers?: string | null;
  last_billed_on?: string | null;
  covered_until?: string | null;
};

export type UserDevice = {
  name: string;
  hostname: string;
  device_type: string;
  status: string;
  serial_number: string | null;
  assigned_date: string | null;
  retired_date: string | null;
  assigned_client_user: string | null;
  held_from?: string | null;
  held_until?: string | null;
  is_current?: boolean;
  interfaces?: DeviceInterface[];
};

export type UserDeviceHistory = Pick<
  UserDevice,
  'name' | 'hostname' | 'device_type' | 'status' | 'serial_number' | 'held_from' | 'held_until' | 'is_current'
> & { holder_record: string };

export type UserServiceRow = DatedServiceState & {
  /** an Item MSP once sold with no MSP service definition on file; internal screens only */
  legacy_service?: boolean;
  name: string;
  service_item: string;
  service_name: string;
  assignment_scope: string;
  managed_device: string | null;
  hostname: string | null;
  operational_status: string;
  billing_status: string;
  effective_start_date: string | null;
  effective_end_date: string | null;
  source_request: string | null;
  device_serial_number?: string | null;
  device_user_name?: string | null;
  last_billed_on?: string | null;
  quantity?: number | null;
  /** the day an open pause takes effect, which may still be ahead */
  suspended_from?: string | null;
};

export type CustomerRequestRef = {
  name: string;
  request_type: string;
  status: string;
  priority: string;
  source: string;
  requester: string | null;
  creation: string;
  customer: string;
};

export type RemarkEntry = {
  note: string;
  noted_on: string | null;
  noted_by: string | null;
  idx: number;
};

export type UserServiceEntry = DatedServiceState & {
  name: string;
  service_item: string;
  service_name: string;
  operational_status: string;
  billing_status: string | null;
  quantity: number | null;
  effective_start_date: string | null;
  effective_end_date: string | null;
  source_request: string | null;
  allowed_actions: string[];
  pending_request: string | null;
  last_billed_on?: string | null;
  /** the day an open pause takes effect, which may still be ahead */
  suspended_from?: string | null;
};

/**
 * One service as a person's page reads it, in any state.
 *
 * A Device service appears once per spell the person held its machine, and only for the days
 * that spell and the service overlap: `association_until` is when the person stopped being
 * associated with it, not when the service ended.
 */
export type UserPortfolioEntry = UserServiceEntry & {
  assignment: string;
  assignment_scope: 'User' | 'Device';
  managed_device: string | null;
  hostname: string | null;
  device_serial_number?: string | null;
  holding_period: string | null;
  /** false once the machine has left their hands: acting on it is the next holder's business */
  current_holding: boolean;
  association_from: string | null;
  association_until: string | null;
  /** the person, or the machine the service belongs to */
  target: string;
  /** an Item MSP once sold with no MSP service definition on file; internal screens only */
  legacy_service?: boolean;
};

export type ServiceHistoryEntry = Omit<
  UserServiceEntry,
  'allowed_actions' | 'pending_request' | 'last_billed_on'
>;

export type ServiceOffer = {
  service_item: string;
  item_name: string;
  service_scope: string;
  reason?: string;
  warning?: string;
};

export type HeldDevice = {
  device: {
    name: string;
    hostname: string;
    device_type: string | null;
    status: string;
    serial_number: string | null;
    in_service_since: string | null;
  };
  holder_since: string | null;
  interfaces: DeviceInterface[];
  services: {
    current: UserServiceEntry[];
    history?: ServiceHistoryEntry[];
    available: ServiceOffer[];
  };
};

export type AttentionSignal = {
  code: string;
  severity: 'warning' | 'info';
  entity_type: 'User' | 'Device' | 'Request';
  entity: string;
  message: string;
};

export type UserOpenRequest = {
  name: string;
  status: string;
  priority: string;
  request_type: string;
  creation: string;
  modified: string;
  lines: {
    idx: number;
    action: string;
    service_name: string;
    line_status: string;
    hostname: string | null;
  }[];
  work_total: number;
  work_done: number;
};

export type UserActivityEvent = {
  on: string;
  kind: 'device' | 'service' | 'device-service' | 'request';
  entity: string;
  what: string;
  via?: string | null;
};

export type UserDetail = {
  user: {
    name: string;
    full_name: string;
    department: string | null;
    customer: string;
    email: string | null;
    username: string | null;
    lifecycle_status: string;
    start_date: string | null;
    disabled_date: string | null;
    disabled_reason?: string | null;
  };
  summary: {
    current_devices: number;
    active_personal_services: number;
    active_device_services: number;
    open_requests: number;
    attention_count: number;
  };
  services: UserPortfolioEntry[];
  service_counts: Record<string, number>;
  device_history: {
    period: string;
    device: string;
    hostname: string | null;
    device_type: string | null;
    serial_number: string | null;
    device_status: string;
    from_date: string | null;
    to_date: string | null;
    is_current: boolean;
  }[];
  personal_services: {
    current: UserServiceEntry[];
    available: ServiceOffer[];
    blocked: ServiceOffer[];
    target_reason: string | null;
  };
  devices: HeldDevice[];
  open_requests: UserOpenRequest[];
  attention: AttentionSignal[];
  recent_activity: UserActivityEvent[];
  billing: { covered_until: string | null; last_billed_on: string | null };
  /** ours to know: what would stand in the way of erasing them, and our own notes */
  can_delete?: boolean;
  delete_blockers?: string[];
  notes?: { latest: RemarkEntry | null; count: number; log: RemarkEntry[] };
};

export type UserHistory = {
  past_devices: {
    period: string;
    name: string;
    hostname: string;
    device_type: string | null;
    serial_number: string | null;
    status: string;
    held_from: string | null;
    held_until: string | null;
  }[];
  past_personal_services: UserServiceEntry[];
  past_requests: UserOpenRequest[];
  activity: UserActivityEvent[];
};

export type DeviceDetail = {
  device: {
    name: string;
    hostname: string;
    device_type: string;
    status: string;
    customer: string;
    assigned_client_user: string | null;
    user_name: string | null;
    user_department: string | null;
    assigned_date: string | null;
    retired_date: string | null;
    serial_number: string | null;
    asset_tag: string | null;
    manufacturer: string | null;
    model: string | null;
    operating_system: string | null;
    last_billed_on: string | null;
    covered_until: string | null;
    /** ours to know */
    remarks?: string | null;
    remark_log?: RemarkEntry[];
    can_delete?: boolean;
    delete_blockers?: string[];
  };
  holder_log: {
    client_user: string;
    full_name: string | null;
    from_date: string | null;
    to_date: string | null;
    note: string | null;
    is_current: number;
    idx: number;
    lifecycle_status: string | null;
    disabled_date: string | null;
  }[];
  interfaces: DeviceInterface[];
  services: (UserServiceRow & { last_billed_on: string | null; internal_notes: string | null })[];
  requests: { name: string; status: string; priority: string; request_type: string; creation: string }[];
  /** a change already asked for this machine that nobody has carried out yet */
  pending_operation: {
    /** Private pending work still suppresses duplicate requests without disclosing its details. */
    request: string | null;
    status: string | null;
    operation_code: string | null;
    label: string;
    current_holder: string | null;
    current_holder_name: string | null;
    requested_holder: string | null;
    requested_holder_name: string | null;
  } | null;
  /** what a customer may still ask of this machine, for the state it is in */
  customer_operations: { code: string; label: string; description?: string | null }[];
  /** what the forms on our side need; a customer's reading carries none of it */
  catalogue?: { name: string; item_name: string; scope: string; already_open: boolean }[];
  customer_requests?: CustomerRequestRef[];
  device_types?: string[];
  interface_types?: string[];
};

export const addRemark = (payload: { doctype: string; name: string; note: string }) =>
  post<RemarkEntry[]>(`${BASE}.add_remark`, payload);

export const deleteDevice = (device: string) =>
  post<{ deleted: string }>(`${BASE}.delete_device`, { device });

export const getDevice = (device: string, signal?: AbortSignal) =>
  get<DeviceDetail>(`${BASE}.get_device`, { device }, signal);

export type UserListParams = {
  search?: string;
  customer?: string;
  status?: string;
  department?: string;
  service?: string;
  coverage?: string;
  start?: number;
  page_length?: number;
};

export const getUserFilterOptions = (signal?: AbortSignal) =>
  get<UserFilterOptions>(`${BASE}.get_user_filter_options`, undefined, signal);

export const getUserStats = (params: UserListParams = {}, signal?: AbortSignal) =>
  get<UserStats>(`${BASE}.get_user_stats`, params, signal);

export const listUsers = (params: UserListParams = {}, signal?: AbortSignal) =>
  get<Paginated<UserRow>>(`${BASE}.list_users`, params, signal);

export const getUser = (name: string, signal?: AbortSignal) =>
  get<UserDetail>(`${BASE}.get_user`, { name }, signal);

export const getUserHistory = (name: string, limit?: number, signal?: AbortSignal) =>
  get<UserHistory>(`${BASE}.get_user_history`, { name, limit }, signal);

export const listCustomerRequests = (customer: string, signal?: AbortSignal) =>
  get<CustomerRequestRef[]>(`${BASE}.list_customer_requests`, { customer }, signal);

export const deleteClientUser = (name: string) =>
  post<{ deleted: string }>(`${BASE}.delete_client_user`, { name });

export const assignUserService = (payload: {
  client_user: string;
  service_item: string;
  effective_date?: string;
  device_mode?: 'existing' | 'new' | 'none';
  managed_device?: string;
  hostname?: string;
  device_type?: string;
  interfaces?: DeviceInterface[];
  serial_number?: string;
  username?: string;
  notes?: string;
  source_request?: string;
  target_scope?: 'User' | 'Device';
}) =>
  post<UserDetail>(`${BASE}.assign_user_service`, {
    ...payload,
    interfaces: payload.interfaces ? JSON.stringify(payload.interfaces) : undefined,
  });

export const changeUserService = (payload: {
  assignment: string;
  action: 'Suspend' | 'Resume' | 'End' | 'Change';
  effective_date?: string;
  notes?: string;
  source_request?: string;
  confirm_billed?: number;
  quantity?: number;
  service_item?: string;
}) => post<UserDetail>(`${BASE}.change_user_service`, payload);

export type InvoiceItemDifference = {
  service_item: string;
  item_name: string;
  run_qty: number;
  invoice_qty: number;
  run_amount: number;
  invoice_amount: number;
  /** null when the run and its document are in different currencies */
  difference: number | null;
  /** the line no longer names the period the run was drawn for */
  period_moved: boolean;
  /** the line is no longer counted in the months the run bills */
  unit_changed: boolean;
  state: 'changed' | 'added' | 'missing';
};

export type ServiceAvailabilityTarget = {
  scope: 'User' | 'Device' | 'Customer';
  name: string;
  label: string;
  customer: string;
};

export type ServiceAvailabilityCurrent = DatedServiceState & {
  name: string;
  service_item: string;
  item_name: string;
  service_scope: string;
  operational_status: string;
  billing_status: string;
  quantity: number;
  uom: string | null;
  effective_start_date: string | null;
  effective_end_date: string | null;
  /** a change is already dated on this period, so the lifecycle will refuse a second one */
  dated_change: boolean;
  /** what the period is sold at, and where that number came from */
  agreed_rate: number | null;
  price_source: string;
};

export type ServiceAvailabilityOffer = {
  service_item: string;
  item_name: string;
  service_scope: string;
  warning?: string;
};

export type ServiceAvailabilityBlocked = ServiceAvailabilityOffer & { reason: string };

export type ServiceAvailability = {
  target: ServiceAvailabilityTarget;
  is_admin: boolean;
  target_reason: string | null;
  current: ServiceAvailabilityCurrent[];
  available: ServiceAvailabilityOffer[];
  blocked: ServiceAvailabilityBlocked[];
};

export const userServiceAvailability = (client_user: string, signal?: AbortSignal) =>
  get<ServiceAvailability>(`${BASE}.user_service_availability`, { client_user }, signal);

export const deviceServiceAvailability = (managed_device: string, signal?: AbortSignal) =>
  get<ServiceAvailability>(`${BASE}.device_service_availability`, { managed_device }, signal);

export const customerServiceAvailability = (customer: string, signal?: AbortSignal) =>
  get<ServiceAvailability>(`${BASE}.customer_service_availability`, { customer }, signal);

export const assignCustomerService = (payload: {
  customer: string;
  service_item: string;
  effective_date?: string;
  quantity?: number;
  notes?: string;
  agreed_rate?: number;
  rate_override_reason?: string;
}) => post<ServiceAvailability>(`${BASE}.assign_customer_service`, payload);

export const changeCustomerService = (payload: {
  assignment: string;
  action: 'Suspend' | 'Resume' | 'End' | 'Change' | 'Cancel';
  effective_date?: string;
  notes?: string;
  confirm_billed?: number;
  quantity?: number;
  agreed_rate?: number;
  rate_override_reason?: string;
}) => post<ServiceAvailability>(`${BASE}.change_customer_service`, payload);

export type ContractOptions = {
  contract_statuses: string[];
  billing_timings: string[];
  proration_methods: string[];
  invoice_groupings: string[];
  price_lists: string[];
  currencies: string[];
  cost_centers: string[];
  company: string | null;
  company_currency: string | null;
};

export type ContractRow = {
  customer: string;
  msp_free_of_charge?: number | boolean;
  last_billed_on: string | null;
  contract: string | null;
  contract_title: string | null;
  contract_status: string | null;
  contract_start_date: string | null;
  contract_end_date: string | null;
  billing_frequency: string | null;
  currency: string | null;
  billable_assignments: number;
  services_used: number;
  services_priced: number;
  active_services: number;
};

export type ContractProfile = {
  name?: string;
  contract_status: string | null;
  contract_start_date: string | null;
  contract_end_date: string | null;
  billing_frequency: string | null;
  billing_timing: string | null;
  proration_method: string | null;
  invoice_grouping: string | null;
  customer_approval_required: number | null;
  price_list: string | null;
  price_list_valid_upto: string | null;
  currency: string | null;
  default_cost_center: string | null;
  billing_notes: string | null;
};

export type ContractServiceRow = {
  service_item: string;
  service_name: string;
  is_eligible: number;
  negotiated_rate: number | null;
  valid_from: string | null;
  valid_upto: string | null;
  open_assignments: number;
  billable_assignments: number;
  in_use: boolean;
  rate_versions: number;
  covered_by_contract: string | null;
};

export type ContractReadiness = {
  billing_exempt?: boolean;
  billable_assignments: number;
  priced_assignments: number;
  coverage: number | null;
  blockers: string[];
  ready: boolean;
  price_list_valid_upto: string | null;
};

export type ContractDetail = {
  customer: string;
  profile: ContractProfile | null;
  price_list: string | null;
  currency: string | null;
  services: ContractServiceRow[];
  readiness: ContractReadiness;
};

export const getContractOptions = (signal?: AbortSignal) =>
  get<ContractOptions>(`${BASE}.get_contract_options`, undefined, signal);

export const listContracts = (signal?: AbortSignal) =>
  get<ContractRow[]>(`${BASE}.list_contracts`, undefined, signal);

export const getContract = (customer: string, signal?: AbortSignal) =>
  get<ContractDetail>(`${BASE}.get_contract`, { customer }, signal);

export const saveContract = (payload: {
  customer: string;
  profile: Partial<ContractProfile>;
  services: Partial<ContractServiceRow>[];
}) =>
  post<ContractDetail>(`${BASE}.save_contract`, {
    customer: payload.customer,
    profile: JSON.stringify(payload.profile),
    services: JSON.stringify(payload.services),
  });

export type BillingRunRow = {
  name: string;
  customer: string;
  contract: string | null;
  status: string;
  billing_period_start: string;
  billing_period_end: string;
  currency: string | null;
  /** the run's own frozen calculation, before taxes, as it was drawn */
  total_amount: number;
  /** the same figure pointed the way it has to be read: a credit deducts */
  signed_total_amount: number;
  /** the run's calculation beside the document's own totals, on the one comparable basis */
  reconciliation: {
    currency: string | null;
    /** the money the run was drawn in, which its own amount is said in */
    run_currency: string | null;
    run_amount: number;
    net_total: number;
    taxes: number;
    grand_total: number;
    /** null when the two are in different currencies: there is nothing to subtract */
    difference: number | null;
    /** the run and its document in two different currencies: never a rounding story */
    currency_mismatch: { run: string | null; invoice: string | null } | null;
    /** the services whose quantity or amount the document no longer agrees with */
    item_differences: InvoiceItemDifference[];
    material: boolean;
    basis: string;
  } | null;
  exception_count: number;
  sales_invoice: string | null;
  adjustment_of: string | null;
  credit_note_of: string | null;
  /** coverage written down after the fact: no invoice was ever drawn from it here */
  reconstructed: number;
  disputed: number;
  creation: string;
  line_count: number;
};

export type BillingRunLine = {
  /** Stable pricing/coverage identity across revalidation. */
  segment_id?: string;
  idx: number;
  service_assignment: string;
  service_item: string;
  service_name: string;
  assignment_scope: string;
  client_user: string | null;
  user_name: string | null;
  hostname: string | null;
  department: string | null;
  user_status: string | null;
  device_type: string | null;
  billed_to: string | null;
  operational_status: string | null;
  effective_start_date: string | null;
  last_billed_on: string | null;
  email: string | null;
  quantity: number;
  uom: string | null;
  billable_days: number;
  period_days: number;
  billable_months: number;
  covered_from: string | null;
  covered_to: string | null;
  gross_amount: number;
  discount_percent: number;
  discount_source: string | null;
  unit_rate: number | null;
  price_source: string;
  proration_method: string;
  amount: number;
  exception_code: string | null;
  exception_detail: string | null;
  line_comment: string | null;
  /** on a stored run: what was written when it was drawn, not what the records say today */
  line?: string;
  managed_device?: string | null;
  serial_number?: string | null;
  holder_context?: string | null;
  segments?: { from: string; to: string }[];
};

export type BillingIdentity = {
  customer_name_snapshot: string | null;
  tax_id_snapshot: string | null;
  billing_address_snapshot: string | null;
  billing_contact_snapshot: string | null;
};

export type BillingRunDetail = {
  name: string;
  customer: string;
  billing_identity: BillingIdentity;
  contract: string | null;
  contract_title: string | null;
  billing_frequency: string | null;
  billing_timing: string | null;
  proration_method: string | null;
  period_label: string;
  status: string;
  docstatus: number;
  billing_period_start: string;
  billing_period_end: string;
  cutoff_datetime: string | null;
  currency: string | null;
  /** the run's own frozen calculation, before taxes, as it was drawn */
  total_amount: number;
  /** the same figure pointed the way it has to be read: a credit deducts */
  signed_total_amount: number;
  /** the run's calculation beside the document's own totals, on the one comparable basis */
  reconciliation: {
    currency: string | null;
    /** the money the run was drawn in, which its own amount is said in */
    run_currency: string | null;
    run_amount: number;
    net_total: number;
    taxes: number;
    grand_total: number;
    /** null when the two are in different currencies: there is nothing to subtract */
    difference: number | null;
    /** the run and its document in two different currencies: never a rounding story */
    currency_mismatch: { run: string | null; invoice: string | null } | null;
    /** the services whose quantity or amount the document no longer agrees with */
    item_differences: InvoiceItemDifference[];
    material: boolean;
    basis: string;
  } | null;
  exception_count: number;
  prepared_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  sales_order: string | null;
  sales_invoice: string | null;
  invoice_status: string | null;
  invoice_submitted: boolean;
  notification?: {
    state: 'Queued' | 'Sent' | 'Skipped' | 'Failed' | 'Unknown';
    invoice: string;
    to: string[];
    cc: string[];
    error?: string | null;
    audit_error?: string;
  } | null;
  /** what the ledger says about the document: 0 draft, 1 posted, 2 cancelled */
  invoice_docstatus: number | null;
  accounting_state: 'Draft' | 'Posted' | 'Cancelled' | null;
  /** the document ERPNext made to replace a cancelled one, shown and never followed */
  invoice_amended_to: string | null;
  accounting_mismatch: { code: string; message: string } | null;
  /** a charge raised before this application, written down so it can be reasoned about */
  reconstructed: boolean;
  coverage_evidence: string | null;
  adjustment_of: string | null;
  credit_note_of: string | null;
  credit_note_reason: string | null;
  disputed: boolean;
  dispute_reason: string | null;
  disputed_on: string | null;
  dispute_request: string | null;
  can_resolve_dispute: boolean;
  can_discount_lines: boolean;
  discount_percent: number;
  is_credit_note: boolean;
  lines: BillingRunLine[];
  can_approve: boolean;
  can_revalidate: boolean;
  can_invoice: boolean;
  can_cancel: boolean;
  cancel_blocked: string | null;
  can_reconcile: boolean;
  cancellation: {
    operation: string;
    reason: string | null;
    by: string | null;
    at: string;
    on: string | null;
    before: { run: string; document: string | null; invoice_docstatus: number | null };
    after: { run: string; document: string | null; invoice_docstatus: number | null };
  } | null;
  can_submit_invoice: boolean;
  can_contest: boolean;
  can_discard_invoice: boolean;
  can_reopen: boolean;
};

/** A billing run as its own page reads it: the record, plus what the screen decides. */
export type BillingRunView = BillingRunDetail & {
  kind: string;
  credit_detected: {
    lines: number;
    months: number;
    amount: number;
    currency: string | null;
  } | null;
  stage: number;
  stages: string[];
  settled: boolean;
  moves: { action: string; label: string; look: 'primary' | 'quiet' | 'warn' | 'danger' }[];
  activity: { label: string; by: string | null; on: string | null }[];
  figures: {
    amount: number;
    currency: string | null;
    lines: number;
    billed_lines: number;
    exceptions: number;
    months: number;
    people: number;
    devices: number;
  };
  as_of: string;
};

export const getBillingRunView = (name: string, signal?: AbortSignal) =>
  get<BillingRunView>(`${BASE}.billing_run_view`, { name }, signal);

/** Step 1 of the one preparation path: what this operation is about. */
export type BillingOperationContext = {
  kind: 'period' | 'additions' | 'credit_note';
  label: string;
  contract: string;
  contract_title: string | null;
  customer: string;
  currency: string | null;
  billing_frequency: string | null;
  billing_timing: string | null;
  proration_method: string | null;
  invoice_grouping: string | null;
  contract_start: string | null;
  contract_end: string | null;
  period_start: string;
  period_end: string;
  period_locked: boolean;
  note: string | null;
  note_tone: 'blue' | 'amber' | null;
  proposed_lines: number | null;
  proposed_amount: number | null;
  source_run: string | null;
  open_run?: string | null;
};

export type BillingCandidate = {
  /** the billed line when there is one, so two rates of one service stay apart */
  id: string;
  line?: string | null;
  service: string;
  service_item: string;
  assignment: string;
  person: string;
  device: string | null;
  covered_from: string | null;
  covered_to: string | null;
  segments: { from: string; to: string }[];
  months: number;
  days: number | null;
  quantity: number;
  rate: number | null;
  amount: number;
  exception_code: string | null;
  exception_detail: string | null;
  reason: string;
  covered: string;
  proof: boolean;
  eligible: boolean;
  /** a credit the operator cuts themselves, rather than one the engine proposed */
  editable?: boolean;
};

export type BillingOperationServices = {
  kind: string;
  /** `detected` is the proposal the engine raised; `all` is the charge, cut by the operator */
  scope: string;
  currency: string | null;
  source_run: string | null;
  source_invoice?: string | null;
  source_period?: { from: string; to: string } | null;
  billed_in_advance?: boolean;
  lines: BillingCandidate[];
  blocked: BillingCandidate[];
  note: string | null;
};

export type BillingOperationAccounting = {
  dimensions: InvoiceDimension[];
  currency: string | null;
  company_currency: string | null;
  posting_date: string;
  payment_terms: string | null;
  billing_contact: string | null;
  billing_contact_note: string | null;
};

export type BillingOperationQuery = {
  kind: string;
  contract: string;
  period_start?: string;
  period_end?: string;
  against?: string;
  scope?: string;
};

export const getBillingOperationContext = (query: BillingOperationQuery, signal?: AbortSignal) =>
  get<BillingOperationContext>(`${BASE}.billing_operation_context`, query, signal);

export const getBillingOperationServices = (query: BillingOperationQuery, signal?: AbortSignal) =>
  get<BillingOperationServices>(`${BASE}.billing_operation_services`, query, signal);

export type BillingCreditPreview = {
  run: string;
  currency: string | null;
  lines: {
    service_assignment: string;
    service_name: string;
    user_name: string | null;
    covered_from: string | null;
    covered_to: string | null;
    months: number;
    unit_rate: number | null;
    discount_percent: number;
    amount: number;
  }[];
  total: number;
};

/** What the chosen days come to, priced by the engine that would write them. */
export const getBillingCreditPreview = (payload: {
  contract: string;
  /** the charge it answers, when there is one on file */
  against?: string;
  scope?: string;
  /** the window, for a credit that answers no charge on file */
  period_start?: string;
  period_end?: string;
  include: (
    | string
    | { service_assignment: string; line?: string | null; from?: string; to?: string; months?: number }
  )[];
}) =>
  post<BillingCreditPreview>(`${BASE}.billing_credit_preview`, {
    ...payload,
    include: JSON.stringify(payload.include),
  });

export const getBillingOperationAccounting = (contract: string, signal?: AbortSignal) =>
  get<BillingOperationAccounting>(`${BASE}.billing_operation_accounting`, { contract }, signal);

/** The last step: prepare the run, and the ERPNext draft when that was asked for. */
export const createBillingOperation = (payload: {
  kind: string;
  contract: string;
  period_start?: string;
  period_end?: string;
  include?: (
    | string
    | { service_assignment: string; line?: string | null; from?: string; to?: string; months?: number }
  )[];
  dimensions?: Record<string, string>;
  exchange_rate?: number;
  discount_percent?: number;
  reason?: string;
  against?: string;
  draft_invoice?: number;
  /** the figure that was reviewed: the server refuses to write a different one */
  expected_total?: number;
  /** `all` settles a dispute on billed days; `detected` answers days nobody served */
  scope?: string;
}) =>
  post<{ run: string; kind: string }>(`${BASE}.create_billing_operation`, {
    ...payload,
    include: payload.include ? JSON.stringify(payload.include) : undefined,
    dimensions: payload.dimensions ? JSON.stringify(payload.dimensions) : undefined,
  });

export type BillingFilters = {
  statuses?: string[];
  billed_to?: string[];
  services?: string[];
  device_types?: string[];
  departments?: string[];
  user_statuses?: string[];
  started_after?: string;
  started_before?: string;
  last_billed_after?: string;
  last_billed_before?: string;
  only_billable?: number;
  search?: string;
};

export type BillingFilterOptions = {
  statuses: string[];
  billed_to: string[];
  user_statuses: string[];
  services: { value: string; label: string }[];
  device_types: string[];
  departments: string[];
};

export type BillingPreview = {
  contract: string;
  contract_title: string | null;
  customer: string;
  matched: number;
  available: number;
  period_start: string;
  period_end: string;
  currency: string | null;
  proration_method: string | null;
  billing_frequency: string | null;
  lines: BillingRunLine[];
  line_count: number;
  billable_count: number;
  exception_count: number;
  exceptions_by_code: Record<string, number>;
  blocked_count: number;
  blocked_by_code: Record<string, number>;
  total_amount: number;
  total_months: number;
};

export type BillingRunQuery = {
  customers?: string[];
  statuses?: string[];
  contract?: string;
  period_from?: string;
  period_to?: string;
  search?: string;
  start?: number;
  page_length?: number;
};

export type BillingPeriodStatus = {
  customer: string;
  eligible: number;
  already_billed: number;
  remaining: number;
  fully_billed: boolean;
  runs: string[];
};

export type InvoiceDimensionValue = { fieldname: string; label: string; value: string | null };

export type InvoiceViewItem = {
  idx: number;
  item_code: string;
  item_name: string;
  description: string | null;
  qty: number;
  uom: string | null;
  rate: number;
  price_list_rate: number;
  discount_percentage: number;
  amount: number;
  income_account: string | null;
  billed_count: number | null;
  dimensions: InvoiceDimensionValue[];
  targets: {
    user_name: string | null;
    hostname: string | null;
    serial_number: string | null;
    covered_from: string | null;
    covered_to: string | null;
    months: number;
    amount: number;
  }[];
};

export type InvoiceView = {
  run: string;
  contract?: string | null;
  contract_title?: string | null;
  period_label?: string;
  invoice: {
    name: string;
    status: string;
    docstatus: number;
    company: string;
    customer: string;
    customer_name: string | null;
    posting_date: string;
    due_date: string | null;
    payment_terms_template: string | null;
    currency: string;
    conversion_rate: number;
    debit_to: string | null;
    net_total: number;
    total_taxes_and_charges: number;
    grand_total: number;
    outstanding_amount: number;
    is_return: boolean;
    return_against: string | null;
  } | null;
  dimensions?: InvoiceDimensionValue[];
  items?: InvoiceViewItem[];
  taxes?: { description: string; rate: number; tax_amount: number }[];
};

export const getBillingInvoice = (name: string, signal?: AbortSignal) =>
  get<InvoiceView>(`${BASE}.get_billing_invoice`, { name }, signal);

export const getBillingPeriodStatus = (
  params: { contract: string; period_start: string; period_end: string },
  signal?: AbortSignal
) => get<BillingPeriodStatus>(`${BASE}.billing_period_status`, params, signal);

export const removeFromBillingRun = (payload: { name: string; service_assignment: string }) =>
  post<BillingRunDetail>(`${BASE}.remove_from_billing_run`, payload);

export type CoverageEvidence = {
  customer: string;
  period_start: string;
  period_end: string;
  runs: {
    name: string;
    contract: string;
    status: string;
    billing_period_start: string;
    billing_period_end: string;
    total_amount: number;
    sales_invoice: string | null;
    reconstructed: number;
  }[];
  invoices: { name: string; posting_date: string; currency: string; grand_total: number }[];
  contracts: {
    name: string;
    title: string | null;
    billing_frequency: string | null;
    billing_timing: string | null;
    proration_method: string | null;
    start_date: string | null;
    end_date: string | null;
  }[];
};

export type CoveragePreview = {
  contract: string;
  customer: string;
  currency: string;
  period_start: string;
  period_end: string;
  /** the day the original charge went out, and so the only end dates it could know */
  as_known_on: string;
  lines: BillingRunLine[];
  total_amount: number;
};

export const getCoverageEvidence = (
  payload: { customer: string; period_start: string; period_end: string },
  signal?: AbortSignal
) => get<CoverageEvidence>(`${BASE}.get_coverage_evidence`, payload, signal);

export const previewPastCoverage = (
  payload: {
    contract: string;
    period_start: string;
    period_end: string;
    /** the day the original charge went out, which is what it could know about */
    invoice_date?: string;
  },
  signal?: AbortSignal
) => get<CoveragePreview>(`${BASE}.preview_past_coverage`, payload, signal);

export const recordPastCoverage = (payload: {
  contract: string;
  period_start: string;
  period_end: string;
  statement: string;
  sales_invoice?: string | null;
  invoice_date: string;
  /** the lines read on the original document, which are the only ones recorded */
  attested: string[];
}) =>
  post<BillingRunDetail>(`${BASE}.record_past_coverage`, {
    ...payload,
    attested: JSON.stringify(payload.attested),
  });

export type InvoiceRecipients = {
  customer: string;
  billing_contact: BillingContact;
  portal_users: { user: string; email: string; full_name: string }[];
};

export const getInvoiceRecipients = (name: string, signal?: AbortSignal) =>
  get<InvoiceRecipients>(`${BASE}.get_invoice_recipients`, { name }, signal);

const BILLING_ENDPOINTS: Record<string, string> = {
  finalise: `${BASE}.finalise_billing_run`,
  reconcile: `${BASE}.reconcile_billing_run`,
  submit_invoice: `${BASE}.submit_invoice_billing_run`,
  discard_invoice: `${BASE}.discard_billing_invoice`,
  reopen: `${BASE}.reopen_billing_run`,
  resolve_dispute: `${BASE}.resolve_billing_dispute`,
};

export type InvoiceDimension = {
  fieldname: string;
  label: string;
  document_type: string | null;
  mandatory: boolean;
  default: string | null;
  options: string[];
};

export type ExchangePreview = {
  needed: boolean;
  currency: string | null;
  company_currency: string | null;
  company?: string;
  rate?: number | null;
};

export const getExchangePreview = (name: string, signal?: AbortSignal) =>
  get<ExchangePreview>(`${BASE}.get_exchange_preview`, { name }, signal);

export const getInvoiceDimensions = (signal?: AbortSignal) =>
  get<InvoiceDimension[]>(`${BASE}.get_invoice_dimensions`, undefined, signal);

export const createCostCenter = (cost_center_name: string) =>
  post<{ name: string; cost_center_name: string }>(`${BASE}.create_cost_center`, {
    cost_center_name,
  });

export const runBillingAction = (action: string, name: string, extra?: Record<string, unknown>) =>
  post<BillingRunDetail>(BILLING_ENDPOINTS[action] ?? `${BASE}.${action}_billing_run`, {
    name,
    ...extra,
  });

export const addUserDevice = (payload: {
  client_user: string;
  hostname: string;
  device_type?: string;
  serial_number?: string;
  assigned_date?: string;
  interfaces?: DeviceInterface[];
  source_request?: string;
  manufacturer?: string;
  model?: string;
  operating_system?: string;
}) =>
  post<UserDetail>(`${BASE}.add_user_device`, {
    ...payload,
    interfaces: payload.interfaces ? JSON.stringify(payload.interfaces) : undefined,
  });

export const createClientUser = (payload: {
  customer?: string;
  full_name: string;
  department?: string;
  email?: string;
  username?: string;
  start_date?: string;
  source_request?: string;
  request_line?: number;
}) =>
  post<{ name: string; full_name: string; customer: string }>(
    `${BASE}.create_client_user`,
    payload
  );

export type DeviceFilterOptions = {
  customers: string[];
  device_types: string[];
  statuses: string[];
  coverage: string[];
  interface_types: string[];
};

export type DeviceStats = {
  active_devices: number;
  devices_without_services: number;
  unassigned_devices: number;
  devices_without_mac: number;
  devices_in_stock: number;
};

export type DeviceRow = {
  name: string;
  hostname: string;
  device_type: string;
  status: string;
  assigned_date: string | null;
  serial_number: string | null;
  customer: string;
  assigned_client_user: string | null;
  user_name: string | null;
  user_department: string | null;
  user_status: string | null;
  active_services: number;
  inactive_services: number;
  has_services: number;
  model?: string | null;
  operating_system?: string | null;
  manufacturer?: string | null;
  retired_date?: string | null;
  services?: string | null;
  last_billed_on?: string | null;
  covered_until?: string | null;
  interfaces?: DeviceInterface[];
};

export type DeviceContext = {
  device: {
    name: string;
    hostname: string;
    serial_number?: string | null;
    device_type: string;
    status: string;
    customer: string;
    assigned_client_user: string | null;
  };
  user_name: string | null;
  holder_username?: string | null;
  catalogue: { name: string; item_name: string; scope: string; already_open: boolean }[];
  customer_requests: CustomerRequestRef[];
};

export type DeviceListParams = {
  search?: string;
  customer?: string;
  status?: string;
  device_type?: string;
  coverage?: string;
  start?: number;
  page_length?: number;
};

export const getDeviceFilterOptions = (signal?: AbortSignal) =>
  get<DeviceFilterOptions>(`${BASE}.get_device_filter_options`, undefined, signal);

export const getDeviceStats = (params: DeviceListParams = {}, signal?: AbortSignal) =>
  get<DeviceStats>(`${BASE}.get_device_stats`, params, signal);

export const listManagedDevices = (params: DeviceListParams = {}, signal?: AbortSignal) =>
  get<Paginated<DeviceRow>>(`${BASE}.list_devices`, params, signal);

export const getDeviceContext = (device: string, signal?: AbortSignal) =>
  get<DeviceContext>(`${BASE}.get_device_context`, { device }, signal);

export const assignDeviceService = (payload: {
  device: string;
  service_item: string;
  effective_date?: string;
  notes?: string;
  source_request?: string;
  serial_number?: string;
  username?: string;
}) => post<DeviceContext>(`${BASE}.assign_device_service`, payload);

export const updateManagedDevice = (payload: {
  device: string;
  hostname?: string;
  device_type?: string;
  serial_number?: string;
  assigned_date?: string;
  interfaces?: DeviceInterface[];
  remarks?: string;
  model?: string;
  operating_system?: string;
  manufacturer?: string;
}) =>
  post<{ name: string; hostname: string }>(`${BASE}.update_managed_device`, {
    ...payload,
    interfaces: payload.interfaces ? JSON.stringify(payload.interfaces) : undefined,
  });

export type CustomerDevice = {
  name: string;
  hostname: string;
  device_type: string | null;
  status: string;
  serial_number: string | null;
  assigned_client_user: string | null;
  assigned_date: string | null;
  holder_name: string | null;
  holder_status: string | null;
  holder_department: string | null;
  held_since: string | null;
  open_services: number;
  interfaces: DeviceInterface[];
};

export const listCustomerDevices = (
  params: { customer: string; exclude_holder?: string },
  signal?: AbortSignal
) => get<CustomerDevice[]>(`${BASE}.list_customer_devices`, params, signal);

export type HostnameMatch = {
  name: string;
  hostname: string;
  customer: string;
  same_customer: boolean;
  status: string;
  device_type: string | null;
  assigned_client_user: string | null;
  assigned_date: string | null;
  holder_name?: string | null;
  holder_status?: string | null;
  holder_department?: string | null;
  held_since: string | null;
};

export const findDeviceHostname = (
  params: { customer: string; hostname: string },
  signal?: AbortSignal
) => get<HostnameMatch | null>(`${BASE}.find_device_hostname`, params, signal);

export type SerialMatch = {
  name: string;
  hostname: string;
  customer: string;
  status: string;
  assigned_client_user: string | null;
  holder_name?: string | null;
};

export const findDeviceSerial = (
  params: { serial_number: string; exclude?: string },
  signal?: AbortSignal
) => get<SerialMatch | null>(`${BASE}.find_device_serial`, params, signal);

export const handOverDevice = (payload: {
  device: string;
  client_user?: string;
  on_date: string;
  note?: string;
}) => post<DeviceContext>(`${BASE}.hand_over_device`, payload);

export const changeDeviceStatus = (payload: {
  device: string;
  action: 'Retire' | 'Reinstate';
  status?: string;
  effective_date?: string;
  assigned_client_user?: string;
  notes?: string;
  end_services?: number;
}) =>
  post<{ name: string; hostname: string; status: string; closed_assignments: string[] }>(
    `${BASE}.change_device_status`,
    payload
  );

export type DeviceLifecycleOutcome = {
  name: string;
  hostname: string;
  status: string;
  assigned_client_user: string | null;
  closed_assignments?: string[];
};

export const assignDevice = (payload: {
  device: string;
  client_user: string;
  effective_date?: string;
  note?: string;
}) => post<DeviceLifecycleOutcome>(`${BASE}.assign_device`, payload);

export const transferDevice = (payload: {
  device: string;
  client_user: string;
  effective_date?: string;
  note?: string;
}) => post<DeviceLifecycleOutcome>(`${BASE}.transfer_device`, payload);

export const repossessDevice = (payload: { device: string; effective_date?: string; note?: string }) =>
  post<DeviceLifecycleOutcome>(`${BASE}.repossess_device`, payload);

export const retireDevice = (payload: {
  device: string;
  effective_date?: string;
  note?: string;
  end_services?: number;
}) =>
  post<DeviceLifecycleOutcome>(`${BASE}.retire_device`, payload);

export const reinstateDevice = (payload: {
  device: string;
  effective_date?: string;
  client_user?: string;
  note?: string;
}) => post<DeviceLifecycleOutcome>(`${BASE}.reinstate_device`, payload);

export type CustomerUserRef = { name: string; full_name: string; department: string | null };

export const listCustomerUsers = (customer: string, signal?: AbortSignal) =>
  get<CustomerUserRef[]>(`${BASE}.list_customer_users`, { customer }, signal);

export const createManagedDevice = (payload: {
  customer: string;
  hostname: string;
  device_type?: string;
  serial_number?: string;
  assigned_client_user?: string;
  assigned_date?: string;
  interfaces?: DeviceInterface[];
  source_request?: string;
  manufacturer?: string;
  model?: string;
  operating_system?: string;
}) =>
  post<{ name: string; hostname: string; customer: string }>(`${BASE}.create_managed_device`, {
    ...payload,
    interfaces: payload.interfaces ? JSON.stringify(payload.interfaces) : undefined,
  });

export type InternalKpiName =
  | 'devices_without_services'
  | 'billable_services'
  | 'services_added'
  | 'services_removed';

export type InternalKpiRows = {
  kpi: InternalKpiName;
  title: string;
  description: string;
  columns: { key: string; label: string }[];
  rows: ({ name: string } & Record<string, string | number | null>)[];
  start: number;
  page_length: number;
  total: number;
  has_more: boolean;
};

export const listDashboardKpiRows = (
  params: { kpi: InternalKpiName; start?: number; page_length?: number },
  signal?: AbortSignal
) => get<InternalKpiRows>(`${BASE}.list_dashboard_kpi_rows`, params, signal);

export type CatalogueOptions = {
  scopes: string[];
  uoms: string[];
  external_systems: string[];
};

export type MspCompatibilityStatus =
  | 'Ready'
  | 'Needs Configuration'
  | 'ERPNext Disabled'
  | 'Stock Item'
  | 'Historical Only';

/** What MSP says about a service, and what ERPNext says about its Item: two separate axes. */
export type MspAvailability = 'Available' | 'Not available' | 'Needs configuration';

export type ErpnextItemStatus = 'Enabled' | 'Disabled' | 'Stock item';

export type CatalogueRow = {
  /** the MSP Service Definition, which is the catalogue row itself */
  definition: string;
  name: string;
  item_name: string;
  service_name: string;
  disabled: number;
  stock_uom: string;
  sales_uom: string | null;
  is_stock_item: number;
  is_sales_item: number;
  scope: string | null;
  description: string | null;
  open_assignments: number;
  customers: number;
  priced_contracts: number;
  invoice_label: string | null;
  msp_enabled: number;
  month_ready: boolean;
  ready: boolean;
  msp_availability: MspAvailability;
  erpnext_status: ErpnextItemStatus;
  compatibility_status: MspCompatibilityStatus;
  blockers: string[];
};

export type CatalogueSearchRow = {
  name: string;
  item_name: string;
  item_group: string | null;
  disabled: number;
  is_stock_item: number;
  is_sales_item: number;
  stock_uom: string | null;
  sales_uom: string | null;
  definition: string | null;
  in_msp: boolean;
  msp_enabled: boolean;
  scope: string | null;
  month_ready: boolean;
};

export type ItemMspCompatibility = {
  item: {
    name: string;
    item_name: string;
    description: string | null;
    item_group: string | null;
    disabled: number;
    is_stock_item: number;
    is_sales_item: number;
    stock_uom: string | null;
    sales_uom: string | null;
  };
  msp: {
    definition: string | null;
    in_msp: boolean;
    enabled: boolean;
    scope: string | null;
    invoice_label: string | null;
  };
  billing: { required_uom: string; has_required_uom: boolean; conversion_factor: number | null };
  compatibility_status: MspCompatibilityStatus;
  blockers: string[];
  repairs: { code: string; field: string; label: string; message: string }[];
  warnings: string[];
  can_enable_in_place: boolean;
  /** the Item facts this preview was read from, sent back when changes are applied */
  fingerprint: Record<string, number | string | null>;
};

export type ServiceDetail = {
  service: {
    name: string;
    item_name: string;
    service_name: string;
    definition: string | null;
    in_msp: boolean;
    invoice_label: string | null;
    scope: string | null;
    description: string | null;
    uom: string | null;
    disabled: number;
    msp_enabled: boolean;
    is_stock_item: number;
    is_sales_item: number;
    stock_uom: string | null;
    sales_uom: string | null;
    has_month_uom: boolean;
    month_conversion_factor: number | null;
    month_ready: boolean;
    billing_uom: string;
    compatibility_status: MspCompatibilityStatus;
    blockers: string[];
    ready: boolean;
  };
  customers: {
    customer: string;
    open_assignments: number;
    billable_assignments: number;
    current_rate: number | null;
    discount_percent: number | null;
  }[];
  contracts: {
    name: string;
    title: string | null;
    customer: string;
    status: string;
    billing_frequency: string;
  }[];
  billed: { runs: number | null; months: number | null; amount: number | null };
  scopes: string[];
};

export const getService = (name: string, signal?: AbortSignal) =>
  get<ServiceDetail>(`${BASE}.get_service`, { name }, signal);

export const getCatalogueOptions = (signal?: AbortSignal) =>
  get<CatalogueOptions>(`${BASE}.get_catalogue_options`, undefined, signal);

export type ServiceListParams = { search?: string; scope?: string; status?: string };

export const listServices = (params: ServiceListParams = {}, signal?: AbortSignal) =>
  get<CatalogueRow[]>(`${BASE}.list_services`, params, signal);

export const exportServices = (params: ServiceListParams = {}, picks?: ExportPicks) =>
  exportSheet('export_services', { ...params, ...picked(picks) }, 'services.xlsx');

export const searchCatalogueItems = (
  params: { search?: string; start?: number; page_length?: number } = {},
  signal?: AbortSignal
) =>
  get<{ rows: CatalogueSearchRow[]; total: number; start: number; page_length: number }>(
    `${BASE}.search_catalogue_items`,
    params,
    signal
  );

export const getItemMspCompatibility = (item: string, signal?: AbortSignal) =>
  get<ItemMspCompatibility>(`${BASE}.get_item_msp_compatibility`, { item }, signal);

export const enableItemForMsp = (payload: {
  item: string;
  scope: string;
  invoice_label?: string;
  item_name?: string;
  description?: string;
  enable_item?: number;
  allow_sales?: number;
  add_month_uom?: number;
  fix_month_factor?: number;
  seen?: string;
}) =>
  post<{
    name: string;
    item_name: string;
    definition: string;
    scope: string;
    erpnext_enabled: boolean;
  }>(`${BASE}.enable_item_for_msp`, payload);

export const createMspService = (payload: {
  item_code: string;
  item_name: string;
  scope: string;
  invoice_label?: string;
  description?: string;
}) =>
  post<{ name: string; item_name: string; definition: string; scope: string }>(
    `${BASE}.create_msp_service`,
    payload
  );

export const removeServiceFromMsp = (payload: {
  item: string;
  mode: 'keep' | 'end';
  effective_date?: string;
  reason?: string;
}) =>
  post<{
    name: string;
    open_assignments: number;
    ended: number;
    failed: { assignment: string; message: string }[];
  }>(`${BASE}.remove_service_from_msp`, payload);

export type ContractRate = {
  name: string;
  item_code: string;
  item_name: string | null;
  price_list_rate: number;
  currency: string | null;
  valid_from: string | null;
  valid_upto: string | null;
  note: string | null;
  msp_discount_percent: number;
  state: 'Active' | 'Scheduled' | 'Expired';
};

export const listContractRates = (customer: string, signal?: AbortSignal) =>
  get<ContractRate[]>(`${BASE}.list_contract_rates`, { customer }, signal);

export const saveContractRate = (payload: {
  customer: string;
  service_item: string;
  rate: number;
  valid_from?: string;
  valid_upto?: string;
  note?: string;
  name?: string;
  discount_percent?: number;
}) => post<{ name: string; item_code: string; rate: number }>(`${BASE}.save_contract_rate`, payload);

export const deleteContractRate = (name: string) =>
  post<{ deleted: string }>(`${BASE}.delete_contract_rate`, { name });

export const setServiceEligibility = (payload: {
  customer: string;
  service_item: string;
  is_eligible: number;
}) => post<ContractDetail>(`${BASE}.set_service_eligibility`, payload);

export type MspContractService = {
  service_item: string;
  service_name: string;
  notes: string | null;
  rate?: number | null;
  valid_from?: string | null;
  valid_upto?: string | null;
};

export type MspContract = {
  name: string;
  customer: string;
  title: string | null;
  status: string;
  start_date: string;
  end_date: string | null;
  billing_frequency: string;
  billing_timing: string;
  proration_method: string;
  invoice_grouping: string;
  price_list: string;
  price_list_valid_upto: string | null;
  currency: string;
  default_cost_center: string | null;
  billing_notes: string | null;
  service_count?: number;
  run_count?: number;
  services: MspContractService[];
};

export type MspContractDetail = MspContract & {
  blockers: string[];
  runs: {
    name: string;
    status: string;
    billing_period_start: string;
    billing_period_end: string;
    total_amount: number;
    currency: string | null;
    sales_invoice: string | null;
  }[];
};

export type MspContractOptions = {
  statuses: string[];
  billing_frequencies: string[];
  billing_timings: string[];
  proration_methods: string[];
  invoice_groupings: string[];
  price_lists: string[];
  default_price_list: string | null;
  currencies: string[];
  default_currency: string | null;
  services: { value: string; label: string }[];
};

export const getMspContractOptions = (customer?: string, signal?: AbortSignal) =>
  get<MspContractOptions>(`${BASE}.get_msp_contract_options`, { customer }, signal);

export const listMspContracts = (
  params: { customer?: string; status?: string; billable_only?: number } = {},
  signal?: AbortSignal
) => get<MspContract[]>(`${BASE}.list_msp_contracts`, params, signal);

export const getMspContract = (name: string, signal?: AbortSignal) =>
  get<MspContractDetail>(`${BASE}.get_msp_contract`, { name }, signal);

export const saveMspContract = (payload: {
  name?: string;
  contract: Partial<MspContract>;
  services?: { service_item: string; notes?: string | null }[];
}) =>
  post<MspContractDetail>(`${BASE}.save_msp_contract`, {
    name: payload.name,
    contract: JSON.stringify(payload.contract),
    services: payload.services ? JSON.stringify(payload.services) : undefined,
  });

export const setMspContractStatus = (name: string, status: string) =>
  post<MspContractDetail>(`${BASE}.set_msp_contract_status`, { name, status });

export type BreakdownRow = {
  count: number;
  employee_name: string | null;
  email: string | null;
  hostname: string | null;
  company: string;
  department: string | null;
  creation_date: string | null;
  reference: string;
  status: string | null;
  monthly: number;
  months: number;
  total: number;
  comments: string | null;
};

export type BillingBreakdown = {
  run: string;
  customer: string;
  contract: string | null;
  invoice: string | null;
  period_label: string;
  period_start: string;
  period_end: string;
  currency: string | null;
  summary: { company: string; service: string; months: number; amount: number }[];
  blocks: {
    service_name: string;
    service_item: string;
    rows: BreakdownRow[];
    months: number;
    total: number;
  }[];
  total_amount: number;
};

export const downloadBreakdownFile = (run: string) =>
  download(`${BASE}.download_billing_breakdown`, { name: run }, `${run}-breakdown.xlsx`);

/** What the sheet is to carry, as the columns picker left it. */
export type ExportPicks = { columns?: string[]; serviceColumns?: string[] };

const picked = (picks?: ExportPicks) => ({
  columns: picks?.columns?.length ? picks.columns : undefined,
  service_columns: picks?.serviceColumns?.length ? picks.serviceColumns : undefined,
});

/** The sheet is streamed by the server, and travels through the client like anything else. */
const exportSheet = (method: string, params: Record<string, unknown>, name: string) =>
  download(`${BASE}.${method}`, params, name);

export const exportUsers = (params: UserListParams = {}, picks?: ExportPicks) =>
  exportSheet('export_users', { ...params, ...picked(picks) }, 'users.xlsx');

export const exportDevices = (params: DeviceListParams = {}, picks?: ExportPicks) =>
  exportSheet('export_devices', { ...params, ...picked(picks) }, 'devices.xlsx');

export const exportRequests = (params: RequestListParams = {}, picks?: ExportPicks) =>
  exportSheet('export_requests', { ...params, ...picked(picks) }, 'requests.xlsx');

export const downloadInvoicePdf = (run: string) =>
  download(`${BASE}.download_billing_invoice`, { name: run }, `${run}.pdf`);

/** What a line billed ahead owes back because its service stopped before the period did. */
export type OwedBack = {
  ended_on: string;
  unused_from: string;
  unused_to: string;
  unused_days: number;
  months: number;
};

export type CreditableLine = BillingRunLine & {
  credited_months: number;
  remaining_months: number;
  owed_back: OwedBack | null;
};

export type CreditableLines = {
  run: string;
  customer: string;
  invoice: string;
  invoice_submitted: boolean;
  /** a charge raised before this application, written down so it can be reasoned about */
  reconstructed: boolean;
  coverage_evidence: string | null;
  period_label: string;
  period_start: string;
  period_end: string;
  proration_method: string;
  billed_in_advance: boolean;
  currency: string | null;
  lines: CreditableLine[];
  owed_back_months: number;
};

export type BillingDueRow = {
  contract: string;
  customer: string;
  title: string | null;
  billing_frequency: string;
  start_date: string;
  end_date: string | null;
  covered_upto: string | null;
  next_period_start: string;
  next_period_end: string;
  days_left: number | null;
  state: 'Overdue' | 'Never billed' | 'Due soon' | 'Scheduled';
  billable_assignments: number;
  runs: number;
  /** people who arrived inside a period already charged and were never billed for it */
  catch_up: { lines: number; amount: number; from: string | null; to: string | null };
  /** days charged in advance that nobody was served, on the last charged run */
  owed_back: {
    lines: number;
    months: number;
    amount: number;
    /** the run to open, or null when the coverage is only a date the customer arrived with */
    run: string | null;
    proven: boolean;
    period_start: string | null;
    period_end: string | null;
  };
};

/** An invoice as ERPNext holds it, whether this application drew it or not. */
export type SalesInvoiceRow = {
  name: string;
  customer: string;
  customer_name: string | null;
  company: string;
  posting_date: string;
  due_date: string | null;
  currency: string;
  grand_total: number;
  outstanding_amount: number;
  status: string;
  docstatus: number;
  is_return: number;
  return_against: string | null;
  billing_run: string | null;
  origin: 'MSP' | 'ERPNext';
  /** the document's own direction, settled by the server: a credit deducts */
  signed_total: number;
  signed_outstanding: number;
};

export type SalesInvoiceDetail = SalesInvoiceRow & {
  is_credit_note: boolean;
  signed_net_total: number;
  conversion_rate: number;
  payment_terms_template: string | null;
  cost_center: string | null;
  remarks: string | null;
  net_total: number;
  total_taxes_and_charges: number;
  items: {
    item_code: string;
    description: string | null;
    qty: number;
    uom: string | null;
    rate: number;
    amount: number;
    cost_center: string | null;
  }[];
  taxes: { description: string; rate: number; total: number }[];
  payment_schedule: { due_date: string; payment_amount: number }[];
  returns: {
    name: string;
    posting_date: string;
    grand_total: number;
    status: string;
    docstatus: number;
  }[];
  returned_against: { name: string; posting_date: string; grand_total: number } | null;
};

export type SalesInvoiceFilters = {
  customer?: string;
  status?: string;
  posting_from?: string;
  posting_to?: string;
  search?: string;
  kind?: 'invoices' | 'returns';
  page?: number;
  page_length?: number;
};

export const getSalesInvoiceDetail = (name: string, signal?: AbortSignal) =>
  get<SalesInvoiceDetail>(`${BASE}.get_sales_invoice_detail`, { name }, signal);

/** One time an invoice was mailed from here, and what became of it. */
export type InvoiceEmailAttempt = {
  invoice: string;
  attempt: string | null;
  request_id: string | null;
  state: 'Queued' | 'Sent' | 'Failed' | string;
  to: string[];
  cc: string[];
  by: string | null;
  on: string | null;
  error?: string | null;
  repeated?: boolean;
  subject?: string;
  message?: string | null;
};

/** An invoice, who it can be sent to, and what was sent before: the billing run's own choice. */
export type InvoiceEmailRecipients = InvoiceRecipients & {
  subject: string;
  message: string;
  invoice: string;
  customer_name: string | null;
  posting_date: string | null;
  period: string;
  currency: string | null;
  grand_total: number;
  is_return: boolean;
  status: string;
  pdf: { filename: string; print_format: string | null };
  attempts: InvoiceEmailAttempt[];
};

export const getInvoiceEmailRecipients = (name: string, signal?: AbortSignal) =>
  get<InvoiceEmailRecipients>(
    `${BASE}.get_sales_invoice_email_recipients`,
    { name },
    signal
  );

export type InvoiceEmailDraft = {
  to: string[];
  cc: string[];
  subject: string;
  message: string;
};

export const sendInvoiceEmail = (payload: InvoiceEmailDraft & {
  name: string;
  /** One reviewed send, retained on an interrupted response; a resend uses a new id. */
  request_id: string;
}) => post<InvoiceEmailAttempt>(`${BASE}.send_sales_invoice_email`, {
  ...payload,
  to: JSON.stringify(payload.to),
  cc: JSON.stringify(payload.cc),
});

export const downloadInvoiceEmailPdf = (invoice: string) =>
  download(`${BASE}.download_sales_invoice_email_pdf`, { name: invoice }, `Invoice-${invoice}.pdf`);

/** What the last charged period of one contract left behind, people named. */
export type PendingAdjustments = {
  contract: string;
  customer: string;
  currency: string | null;
  catch_up: { lines: number; amount: number; from: string | null; to: string | null };
  owed_back: {
    lines: number;
    months: number;
    amount: number;
    run: string | null;
    proven: boolean;
    period_start: string | null;
    period_end: string | null;
  };
  owed_lines: {
    service_assignment: string;
    who: string | null;
    service_name: string | null;
    unit_rate: number;
    quantity: number;
    months: number;
    amount: number;
    ended_on: string;
    unused_from: string;
    unused_to: string;
    unused_days: number;
  }[];
};

/** One thing somebody has to do about a contract, said on its own line. */
export type BillingWorkspaceRow = {
  name: string;
  customer: string;
  status: string;
  /** runs only */
  kind?: string;
  period_start?: string;
  period_end?: string;
  lines?: number;
  exceptions?: number;
  amount: number;
  currency: string | null;
  sales_invoice?: string | null;
  is_credit_note?: boolean;
  /** what the ledger says about the linked document, when there is one */
  invoice_docstatus?: number | null;
  needs_reconciliation?: boolean;
  disputed?: boolean;
  /** invoices only */
  posting_date?: string;
  due_date?: string;
  outstanding?: number;
  is_return?: boolean;
  origin?: string;
  billing_run?: string | null;
};

export type BillingWorkspace = {
  as_of: string;
  figures: {
    runs: number;
    settled: number;
    awaiting: number;
    blocked: number;
    blocked_lines: number;
    invoiced_totals: { currency: string; amount: number }[];
  };
  actions: BillingAction[];
  tab: 'runs' | 'invoices';
  rows: BillingWorkspaceRow[];
  total: number;
  page: number;
  page_length: number;
  counts: { runs: number; invoices: number };
};

export type BillingWorkspaceQuery = {
  tab?: 'runs' | 'invoices';
  search?: string;
  status?: string;
  page?: number;
  page_length?: number;
};

/** One read for the whole Billing page: figures, what is waiting, and one list. */
export const getBillingWorkspace = (query: BillingWorkspaceQuery = {}, signal?: AbortSignal) =>
  get<BillingWorkspace>(`${BASE}.billing_workspace`, query, signal);

export type BillingAction = {
  kind: 'credit_note' | 'additions' | 'period';
  contract: string;
  customer: string;
  title: string | null;
  currency: string | null;
  period_start: string | null;
  period_end: string | null;
  /** the window the run opens on, arrivals included */
  run_start: string;
  run_end: string;
  frequency: string | null;
  timing: string | null;
  lines: number;
  amount: number | null;
  run: string | null;
  /** a run already started on this window, which is continued rather than drawn again */
  open_run?: string | null;
  /** false when the only proof the period was charged is the customer's own last-billed date */
  proven?: boolean;
  state: 'Overdue' | 'Never billed' | 'Due soon' | 'Scheduled' | null;
  days_left?: number | null;
};

export type BillingDue = {
  as_of: string;
  horizon_days: number;
  rows: BillingDueRow[];
  actions: BillingAction[];
  action_needed: number;
  catch_up_lines: number;
  owed_back_lines: number;
};

export type CustomerAddress = {
  name?: string;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state: string | null;
  pincode: string | null;
  country: string | null;
  phone: string | null;
  email_id: string | null;
};

export type CustomerDetails = {
  name: string;
  customer_name: string | null;
  customer_type: string | null;
  customer_group: string | null;
  territory: string | null;
  tax_id: string | null;
  default_currency: string | null;
  default_price_list: string | null;
  payment_terms: string | null;
  website: string | null;
  msp_free_of_charge: number;
  disabled: number;
  last_billed_on: string | null;
  billing_contact: BillingContact;
  address: CustomerAddress | null;
  contact: CustomerContact | null;
  counts: { users: number; devices: number; contracts: number };
  /** what this reader may do here, so the page never works it out from roles */
  can: {
    edit_commercial: boolean;
    edit_profile: boolean;
    manage_contracts: boolean;
    manage_pricing: boolean;
  };
  shared: { address: boolean };
};

/** Who this company's invoices are announced to, and why nothing is sent when nobody is. */
export type BillingContact = {
  contact: string | null;
  full_name: string | null;
  email: string | null;
  refusal: string | null;
};

export type CustomerContactRow = {
  name: string;
  first_name: string | null;
  last_name: string | null;
  label: string;
  email: string | null;
  user: string | null;
  has_account: boolean;
};

export const listCustomerContacts = (customer: string, signal?: AbortSignal) =>
  get<CustomerContactRow[]>(`${BASE}.list_customer_contacts`, { customer }, signal);

export const setCustomerBillingContact = (payload: { customer: string; contact: string | null }) =>
  post<BillingContact>(`${BASE}.set_customer_billing_contact`, {
    customer: payload.customer,
    contact: payload.contact ?? '',
  });

export const addCustomerBillingContact = (payload: {
  customer: string;
  full_name: string;
  email: string;
}) => post<BillingContact>(`${BASE}.add_customer_billing_contact`, payload);

export type CustomerContact = {
  name: string;
  first_name: string | null;
  last_name: string | null;
  email_id: string | null;
  phone: string | null;
  shared: boolean;
};

export type CustomerRow = {
  name: string;
  customer_name: string | null;
  customer_group: string | null;
  territory: string | null;
  website: string | null;
  users: number;
  devices: number;
  active_contracts: number;
};

export type Capabilities = {
  view_all_customers: boolean;
  create_customer: boolean;
  edit_customer_commercial: boolean;
  manage_contracts: boolean;
  manage_pricing: boolean;
  execute_requests: boolean;
  manage_settings: boolean;
};

export type CustomerOptions = {
  customer_types: string[];
  customer_groups: string[];
  territories: string[];
  countries: string[];
  currencies: string[];
  price_lists: string[];
  payment_terms: string[];
};

export const getCustomerOptions = (signal?: AbortSignal) =>
  get<CustomerOptions>(`${BASE}.get_customer_options`, undefined, signal);

export const getCustomerDetails = (customer: string, signal?: AbortSignal) =>
  get<CustomerDetails>(`${BASE}.get_customer_details`, { customer }, signal);

export const saveCustomerDetails = (payload: {
  customer: string;
  details: Partial<CustomerDetails>;
  address?: Partial<CustomerAddress>;
  contact?: Partial<CustomerContact>;
}) =>
  post<CustomerDetails>(`${BASE}.save_customer_details`, {
    customer: payload.customer,
    details: JSON.stringify(payload.details),
    address: payload.address ? JSON.stringify(payload.address) : undefined,
    contact: payload.contact ? JSON.stringify(payload.contact) : undefined,
  });

export const listCustomers = (search?: string, signal?: AbortSignal) =>
  get<CustomerRow[]>(`${BASE}.list_customers`, { search }, signal);

export const createCustomer = (payload: {
  customer_name: string;
  details?: Partial<CustomerDetails>;
  address?: Partial<CustomerAddress>;
}) =>
  post<CustomerDetails>(`${BASE}.create_customer`, {
    customer_name: payload.customer_name,
    details: payload.details ? JSON.stringify(payload.details) : undefined,
    address: payload.address ? JSON.stringify(payload.address) : undefined,
  });

export const getMyCapabilities = (signal?: AbortSignal) =>
  get<Capabilities>(`${BASE}.my_capabilities`, undefined, signal);

export const salesInvoiceDeskUrl = (invoice: string) =>
  `/app/sales-invoice/${encodeURIComponent(invoice)}`;

export const customerDeskUrl = (customer: string) =>
  `/app/customer/${encodeURIComponent(customer)}`;

export type ActivityKind =
  | 'invoice'
  | 'credit_note'
  | 'request'
  | 'user'
  | 'device'
  | 'service_started'
  | 'service_ended';

export type ActivityEvent = {
  kind: ActivityKind;
  on: string;
  customer: string;
  title: string;
  detail: string;
  link: string | null;
};

export type ActivityOptions = {
  kinds: { value: ActivityKind; label: string }[];
  customers: string[];
};

export type ActivityQuery = {
  customers?: string[];
  kinds?: string[];
  date_from?: string;
  date_to?: string;
  start?: number;
  page_length?: number;
};

export const getActivityOptions = (signal?: AbortSignal) =>
  get<ActivityOptions>(`${BASE}.get_activity_options`, undefined, signal);

export const listActivity = (params: ActivityQuery = {}, signal?: AbortSignal) =>
  get<{
    rows: ActivityEvent[];
    start: number;
    page_length: number;
    total: number;
    has_more: boolean;
    shows_billing: boolean;
  }>(
    `${BASE}.list_activity`,
    {
      ...params,
      customers: params.customers?.length ? JSON.stringify(params.customers) : undefined,
      kinds: params.kinds?.length ? JSON.stringify(params.kinds) : undefined,
    },
    signal
  );

export type DepartmentRow = {
  name: string;
  department_name: string;
  enabled: number;
  description: string | null;
  sort_order: number | null;
  customer?: string | null;
  used?: number;
  users?: number;
  approvers?: number;
  open_requests?: number;
};

export type DepartmentOption = { value: string; label: string };

export const listDepartments = (enabledOnly = true, signal?: AbortSignal, customer?: string | null) =>
  get<DepartmentRow[]>(
    `${BASE}.list_departments`,
    { enabled_only: enabledOnly ? 1 : 0, customer: customer || undefined },
    signal
  );

/** The departments a person at this customer may be put in: the shared ones and their own. */
export const listDepartmentOptions = async (
  customer?: string | null,
  signal?: AbortSignal
): Promise<DepartmentOption[]> =>
  (await listDepartments(true, signal, customer)).map((row) => ({
    value: row.department_name,
    label: row.department_name,
  }));

export const saveDepartment = (payload: {
  name?: string;
  department: Partial<DepartmentRow>;
}) =>
  post<DepartmentRow[]>(`${BASE}.save_department`, {
    name: payload.name,
    department: JSON.stringify(payload.department),
  });

export const disableDepartment = (name: string) =>
  post<DepartmentRow[]>(`${BASE}.disable_department`, { name });

export const deleteDepartment = (name: string) =>
  post<DepartmentRow[]>(`${BASE}.delete_department`, { name });

export type InvoiceSettings = {
  issuer_name: string | null;
  issuer_address: string | null;
  issuer_phone: string | null;
  issuer_website: string | null;
  bank_currency: string | null;
  beneficiary: string | null;
  beneficiary_bank: string | null;
  intermediary_bank: string | null;
  footer_note: string | null;
  payment_terms_days: number | null;
  dispute_window_days: number | null;
  default_cost_center: string | null;
  show_cost_center_on_invoice: number;
};

export type Approver = {
  user: string;
  full_name: string | null;
  department: string | null;
  can_submit: boolean;
  can_approve: boolean;
  /** the relationship's own life, which the account behind it knows nothing about */
  status?: 'Active' | 'Inactive';
  effective_from?: string | null;
  effective_to?: string | null;
  /** whether this line decides today, dates and state taken together */
  deciding?: boolean;
  /** false when the account behind the line has moved to another company */
  answers_here?: boolean;
  /** read off the account the line stands for, never stored on the line itself */
  email?: string;
  enabled?: boolean;
  role?: string | null;
};

export type AuthorityCandidate = {
  user: string;
  email: string;
  full_name: string;
  enabled: boolean;
  last_login: string | null;
  role: string | null;
};

export type CustomerAuthority = {
  customer: string;
  enabled: boolean;
  approvers: Approver[];
  candidates: AuthorityCandidate[];
  gaps: { accounts: number; nobody_may_raise: boolean; nobody_may_approve: boolean };
};

export type AccountRights = {
  user: string;
  customer: string | null;
  customers: string[];
  is_customer_account: boolean;
  named: boolean;
  department: string | null;
  can_submit: boolean;
  can_approve: boolean;
  /** the state of the relationship itself, which the customer screen governs */
  status: 'Active' | 'Inactive' | null;
  effective_from: string | null;
  effective_to: string | null;
  deciding: boolean;
  authority_enabled: boolean;
};

export const getAccountRights = (user: string, signal?: AbortSignal, customer?: string) =>
  get<AccountRights>(`${BASE}.get_account_rights`, { user, customer }, signal);

export const setAccountRights = (user: string, rights: Record<string, unknown>, customer?: string) =>
  post<AccountRights>(`${BASE}.set_account_rights`, { user, customer, rights: JSON.stringify(rights) });

export const getCustomerAuthority = (customer: string, signal?: AbortSignal) =>
  get<CustomerAuthority>(`${BASE}.get_customer_authority`, { customer }, signal);

export const saveCustomerAuthority = (payload: {
  customer: string;
  enabled: number;
  approvers: Approver[];
}) =>
  post<CustomerAuthority>(`${BASE}.save_customer_authority`, {
    ...payload,
    approvers: JSON.stringify(payload.approvers),
  });

export type CustomerMapping = {
  excel_label: string;
  customer_id: string;
  create_as: string | null;
  exists?: boolean;
};

export type ServiceMapping = {
  service_key: string;
  item_id: string;
  scope: string;
  exists?: boolean;
};

export type ImportMappings = {
  customers: CustomerMapping[];
  services: ServiceMapping[];
};

export type ImportReport = {
  dry_run: boolean;
  rows_read: number;
  created: Record<string, number>;
  updated: Record<string, number>;
  skipped: Record<string, number>;
  exceptions: { row: number; name?: string; reason: string }[];
};

export type AssetFileShape = {
  headers: string[];
  recognised: Partial<Record<'hostname' | 'serial_number' | 'username', string>>;
  missing: string[];
};

export type AssetImportReport = {
  dry_run: boolean;
  rows_read: number;
  updated: Record<string, number>;
  skipped: Record<string, number>;
  exceptions: { row: number; reason: string }[];
};

export const describeAssetFile = (file_url: string) =>
  post<AssetFileShape>(`${BASE}.describe_asset_file`, { file_url });

export const runAssetImport = (file_url: string, dry_run: number, fill_blanks_only: number) =>
  post<AssetImportReport>(`${BASE}.run_asset_import`, { file_url, dry_run, fill_blanks_only });

export const getImportMappings = (signal?: AbortSignal) =>
  get<ImportMappings>(`${BASE}.get_import_mappings`, undefined, signal);

export const saveImportMappings = (payload: ImportMappings) =>
  post<ImportMappings>(`${BASE}.save_import_mappings`, {
    customers: JSON.stringify(payload.customers),
    services: JSON.stringify(payload.services),
  });

/** The file goes up as multipart, which the JSON transport cannot carry. */
export const uploadUserList = (file: File) => {
  const body = new FormData();
  body.append('file', file);

  return postForm<{ file_url: string; file_name: string }>(`${BASE}.upload_user_list`, body);
};

export const runUserImport = (file_url: string, dry_run: number, fill_blanks_only: number) =>
  post<ImportReport>(`${BASE}.run_user_import`, { file_url, dry_run, fill_blanks_only });

export type TeamMember = {
  name: string;
  full_name: string | null;
  enabled: number;
  user_type: string;
  last_active: string | null;
  creation: string;
  role: string | null;
  roles: string[];
  kind: string;
  role_label: string | null;
  customers: string[];
  two_factor: boolean;
};

export type SignIn = {
  operation: string;
  status: string;
  ip_address: string | null;
  creation: string;
};

export type AccountAccess = {
  status:
    | 'HEALTHY'
    | 'REPAIRED_CONTACT_LINK'
    | 'REPAIRED_USER_PERMISSION'
    | 'MISSING_CUSTOMER_REFERENCE'
    | 'CUSTOMER_REFERENCE_CONFLICT'
    | 'STAFF_WITH_CUSTOMER_ROLE'
    | 'ROLE_FAMILY_CONFLICT'
    | 'NOT_CUSTOMER_ACCOUNT';
  message: string | null;
  customer_roles: string[];
  internal_roles: string[];
  contact_customers: string[];
  permission_customers: string[];
  added_contact_links: string[];
  added_permissions: string[];
  removed_permissions: string[];
};

export type AccountAbility = {
  label: string;
  allowed: boolean;
  detail?: string | null;
};

export type AccountAbilityGroup = {
  title: string;
  items: AccountAbility[];
};

export type AccountAbilities = {
  role: string | null;
  role_label: string | null;
  family: 'customer' | 'internal' | null;
  /** the one company this account answers for, or what it reaches instead */
  scope: string;
  groups: AccountAbilityGroup[];
};

export type TeamMemberDetail = {
  name: string;
  full_name: string | null;
  first_name: string | null;
  last_name: string | null;
  enabled: number;
  user_type: string;
  creation: string;
  last_active: string | null;
  last_login: string | null;
  last_password_reset_date: string | null;
  kind: string;
  role_label: string | null;
  role: string | null;
  roles: string[];
  desk_access: boolean;
  customers: string[];
  access: AccountAccess;
  abilities: AccountAbilities;
  sign_ins: SignIn[];
  two_factor: boolean;
  is_self: boolean;
  can_invite: boolean;
};

export const getTeamMember = (email: string, signal?: AbortSignal) =>
  get<TeamMemberDetail>(`${BASE}.get_team_member`, { email }, signal);

export const listTeam = (
  params: { search?: string; role?: string; status?: string; kind?: string } = {},
  signal?: AbortSignal
) => get<TeamMember[]>(`${BASE}.list_team`, params, signal);

export type RoleChoice = { value: string; label: string };

export type TeamOptions = {
  internal_roles: RoleChoice[];
  customer_roles: RoleChoice[];
  roles: string[];
  labels: Record<string, string>;
  kinds: string[];
  customers: string[];
};

export const getTeamOptions = (signal?: AbortSignal) =>
  get<TeamOptions>(`${BASE}.get_team_options`, undefined, signal);

export type InvitationDelivery = {
  /** Kept for callers that already display the invitation's intended address. */
  sent_to: string;
  state: 'Queued' | 'Failed' | 'Unknown';
  error?: string | null;
};

export type CreatedAccount = TeamMemberDetail & {
  /** Account creation succeeds independently of the optional invitation. */
  invitation: InvitationDelivery | null;
};

export const createAccount = (payload: {
  email: string;
  first_name: string;
  last_name?: string;
  kind: 'internal' | 'customer';
  role: string;
  customer?: string;
  send_email?: number;
}) => post<CreatedAccount>(`${BASE}.create_account`, payload);

export const resendTeamInvitation = (email: string) =>
  post<InvitationDelivery>(`${BASE}.resend_team_invitation`, { email });

export const setTeamRole = (payload: { email: string; role: string }) =>
  post<TeamMember[]>(`${BASE}.set_team_role`, payload);

export const setTeamEnabled = (payload: { email: string; enabled: number }) =>
  post<TeamMember[]>(`${BASE}.set_team_enabled`, payload);

export type PortalSettings = {
  portal_url: string;
  customer_session_timeout: string;
  timeout_options: string[];
};

export const getPortalSettings = (signal?: AbortSignal) =>
  get<PortalSettings>(`${BASE}.get_portal_settings`, undefined, signal);

export const savePortalSettings = (settings: Partial<PortalSettings>) =>
  post<PortalSettings>(`${BASE}.save_portal_settings`, { settings: JSON.stringify(settings) });

export const getInvoiceSettings = (signal?: AbortSignal) =>
  get<InvoiceSettings>(`${BASE}.get_invoice_settings`, undefined, signal);

export const saveInvoiceSettings = (settings: Partial<InvoiceSettings>) =>
  post<InvoiceSettings>(`${BASE}.save_invoice_settings`, {
    settings: JSON.stringify(settings),
  });

export const updateClientUser = (payload: {
  name: string;
  full_name?: string;
  department?: string;
  email?: string;
  username?: string;
  start_date?: string;
  remarks?: string;
}) => post<UserDetail>(`${BASE}.update_client_user`, payload);

export const disableClientUser = (payload: {
  name: string;
  effective_date?: string;
  reason?: string;
  end_services?: number;
}) => post<UserDetail>(`${BASE}.disable_client_user`, payload);

export const stopAllClientUserServices = (payload: {
  name: string;
  effective_date?: string;
  notes?: string;
  source_request?: string;
}) => post<UserDetail>(`${BASE}.stop_all_client_user_services`, payload);

export const reactivateClientUser = (name: string) =>
  post<UserDetail>(`${BASE}.reactivate_client_user`, { name });

export const setBillingLineDiscount = (payload: {
  name: string;
  segment_id?: string;
  service_assignment: string;
  discount_percent: number;
}) => post<BillingRunDetail>(`${BASE}.set_billing_line_discount`, payload);

export type NotificationKind = 'Event' | 'Reminder';

export type NotificationHealth = {
  state: string;
  failed: number;
  unknown: number;
  queued: number;
};

export type NotificationRule = {
  rule_key: string;
  display_name: string;
  category: string;
  kind: NotificationKind;
  enabled: boolean;
  protected: boolean;
  configured: boolean;
  trigger_key: string;
  /** the trigger in words; the key is the application's, not the reader's */
  trigger_label: string;
  template_name: string | null;
  audience_key: string | null;
  audience_label: string | null;
  cc: string[];
  extra: string[];
  frequency: string;
  last_sent: string | null;
  next_due: string | null;
  next_due_label: string | null;
  eligible_count: number | null;
  max_sends: number | null;
  health: NotificationHealth;
};

export type NotificationRuleFields = NotificationRule & {
  initial_delay_value?: number | null;
  initial_delay_unit?: string | null;
  repeat_interval_value?: number | null;
  repeat_interval_unit?: string | null;
  condition_key?: string | null;
  stop_condition_key?: string | null;
  timezone?: string | null;
  quiet_hours_enabled?: number | boolean | null;
  quiet_start?: string | null;
  quiet_end?: string | null;
  escalation_after_iteration?: number | null;
  escalation_audience_key?: string | null;
  revision?: number | null;
  schedule_effective_at?: string | null;
};

export type NotificationFigures = {
  managed: number;
  enabled: number;
  reminders: number;
  pending: number;
  queued: number;
  sent: number;
  failed: number;
  unknown: number;
};

export type NotificationOverview = {
  figures: NotificationFigures;
  rules: NotificationRule[];
  total: number;
  page: number;
  page_length: number;
  filters: { categories: string[]; kinds: string[] };
  /** the keys of the notifications this application owns that have no settings yet */
  can_create: string[];
};

export type NotificationOverviewParams = {
  search?: string;
  kind?: string;
  category?: string;
  enabled?: string;
  page?: number;
  page_length?: number;
};

export type NotificationAuditRow = {
  name: string;
  creation: string;
  action: string;
  actor: string | null;
  reason_code: string | null;
  reason_label: string | null;
  detail: string | null;
  attempt: number | null;
  rule_revision: number | null;
  business_doctype: string | null;
  business_name: string | null;
};

export type NotificationChoices = {
  templates: string[];
  audiences: { key: string; label: string }[];
  /** the audiences this notification may also be copied to */
  sources: { key: string; label: string }[];
  channels: string[];
  categories: string[];
  protected: boolean;
  kind: string;
  conditions?: { key: string; label: string }[];
  stop_conditions?: { key: string; label: string }[];
  business_doctype?: string | null;
  units?: string[];
  suggested?: Record<string, unknown>;
};

export type NotificationRuleDetail = {
  rule: NotificationRuleFields;
  choices: NotificationChoices;
  policies: NotificationRecipientPolicies;
  audit: NotificationAuditRow[];
};

export type NotificationRuleChanges = Partial<{
  display_name: string;
  enabled: boolean;
  template_name: string;
  audience_key: string;
  initial_delay_value: number;
  initial_delay_unit: string;
  repeat_interval_value: number;
  repeat_interval_unit: string;
  max_sends: number;
  condition_key: string;
  stop_condition_key: string;
  timezone: string;
  quiet_hours_enabled: boolean;
  quiet_start: string;
  quiet_end: string;
  escalation_after_iteration: number | null;
  escalation_audience_key: string | null;
  recipients: {
    channel: NotificationChannel;
    recipient_source: string | null;
    fixed_address: string | null;
    enabled: boolean;
  }[];
}>;

export type NotificationPreview = {
  subject: string;
  message: string;
  context_note?: string | null;
};

export type NotificationTestResult = {
  status: string;
  dispatch?: string | null;
  reason?: string | null;
};

export type NotificationHistoryRow = {
  name: string;
  creation: string;
  rule: string;
  /** the one name every screen shows for this rule */
  rule_label: string;
  /** what the stored code means, or the message the mail server gave */
  reason_label: string | null;
  business_doctype: string | null;
  business_name: string | null;
  recipient: string | null;
  /** which channel this address was on, so a copy reads as a copy */
  channel?: 'To' | 'CC' | 'BCC' | null;
  cc_snapshot?: string | null;
  template_name: string | null;
  subject_snapshot: string | null;
  reminder_iteration?: number | null;
  attempt: number | null;
  status: string;
  email_queue_id: string | null;
  failure_reason: string | null;
  skip_reason: string | null;
  is_test?: number | boolean | null;
  queued_at?: string | null;
  sent_at?: string | null;
  /** which published wording built this mail, and on whose word that language was chosen */
  resolved_locale?: string | null;
  locale_label?: string | null;
  template_revision?: number | null;
  language_source?: string | null;
  language_source_label?: string | null;
  fallback_reason?: string | null;
  fallback_label?: string | null;
};

export type NotificationHistory = {
  rows: NotificationHistoryRow[];
  total: number;
  page: number;
  page_length: number;
  statuses: string[];
};

export type NotificationHistoryParams = {
  rule_key?: string;
  status?: string;
  search?: string;
  business_name?: string;
  page?: number;
  page_length?: number;
};

export type NotificationSourceRow = {
  source: string;
  provider: string;
  trigger_mode: string;
  management: string;
  notes: string | null;
};

export type NotificationSources = { rows: NotificationSourceRow[]; generated_at?: string | null };

export type NotificationEligibilityRow = {
  business_doctype?: string | null;
  business_name?: string | null;
  record?: string;
  customer?: string | null;
  status?: string | null;
  iteration: number;
  max_sends?: number | null;
  next_due: string | null;
  reason: string;
  reason_label?: string | null;
  timezone?: string | null;
  revision?: number | null;
};

export type NotificationEligibility = {
  rows: NotificationEligibilityRow[];
  total: number;
  page?: number;
  page_length?: number;
  note?: string | null;
};

export const getNotificationOverview = (
  params: NotificationOverviewParams = {},
  signal?: AbortSignal
) =>
  get<NotificationOverview>(
    `${BASE}.notification_settings_overview`,
    {
      search: params.search || undefined,
      kind: params.kind || undefined,
      category: params.category || undefined,
      enabled: params.enabled || undefined,
      page: params.page ?? 0,
      page_length: params.page_length ?? 50,
    },
    signal
  );

export const getNotificationRule = (ruleKey: string, signal?: AbortSignal) =>
  get<NotificationRuleDetail>(`${BASE}.notification_rule_detail`, { rule_key: ruleKey }, signal);

export const saveNotificationRule = (payload: {
  rule_key: string;
  expected_revision: number;
  changes: NotificationRuleChanges;
}) =>
  post<NotificationRuleDetail>(`${BASE}.save_notification_rule`, {
    rule_key: payload.rule_key,
    expected_revision: payload.expected_revision,
    changes: JSON.stringify(payload.changes),
  });

export const previewNotificationRule = (ruleKey: string, signal?: AbortSignal) =>
  get<NotificationPreview>(`${BASE}.preview_notification_rule`, { rule_key: ruleKey }, signal);

export const testNotificationRule = (payload: { rule_key: string; recipient: string }) =>
  post<NotificationTestResult>(`${BASE}.test_notification_rule`, payload);

export const getNotificationHistory = (
  params: NotificationHistoryParams = {},
  signal?: AbortSignal
) =>
  get<NotificationHistory>(
    `${BASE}.notification_delivery_history`,
    {
      rule_key: params.rule_key || undefined,
      status: params.status || undefined,
      search: params.search || undefined,
      business_name: params.business_name || undefined,
      page: params.page ?? 0,
      page_length: params.page_length ?? 50,
    },
    signal
  );

export const getNotificationSources = (signal?: AbortSignal) =>
  get<NotificationSources>(`${BASE}.notification_source_inventory`, undefined, signal);

export const getNotificationEligibility = (
  ruleKey: string,
  page = 0,
  signal?: AbortSignal
) =>
  get<NotificationEligibility>(
    `${BASE}.notification_rule_eligibility`,
    { rule_key: ruleKey, page, page_length: 50 },
    signal
  );

export type NotificationDispatchCandidate = {
  email_queue: string;
  status: string | null;
  created: string | null;
  reference: string | null;
  matched: boolean;
};

export type NotificationDispatchEvidence = {
  dispatch: {
    name: string;
    rule: string;
    rule_label: string;
    reason_label: string | null;
    status: string;
    recipient: string | null;
    channel?: 'To' | 'CC' | 'BCC' | null;
    business_doctype: string | null;
    business_name: string | null;
    reminder_iteration: number | null;
    subject_snapshot: string | null;
    reserved_at: string | null;
    failure_reason: string | null;
    template_name?: string | null;
    resolved_locale?: string | null;
    locale_label?: string | null;
    template_revision?: number | null;
    language_source_label?: string | null;
    fallback_label?: string | null;
  };
  candidates: NotificationDispatchCandidate[];
  decisions: string[];
};

export type NotificationDispatchDecision = {
  dispatch: string;
  decision: 'link' | 'not_sent';
  note: string;
  email_queue?: string;
};

export const getNotificationDispatchEvidence = (dispatch: string, signal?: AbortSignal) =>
  get<NotificationDispatchEvidence>(`${BASE}.notification_dispatch_evidence`, { dispatch }, signal);

export const resolveNotificationDispatch = (payload: NotificationDispatchDecision) =>
  post<{ status: string; retry: 'scheduled' | 'manual' | null }>(
    `${BASE}.resolve_notification_dispatch`,
    payload
  );

// ----------------------------------------------------------------- email templates
export type NotificationLocale = 'en' | 'fr';

export type NotificationTemplateVariable = {
  name: string;
  /** text is escaped where it lands, html is ours already, url is checked as an address */
  kind: 'text' | 'html' | 'url';
};

export type NotificationTemplateLocaleState = {
  locale: NotificationLocale;
  /** the one name every screen shows for this language */
  locale_label: string;
  /** false reads as Not configured: nothing has ever been published here */
  configured: boolean;
  draft_revision: number;
  published_revision: number | null;
  draft_subject: string | null;
  draft_html: string | null;
  draft_text: string | null;
  /** the wording shown is the one this application ships, not one somebody saved */
  from_shipped?: boolean;
  last_edited_by: string | null;
  last_edited_at: string | null;
  has_unpublished_changes: boolean;
};

export type NotificationTemplateRow = {
  template_name: string;
  rule_key: string;
  rule_label: string;
  category: string;
  kind: NotificationKind;
  protected: boolean;
  locales: NotificationTemplateLocaleState[];
  last_edited_at: string | null;
};

export type NotificationTemplateOverview = {
  rows: NotificationTemplateRow[];
  locales: { key: NotificationLocale; label: string }[];
  fallback_locale: NotificationLocale;
};

export type NotificationTemplateRevision = {
  name: string;
  revision_number: number;
  subject: string;
  html_body: string | null;
  text_body: string | null;
  variables_used: string | null;
  change_note: string | null;
  content_checksum: string | null;
  owner: string;
  creation: string;
  is_published: boolean;
};

export type NotificationTemplatePublication = {
  subject: string;
  html_body: string | null;
  text_body: string | null;
  revision_number: number;
} | null;

export type NotificationTemplateDetail = {
  template_name: string;
  rule_key: string;
  rule_label: string;
  locale: NotificationLocale;
  locales: NotificationTemplateLocaleState[];
  variables: NotificationTemplateVariable[];
  published: NotificationTemplatePublication;
  /** the original Frappe template, which is what a send falls back to */
  legacy: { subject: string | null; html: string | null };
  fallback_locale: NotificationLocale;
  revisions: NotificationTemplateRevision[];
};

export type NotificationTemplatePreview = {
  subject: string;
  html: string;
  text: string | null;
  locale: NotificationLocale;
  revision: number | null;
  source: 'draft' | 'published';
  /** the language this wording was published in, which a send may fall back to */
  built_from_locale: NotificationLocale | null;
  from_shipped: boolean;
  context_note: string;
};

export type NotificationTemplateHistory = {
  rows: NotificationTemplateRevision[];
  published_revision: number | null;
};

export const getNotificationTemplates = (signal?: AbortSignal) =>
  get<NotificationTemplateOverview>(`${BASE}.notification_templates_overview`, undefined, signal);

export const getNotificationTemplate = (
  templateName: string,
  locale: NotificationLocale,
  signal?: AbortSignal
) =>
  get<NotificationTemplateDetail>(
    `${BASE}.notification_template_detail`,
    { template_name: templateName, locale },
    signal
  );

export const getNotificationTemplateHistory = (
  templateName: string,
  locale: NotificationLocale,
  signal?: AbortSignal
) =>
  get<NotificationTemplateHistory>(
    `${BASE}.notification_template_history`,
    { template_name: templateName, locale },
    signal
  );

export const saveNotificationTemplateDraft = (payload: {
  template_name: string;
  locale: NotificationLocale;
  subject: string;
  html: string;
  text?: string;
  draft_revision: number;
}) => post<NotificationTemplateDetail>(`${BASE}.save_notification_template_draft`, payload);

export const publishNotificationTemplate = (payload: {
  template_name: string;
  locale: NotificationLocale;
  change_note?: string;
  draft_revision: number;
}) => post<NotificationTemplateDetail>(`${BASE}.publish_notification_template`, payload);

export const restoreNotificationTemplate = (payload: {
  template_name: string;
  locale: NotificationLocale;
  revision_number: number;
  draft_revision: number;
}) => post<NotificationTemplateDetail>(`${BASE}.restore_notification_template`, payload);

export const previewNotificationTemplate = (
  templateName: string,
  locale: NotificationLocale,
  source: 'draft' | 'published',
  signal?: AbortSignal
) =>
  get<NotificationTemplatePreview>(
    `${BASE}.notification_template_preview`,
    { template_name: templateName, locale, source },
    signal
  );

export const testNotificationTemplate = (payload: {
  template_name: string;
  locale: NotificationLocale;
  recipient: string;
  source: 'draft' | 'published';
}) => post<NotificationTestResult>(`${BASE}.test_notification_template`, payload);

// ----------------------------------------------------------------- recipient policies
export type NotificationChannel = 'To' | 'CC' | 'BCC';

export type NotificationRecipientPolicy = {
  channel: NotificationChannel;
  /** an audience resolved from the business record, or null for a fixed address */
  recipient_source: string | null;
  recipient_source_label: string | null;
  fixed_address: string | null;
  enabled: boolean;
};

export type NotificationRecipientPolicies = {
  rule_key: string;
  rows: NotificationRecipientPolicy[];
  choices: {
    channels: NotificationChannel[];
    sources: { key: string; label: string }[];
    protected: boolean;
    precedence_note: string;
  };
  /** the audience the notification is addressed to in the first place */
  audience_key: string;
  audience_label: string;
};

export const getNotificationRecipientPolicies = (ruleKey: string, signal?: AbortSignal) =>
  get<NotificationRecipientPolicies>(
    `${BASE}.notification_rule_recipient_policies`,
    { rule_key: ruleKey },
    signal
  );

export const saveNotificationRecipientPolicies = (payload: {
  rule_key: string;
  expected_revision: number;
  policies: {
    channel: NotificationChannel;
    recipient_source?: string | null;
    fixed_address?: string | null;
    enabled: boolean;
  }[];
}) => post<NotificationRecipientPolicies>(`${BASE}.save_notification_rule_recipient_policies`, payload);

export const getRequestComments = (
  request: string,
  limit?: number,
  before?: string,
  signal?: AbortSignal
) => get<RequestConversation>(`${BASE}.get_request_comments`, { request, limit, before }, signal);

export const getRequestMentionable = (request: string, search?: string, signal?: AbortSignal) =>
  get<Mentionable[]>(`${BASE}.get_request_mentionable`, { request, search }, signal);

export const postRequestComment = (payload: {
  request: string;
  body: string;
  idempotency_key: string;
  mentions?: string[];
}) => post<RequestComment>(`${BASE}.post_request_comment`, payload);

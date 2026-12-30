import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as portal from '@/lib/api/portal';
import { getPortalRequestPresentation, previewRequest } from '@/lib/api/requestPresentation';
import { usePortalFilters, emptyFilters, type ListKey } from '../store/usePortalFilters';
import { useDebouncedValue } from '@/shared/hooks/useDebouncedValue';

export const portalKeys = {
  all: ['portal'] as const,
  context: () => [...portalKeys.all, 'context'] as const,
  summary: (customer?: string | null) => [...portalKeys.all, 'summary', customer] as const,
  list: (key: ListKey, customer: string | null, params: portal.ListParams) =>
    [...portalKeys.all, key, customer, params] as const,
  request: (name: string) => [...portalKeys.all, 'request', name] as const,
  catalogue: (customer?: string | null) => [...portalKeys.all, 'catalogue', customer] as const,
  subscribed: (customer?: string | null) => [...portalKeys.all, 'subscribed', customer] as const,
  serviceRows: (customer: string | null, params: Record<string, unknown>) =>
    [...portalKeys.all, 'serviceRows', customer, params] as const,
  kpiRows: (customer: string | null, params: Record<string, unknown>) =>
    [...portalKeys.all, 'kpiRows', customer, params] as const,
};

/**
 * Everything a request shows up in.
 *
 * The listing is keyed on 'requestList' and the dashboard on 'requests'; invalidating one
 * left the other stale, which is why a saved draft only appeared after a reload.
 */
const forgetRequests = (queryClient: ReturnType<typeof useQueryClient>, customer?: string | null) => {
  for (const key of ['requests', 'requestList', 'request'] as const) {
    queryClient.invalidateQueries({ queryKey: [...portalKeys.all, key] });
  }

  queryClient.invalidateQueries({ queryKey: portalKeys.summary(customer) });
  // staff read the same requests through their own queries: a draft saved here has to
  // appear there too, for whoever is entitled to see it, without anybody reloading a page
  queryClient.invalidateQueries({ queryKey: ['internal', 'requests'] });
};

const useListParams = (key: ListKey, limit?: number) => {
  const customer = usePortalFilters((state) => state.customer);
  const filters = usePortalFilters((state) => state.filters[key]);

  const params: portal.ListParams = limit
    ? { customer: customer || undefined, start: 0, page_length: limit }
    : {
        customer: customer || undefined,
        search: filters.search || undefined,
        status: filters.status || undefined,
        start: filters.start,
        page_length: filters.pageLength,
      };

  return { customer, filters, params };
};

export const usePortalContext = () =>
  useQuery({
    queryKey: portalKeys.context(),
    queryFn: ({ signal }) => portal.getContext(signal),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

export const usePortalSummary = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: portalKeys.summary(customer),
    queryFn: ({ signal }) => portal.getSummary(customer || undefined, signal),
    staleTime: 60 * 1000,
  });
};

export const useClientUsers = (limit?: number) => {
  const { customer, filters, params } = useListParams('clientUsers', limit);
  const query = useQuery({
    queryKey: portalKeys.list('clientUsers', customer, params),
    queryFn: ({ signal }) => portal.listClientUsers(params, signal),
    keepPreviousData: true,
  });

  return { ...query, filters };
};

export const useDevices = (limit?: number) => {
  const { customer, filters, params } = useListParams('devices', limit);
  const query = useQuery({
    queryKey: portalKeys.list('devices', customer, params),
    queryFn: ({ signal }) => portal.listDevices(params, signal),
    keepPreviousData: true,
  });

  return { ...query, filters };
};

/** The people and machines listings, which page and filter on their own. */
export const useClientUserPage = (params: portal.ListParams) => {
  const customer = usePortalFilters((state) => state.customer);
  const scoped = { ...params, customer: customer || undefined };

  return useQuery({
    queryKey: portalKeys.list('clientUsers', customer, scoped),
    queryFn: ({ signal }) => portal.listClientUsers(scoped, signal),
    keepPreviousData: true,
  });
};

export const useDevicePage = (params: portal.ListParams) => {
  const customer = usePortalFilters((state) => state.customer);
  const scoped = { ...params, customer: customer || undefined };

  return useQuery({
    queryKey: portalKeys.list('devices', customer, scoped),
    queryFn: ({ signal }) => portal.listDevices(scoped, signal),
    keepPreviousData: true,
  });
};

export const useServiceAssignments = (clientUser?: string, limit?: number) => {
  const { customer, filters, params } = useListParams('services', limit);
  const scoped = { ...params, client_user: clientUser || undefined };

  const query = useQuery({
    queryKey: portalKeys.list('services', customer, scoped),
    queryFn: ({ signal }) => portal.listServiceAssignments(scoped, signal),
    keepPreviousData: true,
  });

  return { ...query, filters };
};

export const useServiceRequests = (limit?: number) => {
  const { customer, filters, params } = useListParams('requests', limit);
  const query = useQuery({
    queryKey: portalKeys.list('requests', customer, params),
    queryFn: ({ signal }) => portal.listRequests(params, signal),
    keepPreviousData: true,
  });

  return { ...query, filters };
};

export const useServiceRequest = (name?: string) =>
  useQuery({
    queryKey: portalKeys.request(name || ''),
    queryFn: ({ signal }) => portal.getRequest(name as string, signal),
    enabled: Boolean(name),
  });

export const usePortalRequestPresentation = (name?: string) =>
  useQuery({
    queryKey: [...portalKeys.request(name || ''), 'presentation'],
    queryFn: ({ signal }) => getPortalRequestPresentation(name as string, signal),
    enabled: Boolean(name),
  });

export const useCatalogue = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: portalKeys.catalogue(customer),
    queryFn: ({ signal }) => portal.listCatalogue(customer || undefined, signal),
    staleTime: 10 * 60 * 1000,
  });
};

export const useSaveRequestDraft = () => {
  const queryClient = useQueryClient();
  const customer = usePortalFilters((state) => state.customer);

  return useMutation({
    mutationFn: (payload: Omit<portal.RequestPayload, 'customer'>) => portal.saveRequestDraft({ ...payload, customer: customer || undefined }),
    onSuccess: (stored) => {
      forgetRequests(queryClient, customer);
      queryClient.setQueryData(portalKeys.request(stored.name), stored);
    },
  });
};

export const useDiscardRequestDraft = () => {
  const queryClient = useQueryClient();
  const customer = usePortalFilters((state) => state.customer);

  return useMutation({
    mutationFn: portal.discardRequestDraft,
    onSuccess: () => forgetRequests(queryClient, customer),
  });
};

export const useCreateServiceRequest = () => {
  const queryClient = useQueryClient();
  const customer = usePortalFilters((state) => state.customer);

  return useMutation({
    mutationFn: (payload: Omit<portal.RequestPayload, 'customer'>) => portal.createRequest({ ...payload, customer: customer || undefined }),
    onSuccess: (created) => {
      forgetRequests(queryClient, customer);
      queryClient.setQueryData(portalKeys.request(created.name), created);
    },
  });
};

export const useUpdateServiceRequest = () => {
  const queryClient = useQueryClient();
  const customer = usePortalFilters((state) => state.customer);

  return useMutation({
    mutationFn: (payload: Omit<portal.RequestPayload, 'customer'> & { name: string }) =>
      portal.updateRequest({ ...payload, customer: customer || undefined }),
    onSuccess: (updated) => {
      forgetRequests(queryClient, customer);
      queryClient.setQueryData(portalKeys.request(updated.name), updated);
    },
  });
};

export const usePortalUserFile = (clientUser?: string) =>
  useQuery({
    queryKey: [...portalKeys.all, 'user-file', clientUser] as const,
    queryFn: ({ signal }) => portal.getUserFile(clientUser as string, signal),
    enabled: Boolean(clientUser),
  });

export const usePortalUserFileHistory = (clientUser?: string, enabled = true) =>
  useQuery({
    queryKey: [...portalKeys.all, 'user-file', clientUser, 'history'] as const,
    queryFn: ({ signal }) => portal.getUserFileHistory(clientUser as string, undefined, signal),
    enabled: Boolean(clientUser) && enabled,
  });

export const usePortalDeviceFile = (device?: string) =>
  useQuery({
    queryKey: [...portalKeys.all, 'device-file', device] as const,
    queryFn: ({ signal }) => portal.getDeviceFile(device as string, signal),
    enabled: Boolean(device),
  });

export const usePortalFilterOptions = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: ['portal', 'filter-options', customer] as const,
    queryFn: ({ signal }) => portal.getPortalFilterOptions(customer || undefined, signal),
    staleTime: 10 * 60 * 1000,
  });
};

export const useServicePortfolio = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'servicePortfolio', customer] as const,
    queryFn: ({ signal }) => portal.getServicePortfolio(customer || undefined, signal),
    staleTime: 60 * 1000,
  });
};

export const useSubscribedServices = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: portalKeys.subscribed(customer),
    queryFn: ({ signal }) => portal.listSubscribedServices(customer || undefined, signal),
    staleTime: 60 * 1000,
  });
};

export const useServiceRows = (serviceItem: string) => {
  const customer = usePortalFilters((state) => state.customer);
  const filters = usePortalFilters(
    (state) => state.serviceFilters[serviceItem] ?? emptyFilters
  );

  const params = {
    customer: customer || undefined,
    service_item: serviceItem,
    search: filters.search || undefined,
    status: filters.status || undefined,
    start: filters.start,
    page_length: filters.pageLength,
  };

  const query = useQuery({
    queryKey: portalKeys.serviceRows(customer, params),
    queryFn: ({ signal }) => portal.listServiceRows(params, signal),
    keepPreviousData: true,
    enabled: Boolean(serviceItem),
  });

  return { ...query, filters };
};

export const useKpiRows = (kpi: portal.KpiName | null, start: number, pageLength: number) => {
  const customer = usePortalFilters((state) => state.customer);

  const params = {
    kpi: kpi as portal.KpiName,
    customer: customer || undefined,
    start,
    page_length: pageLength,
  };

  return useQuery({
    queryKey: portalKeys.kpiRows(customer, params),
    queryFn: ({ signal }) => portal.listKpiRows(params, signal),
    keepPreviousData: true,
    enabled: Boolean(kpi),
  });
};

export const useUsersWithServices = (limit?: number) => {
  const { customer, filters, params } = useListParams('clientUsers', limit);
  const query = useQuery({
    queryKey: [...portalKeys.all, 'usersWithServices', customer, params],
    queryFn: ({ signal }) => portal.listUsersWithServices(params, signal),
    keepPreviousData: true,
  });

  return { ...query, filters };
};

export const usePortalBilling = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'billing', customer] as const,
    queryFn: ({ signal }) => portal.listBilling(customer || undefined, signal),
    staleTime: 60 * 1000,
  });
};

export const usePortalBillingDetail = (name?: string) =>
  useQuery({
    queryKey: [...portalKeys.all, 'billingDetail', name] as const,
    queryFn: ({ signal }) => portal.getBillingDetail(name as string, signal),
    enabled: Boolean(name),
  });

export const usePortalRequestOptions = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'requestOptions', customer] as const,
    queryFn: ({ signal }) => portal.getRequestFilterOptions(customer || undefined, signal),
    staleTime: 5 * 60 * 1000,
  });
};

export const usePortalRequestList = (
  query: portal.ListParams & { priority?: string; request_type?: string }
) => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'requestList', customer, query] as const,
    queryFn: ({ signal }) => portal.listRequests({ ...query, customer: customer || undefined }, signal),
    keepPreviousData: true,
  });
};

export const useDisputeInvoice = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: portal.disputeInvoice,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: portalKeys.all }),
  });
};

export const useRecentActivity = (limit = 12) => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'activity', customer, limit] as const,
    queryFn: ({ signal }) => portal.getRecentActivity(customer || undefined, limit, signal),
    staleTime: 30 * 1000,
  });
};

export const useServiceState = (
  serviceItem?: string,
  clientUser?: string,
  managedDevice?: string
) =>
  useQuery({
    queryKey: [...portalKeys.all, 'serviceState', serviceItem, clientUser, managedDevice] as const,
    queryFn: ({ signal }) =>
      portal.getServiceState(
        { service_item: serviceItem as string, client_user: clientUser, managed_device: managedDevice },
        signal
      ),
    enabled: Boolean(serviceItem && (clientUser || managedDevice)),
  });

export const useUserChoices = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'userChoices', customer] as const,
    queryFn: ({ signal }) => portal.listUserChoices(customer || undefined, signal),
    staleTime: 60 * 1000,
  });
};

export const useDepartments = () => {
  const customer = usePortalFilters((state) => state.customer);
  return useQuery({
    queryKey: [...portalKeys.all, 'departments', customer] as const,
    queryFn: ({ signal }) => portal.listDepartments(customer || undefined, signal),
    staleTime: 5 * 60 * 1000,
  });
};

export const useMyApprovalRights = (enabled = true) => {
  const customer = usePortalFilters((state) => state.customer);
  return useQuery({
    queryKey: ['portal', 'approvalRights', customer] as const,
    queryFn: ({ signal }) => portal.getMyApprovalRights(customer || undefined, signal),
    staleTime: 60 * 1000,
    enabled,
  });
};

export const useDecideRequest = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (variables: { name: string; approve: boolean; reason?: string }) =>
      variables.approve
        ? portal.approveRequest(variables.name, variables.reason)
        : portal.rejectRequest(variables.name, variables.reason ?? ''),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['portal'] }),
  });
};

// ---------------------------------------------------------------- request builder

export const requestBuilderKeys = {
  all: ['portal', 'request-builder'] as const,
  users: (customer?: string | null, search?: string) =>
    [...requestBuilderKeys.all, 'users', customer ?? '', search ?? ''] as const,
  subject: (clientUser?: string) =>
    [...requestBuilderKeys.all, 'subject', clientUser ?? ''] as const,
  newPerson: (customer?: string | null) =>
    [...requestBuilderKeys.all, 'new-person', customer ?? ''] as const,
  submission: (customer?: string | null) =>
    [...requestBuilderKeys.all, 'submission', customer ?? ''] as const,
};

export const useDepartmentSelection = (department?: string) => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'departmentSelection', customer, department] as const,
    queryFn: ({ signal }) =>
      portal.getDepartmentSelection(
        { customer: customer || undefined, department: department as string },
        signal
      ),
    enabled: Boolean(department),
  });
};

export const useCompanySelection = (enabled: boolean) => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...portalKeys.all, 'companySelection', customer] as const,
    queryFn: ({ signal }) => portal.getCompanySelection(customer || undefined, signal),
    enabled,
  });
};

export const useRequestUserSearch = (search?: string) => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: requestBuilderKeys.users(customer, search),
    queryFn: ({ signal }) =>
      portal.searchRequestUsers({ customer: customer ?? undefined, search }, signal),
    keepPreviousData: true,
  });
};

export const useRequestSubjectContext = (clientUser?: string) =>
  useQuery({
    queryKey: requestBuilderKeys.subject(clientUser),
    queryFn: ({ signal }) => portal.getRequestSubjectContext(clientUser as string, signal),
    enabled: Boolean(clientUser),
  });

export const useNewPersonContext = (enabled = true) => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: requestBuilderKeys.newPerson(customer),
    queryFn: ({ signal }) => portal.getNewPersonContext(customer ?? undefined, signal),
    enabled,
  });
};

export const useRequestSubmissionContext = () => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: requestBuilderKeys.submission(customer),
    queryFn: ({ signal }) => portal.getRequestSubmissionContext(customer ?? undefined, signal),
  });
};

/** The People table, as the server projects it: one canonical row per selected person. */
export const useRequestScope = (subjects: portal.RequestSubjectDraft[]) => {
  const customer = usePortalFilters((state) => state.customer);
  const keys = subjects.map((subject) => subject.subject_key).join('|');

  return useQuery({
    queryKey: [...requestBuilderKeys.all, 'scope', customer, keys] as const,
    queryFn: ({ signal }) =>
      portal.evaluateRequestScope({ customer: customer || undefined, subjects }, signal),
    enabled: subjects.length > 0,
    keepPreviousData: true,
  });
};

/** What may be asked of the chosen scope, decided by the server and grouped by domain. */
export const useRequestOperations = (
  subjects: portal.RequestSubjectDraft[],
  subjectKeys: string[],
  actionGroups: portal.RequestActionGroupDraft[] = [],
  requestedDevices: portal.RequestedDeviceDraft[] = [],
  editing: string | null = null
) => {
  const customer = usePortalFilters((state) => state.customer);
  const scope = subjectKeys.join('|');
  const all = subjects.map((subject) => subject.subject_key).join('|');
  const machines = requestedDevices
    .map((device) => `${device.device_requirement_key}:${device.intended_holder_subject_key ?? device.intended_holder_client_user ?? ''}`)
    .join('|');
  // adding a machine changes what may be asked of the person who gets it, so the evaluation
  // is read again the moment the draft does
  const asked = actionGroups
    .map((group) => `${group.group_key}:${group.targets.length}`)
    .join('|');

  const query = useQuery({
    queryKey: [...requestBuilderKeys.all, 'operations', customer, all, scope, asked, machines, editing] as const,
    queryFn: ({ signal }) =>
      portal.evaluateRequestOperations(
        {
          customer: customer || undefined,
          subjects,
          subject_keys: subjectKeys,
          action_groups: actionGroups,
          requested_devices: requestedDevices,
          request: editing ?? undefined,
        },
        signal
      ),
    // a request about the company itself has nobody in it, and a gate on the selected keys
    // alone kept the company's own services from ever being offered. A request that does
    // have people still waits for their projection: an empty scope is not all of them
    enabled: subjectKeys.length > 0 || subjects.length === 0,
    keepPreviousData: true,
  });

  // the previous answer is kept while the next one is read, so the step does not blink
  // between two scopes of the same company. It is another company's answer that must not
  // be shown: those acts belong to people this request can no longer be about
  const elsewhere = Boolean(customer) && Boolean(query.data) && query.data?.customer !== customer;

  return elsewhere ? { ...query, data: undefined, isLoading: true } : query;
};

export const useSelectableClientUsers = (search?: string) => {
  const customer = usePortalFilters((state) => state.customer);
  const debounced = useDebouncedValue((search ?? '').trim(), 300);

  return useQuery({
    queryKey: [...requestBuilderKeys.all, 'selectable-users', customer ?? '', debounced] as const,
    queryFn: ({ signal }) =>
      portal.listSelectableClientUsers(
        { customer: customer || undefined, ...(debounced ? { search: debounced } : {}) },
        signal
      ),
    keepPreviousData: true,
  });
};

export const useSelectableDevices = (search?: string) => {
  const customer = usePortalFilters((state) => state.customer);
  const debounced = useDebouncedValue((search ?? '').trim(), 300);

  return useQuery({
    queryKey: [...requestBuilderKeys.all, 'selectable-devices', customer ?? '', debounced] as const,
    queryFn: ({ signal }) =>
      portal.listSelectableDevices(
        { customer: customer || undefined, ...(debounced ? { search: debounced } : {}) },
        signal
      ),
    keepPreviousData: true,
  });
};

export const useRequestPreview = (payload: Omit<portal.RequestPayload, 'name' | 'customer'>) => {
  const customer = usePortalFilters((state) => state.customer);

  return useQuery({
    queryKey: [...requestBuilderKeys.all, 'preview', customer ?? '', JSON.stringify(payload)] as const,
    queryFn: ({ signal }) => previewRequest({ ...payload, customer: customer || undefined }, signal),
    // a request about the company itself has no people in it, and used to sit here
    // for ever on "Preparing the review…"
    enabled: payload.subjects.length > 0 || payload.action_groups.length > 0,
  });
};

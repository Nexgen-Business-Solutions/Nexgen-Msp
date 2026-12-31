import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as internal from '@/lib/api/internal';
import { resetTwoFactor } from '@/lib/api/auth2fa';

export const teamKeys = {
  all: ['internal', 'team'] as const,
  list: (params: Record<string, unknown>) => [...teamKeys.all, 'list', params] as const,
  options: () => [...teamKeys.all, 'options'] as const,
  detail: (email: string) => [...teamKeys.all, 'detail', email] as const,
};

export const useTeam = (
  params: { search?: string; role?: string; status?: string; kind?: string } = {}
) =>
  useQuery({
    queryKey: teamKeys.list(params),
    queryFn: ({ signal }) => internal.listTeam(params, signal),
    keepPreviousData: true,
  });

export const useTeamMember = (email?: string) =>
  useQuery({
    queryKey: teamKeys.detail(email ?? ''),
    queryFn: ({ signal }) => internal.getTeamMember(email as string, signal),
    enabled: Boolean(email),
  });

export const useResolveAccountAccess = (email: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: internal.resolveAccountAccess,
    onSuccess: (account) => {
      queryClient.setQueryData(teamKeys.detail(email), account);
      queryClient.invalidateQueries({ queryKey: teamKeys.all });
      queryClient.invalidateQueries({ queryKey: ['session'] });
      queryClient.invalidateQueries({ queryKey: ['team', 'rights', email] });
      queryClient.invalidateQueries({ queryKey: ['internal', 'authority'] });
    },
  });
};

export const useTeamOptions = () =>
  useQuery({
    queryKey: teamKeys.options(),
    queryFn: ({ signal }) => internal.getTeamOptions(signal),
    staleTime: 10 * 60 * 1000,
  });

const useTeamMutation = <TVariables, TData>(fn: (variables: TVariables) => Promise<TData>) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: fn,
    retry: false,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: teamKeys.all }),
  });
};

export const useCreateAccount = () => useTeamMutation(internal.createAccount);
export const useSetTeamRole = () => useTeamMutation(internal.setTeamRole);
export const useSetTeamEnabled = () => useTeamMutation(internal.setTeamEnabled);
export const useResendTeamInvitation = () => useTeamMutation(internal.resendTeamInvitation);

export const useResetTwoFactor = () => useTeamMutation((user: string) => resetTwoFactor(user));

export const useAccountRights = (user?: string, customer?: string) =>
  useQuery({
    queryKey: ['team', 'rights', user, customer ?? null] as const,
    queryFn: ({ signal }) => internal.getAccountRights(user as string, signal, customer),
    enabled: Boolean(user),
  });

export const useSetAccountRights = (user: string, customer?: string) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (rights: Record<string, unknown>) => internal.setAccountRights(user, rights, customer),
    onSuccess: (data) => {
      queryClient.setQueryData(['team', 'rights', user, data.customer], data);
      queryClient.invalidateQueries({ queryKey: ['team', 'rights', user] });
      queryClient.invalidateQueries({ queryKey: ['internal', 'authority', data.customer] });
      queryClient.invalidateQueries({ queryKey: teamKeys.detail(user) });
    },
  });
};

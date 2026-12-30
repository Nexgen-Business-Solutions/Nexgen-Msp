/** A lifecycle decision already recorded for a later day. */
export type ScheduledServiceChange = {
  action: 'activate' | 'suspend' | 'resume' | 'end';
  effective_date: string;
  status: string;
};

/** Current presentation metadata; stored lifecycle decisions remain available separately. */
export type DatedServiceState = {
  recorded_operational_status?: string;
  recorded_billing_status?: string | null;
  state_as_of?: string;
  dated_change?: boolean;
  scheduled_changes?: ScheduledServiceChange[];
};

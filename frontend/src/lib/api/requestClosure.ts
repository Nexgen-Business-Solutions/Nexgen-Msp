export type ClosureWork = { name: string; label: string; status: string };

export type RequestClosure = {
  performed_work: ClosureWork[];
  prepared_entities: ClosureWork[];
  remaining_work: ClosureWork[];
  remaining_work_disposition?: string | null;
  follow_up_owner_name?: string | null;
  rolled_back: false;
  legacy: boolean;
};

import BusinessText from './BusinessText';

/** Service operation snapshots combine a UI verb with the stored service name. */
export default function BusinessOperationText({ code, label }: { code: string; label: string }) {
  if (!code.startsWith('service.')) return <>{label}</>;
  const parts = /^(Add|Suspend|Resume|End|Change|Remove)(\s+)(.+)$/.exec(label);
  return parts ? <>{parts[1]}{parts[2]}<BusinessText>{parts[3]}</BusinessText></> : <BusinessText>{label}</BusinessText>;
}

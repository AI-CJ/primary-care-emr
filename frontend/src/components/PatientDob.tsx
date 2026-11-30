/** Birth dates are calendar dates. Preserve the chart's ISO date without a timezone conversion. */
export default function PatientDob({ value, id }: { value: string | null | undefined; id?: string }) {
  return <span className="identity-dob" id={id}>{value ? <>DOB <time dateTime={value}>{value}</time></> : 'DOB unavailable'}</span>
}

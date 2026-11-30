import type { BloodPressureReading } from '../chartSummary'

const dateFormat = new Intl.DateTimeFormat('en-US', {month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'})

export default function BloodPressureHistory({ readings }: { readings: BloodPressureReading[] }) {
  const latest = readings[readings.length - 1]
  if (!latest) return <p>No paired blood pressure readings recorded.</p>
  const timestamps = readings.map(row => Date.parse(row.recorded_on))
  const duration = timestamps[timestamps.length - 1] - timestamps[0]
  const pressures = readings.map(row => row.systolic_bp)
  const low = Math.floor((Math.min(...pressures) - 1) / 10) * 10
  const high = Math.ceil((Math.max(...pressures) + 1) / 10) * 10
  const points = readings.map((row, index) => ({
    x: duration ? 32 + 190 * (timestamps[index] - timestamps[0]) / duration : 126,
    y: 9 + 48 * (high - row.systolic_bp) / (high - low),
  }))
  return <section className="bp-history" aria-label="Blood pressure history">
    <h5>Blood pressure</h5>
    <p className="bp-current"><strong>{latest.systolic_bp}/{latest.diastolic_bp}</strong> mmHg</p>
    {readings.length > 1 && duration > 0 && <div className="bp-plot" aria-hidden="true">
      <span>Systolic · mmHg</span>
      <svg viewBox="0 0 230 66">
        <text x="0" y="13">{high}</text><text x="0" y="61">{low}</text>
        <path className="bp-grid" d="M32 9H222 M32 57H222"/>
        <polyline points={points.map(p => p.x + ',' + p.y).join(' ')}/>
        {points.map((point, i) => <circle key={readings[i].id} cx={point.x} cy={point.y} r="3.5"/>)}
      </svg>
    </div>}
    <ol aria-label="Dated blood pressure readings">
      {readings.map(row => <li key={row.id}><time dateTime={row.recorded_on}>{dateFormat.format(new Date(row.recorded_on))}</time>
        <span>{row.systolic_bp}/{row.diastolic_bp} mmHg</span></li>)}
    </ol>
  </section>
}

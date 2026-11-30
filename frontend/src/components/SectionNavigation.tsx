export type SectionOption<T extends string> = { id: T; label: string }

type Props<T extends string> = {
  label: string
  compactLabel?: string
  options: SectionOption<T>[]
  current: T
  onChange: (section: T) => void
}

export default function SectionNavigation<T extends string>({ label, compactLabel, options, current, onChange }: Props<T>) {
  return (
    <nav className="section-nav" aria-label={label}>
      {compactLabel && <label className="section-picker">{compactLabel}
        <select value={current} onChange={event => onChange(event.target.value as T)}>
          {options.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
        </select>
      </label>}
      {options.map((option) => (
        <button key={option.id} type="button"
          aria-current={option.id === current ? 'page' : undefined}
          onClick={() => onChange(option.id)}>
          {option.label}
        </button>
      ))}
    </nav>
  )
}

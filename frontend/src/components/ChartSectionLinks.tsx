const sections = {
  health: [
    ['chart-background', 'Background'], ['chart-problems', 'Conditions'],
    ['chart-medications', 'Medications'], ['chart-allergies', 'Allergies'],
    ['chart-vitals', 'Vitals'], ['chart-outside-records', 'Outside records'],
  ],
  orders: [['patient-lab-heading', 'Labs'], ['patient-referral-heading', 'Referrals'], ['chart-imaging', 'Imaging']],
  care: [['care-goals-heading', 'Goals'], ['follow-up-tasks-heading', 'Follow-ups']],
} as const

export default function ChartSectionLinks({ section }: { section: keyof typeof sections }) {
  return <nav className="chart-jump-links" aria-label="Jump to chart content">
    {sections[section].map(([id, label]) => <a key={id} href={'#' + id} onClick={event => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return
      const target = document.getElementById(id)
      if (!target) return
      event.preventDefault()
      const heading = target.querySelector('h2') ?? target
      heading.tabIndex = -1
      heading.focus()
      heading.scrollIntoView({ block: 'start' })
    }}>{label}</a>)}
  </nav>
}

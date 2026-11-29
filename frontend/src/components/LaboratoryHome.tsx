import { WorkspaceIcon } from './WorkspaceIcon'

export default function LaboratoryHome({ onOpen }: { onOpen: (page: 'desk' | 'checkout') => void }) {
  return <main className="search-page lab-desk">
    <section className="search-panel">
      <p className="workspace-eyebrow">Phlebotomy</p>
      <h1>Laboratory home</h1>
      <nav className="lab-home-actions" aria-label="Laboratory workspace">
        <button type="button" onClick={() => onOpen('desk')}>
          <WorkspaceIcon name="labs" size={24} />
          <span><strong>Check-in and collection</strong><small>Find a patient and record a draw.</small></span>
          <WorkspaceIcon name="arrow" size={16} />
        </button>
        <button type="button" onClick={() => onOpen('checkout')}>
          <WorkspaceIcon name="followups" size={24} />
          <span><strong>Checkout queue</strong><small>Check patients out after specimen collection.</small></span>
          <WorkspaceIcon name="arrow" size={16} />
        </button>
      </nav>
    </section>
  </main>
}

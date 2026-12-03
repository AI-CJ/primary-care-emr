import type { FormEvent, ReactNode } from 'react'

const editorLabels = {
  reschedule: {
    field: 'Reason for change *',
    hint: 'Explain why the follow-up deadline is changing.',
    save: 'Save Due Date',
    dismiss: 'Keep Current Date',
  },
  cancel: {
    field: 'Reason for cancellation *',
    hint: 'Explain why this follow-up is no longer needed.',
    save: 'Cancel Task',
    dismiss: 'Keep Task',
  },
  complete: {
    field: 'Completion note *',
    hint: 'Describe the action taken and outcome.',
    save: 'Complete Task',
    dismiss: 'Cancel',
  },
}

type EditorProps = {
  mode: keyof typeof editorLabels
  value: string
  onChange: (value: string) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  onDismiss: () => void
  saving: boolean
  unchanged?: boolean
  children?: ReactNode
}

export default function FollowUpTaskEditor({
  mode, value, onChange, onSubmit, onDismiss, saving, unchanged, children,
}: EditorProps) {
  const labels = editorLabels[mode]

  return (
    <form className="follow-up-task-form" onSubmit={onSubmit}>
      {children}
      <label className="form-field">
        <span>{labels.field}</span>
        <textarea
          required
          maxLength={2000}
          rows={3}
          value={value}
          onChange={event => onChange(event.target.value)}
          placeholder={labels.hint}
        />
      </label>
      <div className="follow-up-task-actions">
        <button className="save-patient-button" type="submit" disabled={saving || unchanged}>
          {saving ? 'Saving...' : labels.save}
        </button>
        <button className="secondary-action-button" type="button" disabled={saving} onClick={onDismiss}>
          {labels.dismiss}
        </button>
      </div>
    </form>
  )
}

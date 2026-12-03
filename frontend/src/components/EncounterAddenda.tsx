import { useEffect, useState, type FormEvent } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'
import type { EncounterAddendum } from '../types'

export type AddendumDraft = { content: string; reference: string }

export type AddendumEditorProps = {
  draft?: AddendumDraft
  onDraftChange: (draft: AddendumDraft | undefined) => void
  onSaved: (reference: string) => void
}

type EncounterAddendaProps = AddendumEditorProps & {
  encounterId: number
}

function EncounterAddenda({ encounterId, draft, onDraftChange, onSaved }: EncounterAddendaProps) {
  const [addenda, setAddenda] = useState<EncounterAddendum[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [retryCount, setRetryCount] = useState(0)
  const content = draft?.content ?? ''
  const [isSaving, setIsSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saveMessage, setSaveMessage] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    async function loadAddenda() {
      setIsLoading(true)
      setLoadError(null)

      try {
        const response = await apiFetch(
          API_BASE_URL + '/encounters/' + encounterId + '/addenda',
          { signal: controller.signal }
        )
        if (!response.ok) {
          const message = await getApiErrorMessage(response)
          if (!controller.signal.aborted) setLoadError(message)
          return
        }

        const records: EncounterAddendum[] = await response.json()
        if (!controller.signal.aborted) setAddenda(records)
      } catch (requestError) {
        if (!controller.signal.aborted) {
          console.error(requestError)
          setLoadError('Addenda could not be loaded.')
        }
      } finally {
        if (!controller.signal.aborted) setIsLoading(false)
      }
    }

    void loadAddenda()
    return () => controller.abort()
  }, [encounterId, retryCount])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = content.trim()
    setSaveError(null)
    setSaveMessage('')

    if (!draft || !text || isSaving) {
      setSaveError('Enter an addendum before saving.')
      return
    }

    setIsSaving(true)
    try {
      const response = await apiFetch(
        API_BASE_URL + '/encounters/' + encounterId + '/addenda',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: text, reference: draft.reference }),
        }
      )
      if (!response.ok) {
        setSaveError(await getApiErrorMessage(response))
        return
      }

      const saved: EncounterAddendum = await response.json()
      setAddenda((current) => current.some(entry => entry.id === saved.id) ? current : [...current, saved])
      onSaved(draft.reference)
      setSaveMessage('Addendum saved.')
    } catch (requestError) {
      console.error(requestError)
      setSaveError('The addendum could not be saved.')
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <section className="encounter-addenda" aria-labelledby={'addenda-title-' + encounterId}>
      <h3 id={'addenda-title-' + encounterId}>Addenda</h3>
      {isLoading && <p role="status">Loading addenda...</p>}
      {loadError && (
        <div>
          <p className="form-error" role="alert">{loadError}</p>
          <button
            className="secondary-action-button"
            type="button"
            onClick={() => setRetryCount((count) => count + 1)}
          >
            Retry loading addenda
          </button>
        </div>
      )}
      {!isLoading && !loadError && (
        <>
          {addenda.length === 0 ? (
            <p>No addenda recorded.</p>
          ) : (
            <div className="encounter-addenda-list">
              {addenda.map((entry) => (
                <article className="encounter-addendum" key={entry.id}>
                  <p className="encounter-meta">
                    {entry.author_name ? `Added by ${entry.author_name}` : 'Author not recorded'} · <time dateTime={entry.created_at}>
                      {new Date(entry.created_at).toLocaleString()}
                    </time>
                  </p>
                  <p>{entry.content}</p>
                </article>
              ))}
            </div>
          )}
          <form className="encounter-addenda-form" data-unsaved={Boolean(draft)} onSubmit={handleSubmit}>
            <p className="encounter-help">
              Addenda are permanent. They cannot be edited after saving.
            </p>
            <label className="form-field">
              <span>New addendum</span>
              <textarea
                value={content}
                onChange={(event) => {
                  const value = event.target.value
                  onDraftChange(value ? { content: value, reference: crypto.randomUUID() } : undefined)
                  setSaveMessage('')
                }}
                required
                maxLength={4000}
                rows={3}
                disabled={isSaving}
              />
            </label>
            {saveError && <p className="form-error" role="alert">{saveError}</p>}
            {saveMessage && <p role="status">{saveMessage}</p>}
            <button className="save-patient-button" type="submit" disabled={isSaving}>
              {isSaving ? 'Saving...' : 'Save Addendum'}
            </button>
          </form>
        </>
      )}
    </section>
  )
}

export default EncounterAddenda

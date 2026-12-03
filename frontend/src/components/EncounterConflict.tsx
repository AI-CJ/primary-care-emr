import type { Encounter, EncounterInput } from '../types'
import { fieldNames, noteFields } from '../encounterFields'

export default function EncounterConflict({original, latest, proposed, onResolve}: {
  original: Encounter
  latest: Encounter
  proposed: EncounterInput
  onResolve: (values: EncounterInput) => void
}) {
  const differences = fieldNames.filter(field => proposed[field] !== latest[field])
  return <fieldset>
    <legend>{latest.finalized_at ? 'This note has been signed' : 'Review changes to this note'}</legend>
    <p>{latest.finalized_at ? 'Your draft remains here to copy before closing.' :
      'Compare the versions below. Select the fields to keep from your draft, then review the form before saving.'}</p>
    {differences.map(field => <section key={field}>
      <h3>{noteFields[field]}</h3>
      <p>Saved: {latest[field] || '(empty)'}</p>
      <p>Your draft: {proposed[field] || '(empty)'}</p>
      {!latest.finalized_at && <label><input type="checkbox" name={'keep_' + field}
        defaultChecked={original[field] !== proposed[field]} /> Keep my {noteFields[field].toLowerCase()}</label>}
    </section>)}
    {!latest.finalized_at && <button type="button" onClick={event => {
      const form = event.currentTarget.form
      if (!form) return
      const choices = new FormData(form)
      const values = { ...proposed }
      for (const field of differences) {
        if (!choices.has('keep_' + field)) Object.assign(values, { [field]: latest[field] })
      }
      onResolve(values)
    }}>Apply reviewed changes</button>}
  </fieldset>
}

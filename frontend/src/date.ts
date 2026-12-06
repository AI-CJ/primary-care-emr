export function localDate(today = new Date()): string {
  const year = today.getFullYear()
  const month = String(today.getMonth() + 1).padStart(2, '0')
  const day = String(today.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

// SQLite timestamps omit the UTC offset that PostgreSQL includes.
export function parseTimestamp(value: string) {
  return new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : value + 'Z')
}

export function formatTimestamp(value: string) {
  return parseTimestamp(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

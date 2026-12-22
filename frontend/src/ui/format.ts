const TIME = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'Asia/Kolkata',
})
const SHORT = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  timeZone: 'Asia/Kolkata',
})
// A date without a time is parsed as midnight UTC, so it must be shown in UTC too.
const DAY = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' })

export const formatTime = (value: string) => TIME.format(new Date(value))
export const formatShortDay = (value: string) => SHORT.format(new Date(value))
export const formatDay = (value: string | null) => (value ? DAY.format(new Date(value)) : 'none')

/** "create_replacement_order" becomes "Create replacement order". */
export function words(value: string) {
  const text = value.replaceAll('_', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** "Aisha Rao" becomes "AR" and "agent.demo" becomes "AG". */
export function initials(name: string) {
  const [first = '', second] = name.trim().split(/\s+/)
  return (second ? first.charAt(0) + second.charAt(0) : first.slice(0, 2)).toUpperCase()
}

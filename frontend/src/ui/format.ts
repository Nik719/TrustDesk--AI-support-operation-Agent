const TIME = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'Asia/Kolkata',
})
const EXACT = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'medium',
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
/** With seconds. */
export const formatExact = (value: string) => EXACT.format(new Date(value))
export const formatShort = (value: string) => SHORT.format(new Date(value))
export const formatDay = (value: string | null) => (value ? DAY.format(new Date(value)) : 'none')

export const formatMoney = (amount: string, currency: string) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency, minimumFractionDigits: 0 }).format(
    Number(amount),
  )

/** "create_replacement_order" becomes "Create replacement order". */
export function words(value: string) {
  const text = value.replaceAll('_', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** "usr_manager" becomes "Manager". The API has no names for staff, only IDs. */
export const staffName = (userId: string) => words(userId.replace(/^usr_/, ''))

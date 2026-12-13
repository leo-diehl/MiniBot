export const two = (n: number) => String(n).padStart(2, "0")
export const clock = (ms: number, seconds = false) => {
  const d = new Date(ms)
  return `${two(d.getHours())}:${two(d.getMinutes())}${seconds ? `:${two(d.getSeconds())}` : ""}`
}
export const thousands = (n: number) => Math.floor(n).toLocaleString("en-US")
/** "1 h 36 min", "26 min", "31 s" */
export function span(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} min`
  return m % 60
    ? `${Math.floor(m / 60)} h ${m % 60} min`
    : `${Math.floor(m / 60)} h`
}
/** For something about to happen: "1 min 50 s". */
export function countdown(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds))
  if (s < 60) return `${s} s`
  if (s >= 600 || s % 60 === 0) return span(s)
  return `${Math.floor(s / 60)} min ${s % 60} s`
}
/** For something that goes on: "1:24", and from an hour on "1 h 3 min". */
export const stopwatch = (seconds: number) => {
  const s = Math.max(0, Math.floor(seconds))
  return s < 3600 ? `${Math.floor(s / 60)}:${two(s % 60)}` : span(s)
}
export const capital = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)
export const plural = (n: number, one: string, many = `${one}s`) =>
  `${n} ${n === 1 ? one : many}`

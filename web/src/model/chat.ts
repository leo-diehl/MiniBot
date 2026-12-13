/** What people write to you in the game. The bot reads it (src/chat.py); here it is only sorted. */

import type { Session } from "./session"

/** Something somebody wrote in the game, or your answer. */
export interface Heard {
  at: number
  name: string
  text: string
  mine: boolean
  private: boolean
  staff?: boolean
}
/** Who wrote and got no answer yet, and since when. */
export interface Unanswered {
  names: string[]
  since: number
}

/** What became of the answer you sent from the page. */
export interface Answer {
  id: number
  state: "sending" | "sent" | "failed"
  why: string | null
  /** Text of yours that is in the way: in the game's chat, and not sent. */
  draft: string | null
}

/** The names in the text of the setting, as `names` in src/blocks/listening.py reads it. */
const namesIn = (text: string) =>
  text
    .split(/[\n,]/)
    .map((n) => n.trim().toLowerCase())
    .filter(Boolean)
export const counts = (name: string, ignored: string) =>
  !namesIn(ignored).includes(name.toLowerCase())
export const ignoring = (ignored: string, name: string) =>
  counts(name, ignored)
    ? [ignored.trimEnd(), name].filter(Boolean).join("\n")
    : ignored

/** A name that was just told not to count is out at once; the bot needs a moment for it. */
export function unansweredBy(s: Session, ignored: string): Unanswered | null {
  if (s.mode !== "running" || !s.unanswered) return null
  const names = s.unanswered.names.filter((n) => counts(n, ignored))
  return names.length ? { ...s.unanswered, names } : null
}

const BREAK = 15 * 60_000
/** The conversation that is on: back to the last long silence. */
export function talkOf(s: Session): Heard[] {
  const all = s.heard ?? []
  const start = all.findLastIndex(
    (m, i) => i > 0 && m.at - all[i - 1].at > BREAK
  )
  return all.slice(Math.max(0, start))
}

/** The fake bot hears something, as Listening in src/blocks/listening.py would. */
export function hear(s: Session, message: Omit<Heard, "at">): Session {
  if (s.mode !== "running") return s
  const { mine, name, text } = message
  const before = s.unanswered
  return {
    ...s,
    heard: [...(s.heard ?? []), { ...message, at: s.now }],
    unanswered: mine
      ? null
      : {
          since: before?.since ?? s.now,
          names: [...new Set([...(before?.names ?? []), name])],
        },
    events: mine
      ? s.events
      : [
          {
            at: s.now,
            text: `${name} wrote ${message.private ? "privately" : "nearby"}: ${text}`,
            kind: "incident",
          },
          ...s.events,
        ],
  }
}

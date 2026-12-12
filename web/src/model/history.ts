/** Past sessions and incidents (spec 11.5). */

import { type Flow, phaseOf } from "./flow"
import type { Happened, Segment, Session } from "./session"
import { SCENARIOS } from "./scenarios"
import { clock, span } from "./words"

export interface Past {
  id: string
  start: number
  end: number | null
  runes: number
  casts: number
  mana: number
  why: string
  character: string
  track: Segment[]
  events: Happened[]
}

const LABELS: Record<string, string> = {
  runemaking: "Making runes",
  low_soul: "Low soul",
  restocking: "Restocking",
  no_blanks: "Out of blanks",
  winding_down: "Winding down",
}
/** A track from lengths in minutes. */
function tracked(
  day: number,
  time: string,
  parts: [string, number][]
): Segment[] {
  const [h, m] = time.split(":").map(Number)
  let at = new Date(2026, 11, day, h, m).getTime()
  return parts.map(([phase, minutes]) => {
    const from = at
    at += minutes * 60_000
    return { phase, label: LABELS[phase], from, to: at }
  })
}
function past(
  id: string,
  track: Segment[],
  runes: number,
  why: string,
  incidents: [number, string][]
): Past {
  const start = track[0].from
  const end = track.at(-1)!.to!
  const events: Happened[] = [
    { at: start, text: "Session started", kind: "info" as const },
    ...track.slice(1).map((t, i) => ({
      at: t.from,
      text: `${track[i].label} → ${t.label}`,
      kind: "phase" as const,
    })),
    ...incidents.map(([minutes, text]) => ({
      at: start + minutes * 60_000,
      text,
      kind: "incident" as const,
    })),
    { at: end, text: why, kind: "info" as const },
  ].sort((a, b) => b.at - a.at)
  const casts = runes / 3
  return {
    id,
    start,
    end,
    runes,
    casts,
    mana: casts * 985,
    why,
    character:
      why === "You stopped it"
        ? "Your character was still logged in."
        : "Logged out.",
    track,
    events,
  }
}

/** The sample sessions start in the middle, so the changes before that come from the track. */
function withChanges(s: Session): Happened[] {
  const missing = s.track.flatMap((t, i): Happened[] =>
    s.events.some((e) => e.kind === "phase" && Math.abs(e.at - t.from) < 90_000)
      ? []
      : i === 0
        ? s.events.some((e) => e.text === "Session started")
          ? []
          : [{ at: t.from, text: "Session started", kind: "info" }]
        : [
            {
              at: t.from,
              text: `${s.track[i - 1].label} → ${t.label}`,
              kind: "phase",
            },
          ]
  )
  return [...s.events, ...missing].sort((a, b) => b.at - a.at)
}

export function pastOf(s: Session, id: string): Past {
  return {
    id,
    start: s.track[0].from,
    end: s.mode === "ended" ? (s.track.at(-1)!.to ?? s.now) : null,
    runes: s.runes,
    casts: s.casts,
    mana: s.manaSpent,
    why: s.ended?.title ?? "",
    character: s.ended?.character ?? "",
    track: s.track,
    events: withChanges(s),
  }
}

const built = (id: string) =>
  SCENARIOS.find((s) => s.id === id)!.build().session
function stoppedOn11(): Past {
  const s = built("needs")
  const end = s.now
  return {
    ...pastOf(s, "dec11"),
    end,
    why: "You stopped it",
    character: "Your character was still logged in.",
    track: s.track.map((t) => ({ ...t, to: t.to ?? end })),
    events: [
      { at: end, text: "You stopped it", kind: "info" },
      ...withChanges(s),
    ],
  }
}

export const PAST: Past[] = [
  stoppedOn11(),
  pastOf(built("ended"), "dec10"),
  past(
    "dec9",
    tracked(9, "19:00", [
      ["runemaking", 62],
      ["low_soul", 24],
      ["restocking", 1],
      ["runemaking", 70],
      ["restocking", 1],
      ["low_soul", 24],
      ["runemaking", 58],
    ]),
    630,
    "Session time reached",
    [[101, "Logging in takes long"]]
  ),
  past(
    "dec8",
    tracked(8, "21:30", [["runemaking", 47]]),
    174,
    "You stopped it",
    [[31, "A pop-up was closed"]]
  ),
  past(
    "dec7",
    tracked(7, "14:10", [
      ["runemaking", 70],
      ["low_soul", 24],
      ["runemaking", 58],
      ["restocking", 2],
      ["no_blanks", 52],
    ]),
    480,
    "Out of blank runes, and soul is back at 200",
    [
      [53, "The ring did not go on"],
      [154, "Restocking failed: the supply is empty"],
    ]
  ),
]

export interface Incident {
  id: string
  at: number
  title: string
  phase: string
  session: string
  soul: number
  means: string
  todo: string
  outcome: string
}

const KINDS: [RegExp, string, string, string][] = [
  [
    /refused the cast/,
    "The bot pressed the hotkey, but mana did not drop. Usually there are no blank runes, or the new runes don't fit.",
    "Check blank runes, free capacity and the spell's hotkey.",
    "Tried again by itself",
  ],
  [
    /No rune for/,
    "Nothing was cast for a while, so the ring was no longer replaced.",
    "Look at what happened just before. It goes away with the next rune.",
    "Fixed itself",
  ],
  [
    /pop-up/,
    "A pop-up took the keyboard away from the game. The bot pressed Escape while you were not using the Mac.",
    "Nothing to do.",
    "Fixed itself after 5 s",
  ],
  [
    /Soul can't be read/,
    "The number in the soul area could not be understood. Spells that use soul wait until it can.",
    "Is something covering it, or did the game window move? Test the soul area.",
    "Fixes itself when soul can be read again",
  ],
  [
    /Boots worn out/,
    "The boots slot looked like your picture of worn boots, and there was no spare pair.",
    "Get new boots before the next session.",
    "Went on as your flow says",
  ],
  [
    /Logging in takes long/,
    "The world did not let the character in for over 30 minutes. The bot keeps trying every 10 minutes.",
    "Is the server down? Is the password in the Keychain right?",
    "Fixed itself after 34 min",
  ],
  [
    /ring did not go on/,
    "Three tries to put a ring on did not fill the slot.",
    "Are there rings in the backpack? Is the hotkey right?",
    "Fixed itself after 2 min",
  ],
  [
    /Restocking failed/,
    "The bot looked in every supply container and found no blank runes.",
    "Fill the supply and leave it open. The flow looks again by itself.",
    "Went on as your flow says",
  ],
  [
    /bed/,
    "The training dialog did not open, so the bot logged out normally.",
    "Test the bed point on the Screen page.",
    "Logged out instead",
  ],
]

export function incidentsOf(p: Past): Incident[] {
  return p.events
    .filter((e) => e.kind === "incident")
    .map((e, i) => {
      const kind = KINDS.find(([test]) => test.test(e.text))
      return {
        id: `${p.id}-${e.at}-${i}`,
        at: e.at,
        title: e.text,
        phase: p.track.findLast((t) => t.from <= e.at)?.label ?? "",
        session: p.id,
        soul: 5 + ((e.at / 60_000) % 90),
        means: kind?.[1] ?? "",
        todo: kind?.[2] ?? "",
        outcome: kind?.[3] ?? "",
      }
    })
}

export interface Line {
  at: number
  text: string
  kind: "routine" | Happened["kind"]
}
/** The full log: what happened, with every routine step in between. Oldest first. */
export function logOf(p: Past, flow: Flow, now: number): Line[] {
  const lines: Line[] = p.events.map((e) => ({
    at: e.at,
    text: e.text,
    kind: e.kind,
  }))
  for (const t of p.track) {
    const to = t.to ?? now
    const making =
      phaseOf(flow, t.phase)?.mark === "start" || t.phase === "runemaking"
    if (t.phase === "away" || t.phase === "restocking") continue
    for (let at = t.from + 12_000; at < to; at += making ? 48_000 : 21_000)
      lines.push({
        at,
        text: making ? "Sudden death: pressed F5" : "Invisible: pressed F7",
        kind: "routine",
      })
    for (let at = t.from + 60_000; at < to; at += 271_000)
      lines.push({ at, text: "Food: pressed F9", kind: "routine" })
  }
  return lines.sort((a, b) => a.at - b.at)
}

export const lengthOf = (p: Past, now: number) =>
  span(((p.end ?? now) - p.start) / 1000)
const DAYS = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
]
const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
]
export function dayWords(ms: number, now: number): string {
  const day = (t: number) => new Date(t).setHours(0, 0, 0, 0)
  const ago = Math.round((day(now) - day(ms)) / 86_400_000)
  const d = new Date(ms)
  return ago === 0
    ? "Today"
    : ago === 1
      ? "Yesterday"
      : `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`
}
export const whenWords = (ms: number, now: number) =>
  `${dayWords(ms, now)} ${clock(ms)}`
